#
# OSPF transformation module
#

import ipaddress

from box import Box

from ..augment import devices
from ..data import append_to_list
from ..utils import log
from ..utils import routing as _ospf
from . import _Module, _routing, bfd


# We need to set ospf.unnumbered if we happen to have OSPF running over an unnumbered
# link -- Arista EOS needs an extra nerd knob to make it work
#
# An interface can be unnumbered if it has the 'unnumbered' flag set or if it
# has IPv4 enabled but no IPv4 address (ipv4: true)
#
# While doing that, we also check for the number of neighbors on unnumbered interfaces
# and report an error if there are none (in which case the interface should not be unnumbered)
# or more than one (in which case OSPF won't work)
#
def ospf_unnumbered(node: Box, features: Box) -> bool:
  OK = True

  for l in node.get('interfaces',[]):
    is_unnumbered = l.get('ipv4',None) is True
    if is_unnumbered and 'ospf' in l:
      node.ospf.unnumbered = True
      if len(l.get('neighbors',[])) > 1:
        log.error(
          f'OSPF does not work over multi-access unnumbered IPv4 interfaces: node {node.name} link {l.name}',
          log.IncorrectValue,
          'ospf',
          doc_url='module/ospf/#ospf-platform')
        OK = False
      elif not len(l.get('neighbors',[])):
        log.error(
          f'Configuring OSPF on an unnumbered stub interface makes no sense: node {node.name} link {l.name}',
          log.IncorrectValue,
          'ospf',
          doc_url='module/ospf/#ospf-link-parameters')
        OK = False

  if 'unnumbered' in node.ospf:
    if not features.ospf.unnumbered:
      log.error(
        f'Device {node.device} used on node {node.name} cannot run OSPF over unnumbered interface',
        log.IncorrectValue,
        'interfaces',
        doc_url='module/ospf/#ospf-platform')
      OK = False

  return OK

"""
Propagate node attributes into VRFs and loopback interface:

* OSPF area, reference_bandwidth, and router_id are copied into vrfs.x.ospf if needed
* OSPF area is copied into the loopback interface
"""

def propagate_node_attributes(node: Box, topology: Box) -> None:
  if 'ospf' not in node:
    return

  if 'loopback' in node:
    if node.loopback.get('ospf') is not False:
      if 'area' in node.ospf and 'area' not in node.loopback.ospf:
        node.loopback.ospf.area = node.ospf.area

  if not 'vrfs' in node:
    return

  for vname,vdata in node.vrfs.items():
    if not 'ospf' in vdata:
      continue

    for kw in topology.defaults.ospf.attributes.vrf_copy:
      if kw in node.ospf and kw not in vdata.ospf:
        vdata.ospf[kw] = node.ospf[kw]

"""
Collect OSPF areas from interfaces and adjust or create a simplified area list.
This uses the same data structure as the ospf.areas plugin (area and _area_int)
but without the extra attributes (kind, range, etc.).
This simplifies templates for devices that use area/interface configuration structure.
"""
def collect_ospf_areas(node: Box) -> None:
  for (o_data,o_interfaces,vrf) in _ospf.rp_data(node,'ospf'):
    # Collect areas already-defined in ospf.areas (global or VRF OSPF area definitions)
    #
    def_areas = { a_data.area for a_data in o_data.get('areas',[]) }

    # Adjust global interface list (add loopback interface) and collect interface areas
    # into another set
    intf_list = o_interfaces
    if not vrf and 'loopback' in node:
      intf_list += [ node.loopback ]
    intf_areas = { intf.ospf.area for intf in o_interfaces if 'ospf.area' in intf }

    # Create new area definitions from the difference between interface areas and
    # already-defined areas. Also sort the missing areas to have nicer device configs
    #
    for missing_area in sorted(list(intf_areas - def_areas)):
      a_definition = {
        'area':      missing_area,
        '_area_int': int(ipaddress.IPv4Address(missing_area)),
        'kind':      'regular'                    # An area not defined in ospf.areas is by definition a regular one
      }
      append_to_list(o_data,'areas',a_definition)

    if len(intf_areas) > 1:                       # A node is an ABR only when it has interfaces in
      o_data._abr = True                          # more than one area

