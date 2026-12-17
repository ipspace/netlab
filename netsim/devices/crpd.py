#
# Juniper cRPD quirks
#
from box import Box

from ..utils import log
from . import _Quirks, report_quirk


def vpnv6_data_plane(node: Box) -> None:
  if not node.get('mpls.vpn.ipv6',None):
    return

  for vname,vdata in node.get('vrfs',{}).items():
    if vdata.get('af.ipv6',False):
      report_quirk(
        text=f'MPLS VPNv6 data plane does not work on cRPD (node {node.name} vrf {vname})',
        node=node,
        category=log.IncorrectValue,
        quirk='vpnv6_fwd')


def check_vrrp_subinterfaces(node: Box) -> None:
  for intf in node.get('interfaces',[]):
    if intf.get('gateway.protocol') != 'vrrp':
      continue
    if intf.get('type') not in ['svi','vlan_member'] and (
        '.' not in intf.ifname or intf.ifname.rsplit('.',1)[1] == '0'):
      continue
    report_quirk(
      text=f'cRPD cannot run VRRP on IRB or routed subinterfaces (node {node.name} interface {intf.ifname})',
      node=node,
      category=log.IncorrectValue,
      doc_url='caveats/#caveats-crpd')


def check_evpn_untagged_interfaces(node: Box) -> None:
  if node.get('evpn.transport') == 'mpls':
    return
  evpn_vlans = set(node.get('evpn.vlans',[]))
  for intf in node.get('interfaces',[]):
    vlan_names = [
      intf.get('vlan.access',None),
      intf.get('vlan.native',None)
    ]
    if not evpn_vlans.intersection(v for v in vlan_names if v):
      continue
    if intf.get('type') == 'vlan_member':
      continue
    report_quirk(
      text=f'cRPD EVPN requires tagged VLAN members; untagged VLAN traffic is unsupported '
           f'(node {node.name} interface {intf.ifname})',
      node=node,
      category=log.IncorrectValue,
      quirk='evpn_untagged',
      doc_url='caveats/#caveats-crpd')


def check_ipv6_vxlan(node: Box, topology: Box) -> None:
  if not topology.get('vxlan.use_v6_vtep',False):
    return
  if 'vxlan' not in node.get('module',[]):
    return
  report_quirk(
    text=f'cRPD does not support VXLAN over IPv6 VTEPs (node {node.name})',
    node=node,
    category=log.IncorrectValue,
    doc_url='caveats/#caveats-crpd')


def check_mpls_l2_evpn(node: Box) -> None:
  if node.get('evpn.transport') != 'mpls':
    return
  if not node.get('evpn.vlans',[]):
    return
  report_quirk(
    text=f'cRPD supports EVPN/MPLS for IP-VRF type-5 routes, not MAC-VRF L2 services '
         f'(node {node.name})',
    node=node,
    category=log.IncorrectValue,
    doc_url='caveats/#caveats-crpd')


def check_irb_mtu(node: Box) -> None:
  interfaces = node.get('interfaces',[])
  bridged_parents = {
    intf.parent_ifname for intf in interfaces
    if intf.get('type') == 'vlan_member' and intf.get('vlan.access')
  }
  members = [
    intf for intf in interfaces
    if intf.get('type') not in ['svi','vlan_member']
    and 'mtu' in intf
    and (
      intf.get('vlan.access')
      or intf.get('ifname') in bridged_parents
      or node.get(f"vlans.{intf.get('vlan.native')}.mode") in ['bridge','irb']
    )
  ]
  if not members:
    return

  lowest = min(members,key=lambda intf: intf.mtu)
  affected = [
    f'{intf.ifname} ({intf.mtu})' for intf in interfaces
    if intf.get('type') == 'svi'
    and intf.get('vlan.mode') == 'irb'
    and 'mtu' in intf
    and intf.mtu > lowest.mtu
  ]
  if affected:
    report_quirk(
      text=f"IRB MTUs on node {node.name} may be reduced by bridge member {lowest.ifname} "
           f"(MTU {lowest.mtu}): {', '.join(affected)}",
      node=node,
      category=Warning,
      quirk='irb_mtu',
      doc_url='caveats/#caveats-crpd')


class CRPD(_Quirks):

  @classmethod
  def device_quirks(self, node: Box, topology: Box) -> None:
    from . import junos

    junos.check_multiple_loopbacks(node,topology)
    junos.check_evpn_ebgp(node,topology)
    junos.policy_aspath_quirks(node,topology)
    junos.as_prepend_quirk(node,topology)
    junos.large_community_list_quirk(node,topology)
    junos.community_set_quirk(node,topology)
    junos.default_originate_check(node,topology)
    junos.build_bgp_import_export_policy_chain(node,topology)
    junos.macvrf_unique_rd_for_vlan_bundle(node,topology)
    vpnv6_data_plane(node)
    check_irb_mtu(node)
    check_vrrp_subinterfaces(node)
    check_evpn_untagged_interfaces(node)
    check_ipv6_vxlan(node,topology)
    check_mpls_l2_evpn(node)
