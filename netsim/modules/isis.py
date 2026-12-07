#
# IS-IS transformation module
#
import re

from box import Box

from ..augment import devices
from ..utils import log
from ..utils import routing as _rp_utils
from . import _Module, _routing, bfd

"""
Create net/area/system_id items from a subset of parameters
"""
def isis_net(i_data: Box, node: Box) -> bool:
  if 'net' in i_data:
    n_parsed = re.fullmatch('([0-9a-f.]+?)\\.((?:[0-9a-f]{4}\\.){3})[0]{2}',i_data.net)
    if not n_parsed:
      log.error(
        'net attribute is not a NSAP with zero n-selector',
        category=log.IncorrectValue,
        module='isis',
        doc_url='module/isis/#isis-node')
      return False
    i_data.area = n_parsed[1]
    i_data.system_id = n_parsed[2].rstrip('.')
  else:
    if 'system_id' not in i_data:
      i_data.system_id = '0000.0000.%04d' % node.id
    if 'area' not in i_data:
      log.error(
        f'isis.area or isis.net is not defined on node {node.name}',
        category=log.MissingValue,
        module='isis',
        doc_url='module/isis/#isis-node')
      return False
    i_data.net = f'{i_data.area}.{i_data.system_id}.00'

  return True

def isis_unnumbered(node: Box, features: Box) -> bool:
  for af in ('ipv4','ipv6'):
    is_unnumbered = False
    for l in node.get('interfaces',[]):
      is_unnumbered = is_unnumbered or (af in l and isinstance(l[af],bool) and l[af])

    if is_unnumbered and not features.isis.unnumbered[af]:
      log.error(
        f'Device {node.device} used on node {node.name} cannot run IS-IS over {"unnumbered" if af == "ipv4" else "LLA"} {af} interfaces',
        log.IncorrectValue,
        'interfaces',
        doc_url='module/isis/#isis-platform')
      return False

  OK = True
  for l in node.get('interfaces',[]):
    unnum_v4 = l.get('ipv4',None) is True
    if unnum_v4 and \
        len(l.neighbors) > 1 and \
        not features.isis.unnumbered.network:
      log.error(
        f'Device {node.device} (node {node.name}) cannot run IS-IS over unnumbered multi-access link {l.name}',
        log.IncorrectValue,
        'interfaces',
        doc_url='module/isis/#isis-platform')
      OK = False

  return OK

"""
Report IPv6 IS-IS on devices that cannot run multi-topology IS-IS (isis.mt feature set to False).
All other devices are configured with multi-topology IS-IS, so the IPv6 routes would not
be exchanged between them and the devices without MT support.
"""
def isis_mt(node: Box, features: Box) -> None:
  if features.get('isis.mt',None) is not False:
    return

  v6_inst = [ f'VRF {vname}' if vname else 'global instance'
              for (isis_data,_,vname) in _rp_utils.rp_data(node,'isis') if 'ipv6' in isis_data.get('af',{}) ]
  if not v6_inst:
    return

  log.warning(
    text=f'Device {node.device} (node {node.name}) cannot run multi-topology IS-IS',
    more_data=[
      f'IPv6 IS-IS is used in: {", ".join(v6_inst)}',
      'IPv6 IS-IS on this device cannot interoperate with other IS-IS devices'],
    flag='mt',
    category=log.IncorrectValue,
    module='isis',
    doc_url='module/isis/#isis-platform')

class ISIS(_Module):

  def node_post_transform(self, node: Box, topology: Box) -> None:
    features = devices.get_device_features(node,topology.defaults)

    if not isis_unnumbered(node,features):
      return

    if not isis_net(node.isis,node):
      return

    if 'sr' in node.module:
      _routing.router_id(node,'isis',topology.pools)

    isis_ct_intf = []
    for l in node.get('interfaces',[]):
      if _routing.external(l,'isis') or not (l.get('ipv4',False) or l.get('ipv6',False)):
        l.pop('isis',None) # Don't run IS-IS on external interfaces, or l2-only
      else:
        _routing.passive(l,'isis',topology)
        err = _routing.network_type(l,'isis',['point-to-point'])
        if err:
          log.error(
            err,
            more_data=[f'node {node.name} interface {l.ifname} ({l.name})'],
            category=log.IncorrectValue,
            module='isis',
            doc_url='module/isis/#isis-link-params')

        # Normalize isis.cost into isis.metric
        if 'isis.cost' in l:
          if 'isis.metric' in l:
            log.warning(
              text=f'metric and cost specified on the same interface; cost is ignored',
              more_data=[f'node {node.name} interface {l.ifname} ({l.name})'],
              module='isis',
              doc_url='module/isis/#isis-link-params')
          else:
            l.isis.metric = l.isis.cost
          l.isis.pop('cost',None)

        # Check IS-IS circuit type support
        if 'isis.type' in l and not features.isis.circuit_type:
          isis_ct_intf.append(l.ifname)

    if isis_ct_intf:
      log.warning(
        text=f'Device {node.device} (node {node.name}) does not support IS-IS circuit type',
        flag='circuit_type',
        module='isis',
        more_data=f'Used on interface(s) {",".join(isis_ct_intf)}',
        category=log.IncorrectAttr,
        doc_url='module/isis/#isis-platform')

    _routing.igp_post_transform(node,topology,proto='isis',vrf_aware=True)
    bfd.multiprotocol_bfd_link_state(node,'isis')
    _routing.check_vrf_protocol_support(node,'isis','ipv4','isis',topology)
    _routing.check_vrf_protocol_support(node,'isis','ipv6','isis',topology)
    isis_mt(node,features)

    # Finally, change the VRF IS-IS instance name to the VRF name to make it unique
    #
    for vname,vdata in node.get('vrfs',{}).items():
      if 'isis' in vdata:
        if vdata.get('isis.instance',None):
          vdata.isis.instance = vname