"""
Adjust interface hello/dead timers -- if only one of them is specified, the other one is
set to be four times higher/lower.
"""
def adjust_interface_timers(node: Box) -> None:
  for intf in node.get('interfaces',[]):              # Scan all interfaces (function is called before moving
    timers = intf.get('ospf.timers',None)             # ... the VRF interfaces into vrfs data)
    if not isinstance(timers,Box):                    # If the interface timers are not a dictionary
      continue                                        # ... we have nothing to do

    if 'hello' not in timers and 'dead' not in timers:
      continue                                        # No timers set, continue

    if 'hello' in timers and 'dead' not in timers:
      timers.dead = timers.hello * 4                  # Missing dead timer: 4 times the hello timer

    if 'dead' in timers and 'hello' not in timers:    # Missing hello timer?
      timers.hello = max(round(timers.dead / 4),1)    # ... a quarter of the dead timer, but at least one

    if timers.hello >= timers.dead:                   # Sanity check...
      log.error(                                      # ... Dead timer must be higher than the hello timer
        'OSPF interface hello timer is greater or equal to dead timer',
        more_data=f'Node {node.name} interface {intf.ifname} ({intf.name})',
        module='ospf',
        category=log.IncorrectValue,
        doc_url='module/ospf/#ospf-link-parameters')

def check_gr(node: Box, features: Box) -> None:
  """
  Check device support for OSPF Graceful Restart when restart or helper mode is configured.
  """
  gr_af = features.get('ospf.gr', [])

  for (o_data,_,vrf) in _ospf.rp_data(node,'ospf'):
    if 'gr' not in o_data:
      continue

    if len(gr_af) == 2:                               # Both IPv4 and IPv6 are supported -> ok
      continue

    vrf_info = f' in VRF {vrf}' if vrf else ''

    for af in o_data.af:
      if af not in gr_af:                             # Technically it could be gr.restart: False
        log.error(                                    # ... but we still call foul on that
          f'Device {node.device} does not support OSPF Graceful Restart for {af} (node {node.name}{vrf_info})',
          log.IncorrectValue,
          'ospf',
          doc_url='module/ospf/#ospf-gr-platform')

class OSPF(_Module):

  def node_post_transform(self, node: Box, topology: Box) -> None:
    features = devices.get_device_features(node,topology.defaults)
    adjust_interface_timers(node)

    _routing.router_id(node,'ospf',topology.pools)

    # If strict BFD is requested, check if the node supports it
    if isinstance(node.get('ospf.bfd',None),Box) and node.get('ospf.bfd.strict',False):
      if features.get('ospf.strict_bfd',False):
        if 'bfd' in node.get('module',[]):
          node.ospf.strict_bfd = True
          node.ospf.strict_bfd_delay = node.get('ospf.bfd.strict_delay',0)
        else:
          log.error(
            f'{node.name} uses strict BFD with OSPF without enabling the "bfd" module',
            log.IncorrectValue,
            'ospf',
            doc_url='module/ospf/#ospf-node-parameters')
      else:
        log.error(
          f'{node.name} uses strict BFD with OSPF which is not supported by {node.device} device',
          log.IncorrectValue,
          'ospf',
          doc_url='module/ospf/#ospf-platform')

    bfd.bfd_link_state(node,'ospf')

    #
    # Cleanup routing protocol from external/disabled interfaces
    for intf in node.get('interfaces',[]):
      if not _routing.external(intf,'ospf'):                # Remove external interfaces from OSPF process
        _routing.passive(intf,'ospf',topology)              # Set passive flag on other OSPF interfaces
        err = _routing.network_type(intf,'ospf',['point-to-point','point-to-multipoint','broadcast','non-broadcast'])
        if err:
          log.error(
            err,
            more_data=f'node {node.name} interface {intf.ifname} ({intf.name})',
            category=log.IncorrectValue,
            module='ospf',
            doc_url='module/ospf/#ospf-link-parameters')

    if not ospf_unnumbered(node,features):
      return

    _routing.igp_post_transform(node,topology,proto='ospf',vrf_aware=True,propagate=propagate_node_attributes)
    _routing.check_vrf_protocol_support(node,'ospf','ipv4','ospfv2',topology)
    _routing.check_vrf_protocol_support(node,'ospf','ipv6','ospfv3',topology)
    _routing.check_intf_support(node,'ospf',topology)
    check_gr(node,features)

    # Collect OSPF areas from interfaces (similar to ospf.areas plugin but without extra attributes)
    collect_ospf_areas(node)
