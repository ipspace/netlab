#
# Common quirks that can be used by more than one device
#
from box import Box

from ..augment import devices as a_devices
from ..utils import log
from . import report_quirk


def check_indirect_static_routes(node: Box) -> None:
  for sr_entry in node.get('routing.static',[]):
    if 'discard' in sr_entry.nexthop:
      continue
    if 'intf' not in sr_entry.nexthop:
      report_quirk(
        f'static routes with indirect next hops cannot be used (node {node.name})',
        node=node,
        quirk='indirect_nexthop',
        more_data=f'Static route data: {sr_entry}')

def check_tagged_vlan_1(node: Box) -> None:
  '''
  Check whether the user is trying to use tagged VLAN 1
  '''
  if 'vlan' not in node.get('module',[]):                   # No VLAN module, we good
    return
  for intf in node.get('interfaces',[]):                    # Inspect all interfaces
    if 'vlan.trunk_id' not in intf:                         # Not a VLAN trunk, no worries
      continue
    if 1 not in intf.get('vlan.trunk_id',[]):               # Is VLAN 1 in the trunk?
      continue
    if intf.get('vlan.access_id',None) == 1:                # OK, maybe it's the native VLAN in the trunk (which is OK)
      continue
    report_quirk(
      f'Tagged VLAN 1 cannot be used (node {node.name}, interface {intf.name})',
      node=node,
      quirk='tagged_vlan_1')
    return

def requires_plugin(node: Box, plugin: str, topology: Box) -> None:
  if plugin not in topology.get('plugin',[]):
    log.error(
      f'Device {node.device} (node {node.name}) requires "{plugin}" plugin that was not loaded',
      more_hints=[
        'The device was probably added to the lab topology by a plugin after the plugins were loaded',
        f'Add "{plugin}" to the topology "plugin" list'],
      category=log.MissingDependency,
      module=node.device,
      doc_url='plugins/#topo-plugins-use')

def check_daemon_dataplane_config(node: Box, topology: Box) -> None:
  """
  Checks whether a daemon uses a module that requires additional dataplane configuration

  If such a module is found, the function puts plumbing in place to ensure the control-plane
  daemon is started only when the dataplane configuration is finished. It is assumed that
  the '/etc/dataplane-wait.sh' script is available on the device.

  Some modules require a data-plane and control-plane (daemon) config. The 'extra_daemon_config'
  feature must be set for such modules to generate extra entries in _daemon_config (for inclusion
  into daemon configuration) and config_templates (to generate the config files).
  """
  features = a_devices.get_device_features(node,topology.defaults)    # Get device features
  dp_config = features.initial.get('dataplane_config',[])             # Do we have to take care of dataplane configs?
  dp_module = [ m for m in node.get('module',[]) if m in dp_config ]  # Does this node use any of those modules?
  if not dp_module:                                                   # Nope? Cool, we're done
    return

  node.netlab_dp_module = dp_module                                   # Remember the modules (we'll need them later)
  n_clab = node[a_devices.get_provider(node,topology.defaults)]       # We also need to change containerlab data
  n_clab.cmd = '/etc/dataplane-wait.sh'                               # Entry point is now the "wait for dataplane config" script
  n_clab.config_templates['dataplane-wait'] = '/etc/dataplane-wait.sh:sh'
  report_quirk(
    f"Control-plane daemon on node {node.name} will have to wait for {','.join(dp_module)} data-plane configuration",
    node=node,
    quirk='dataplane_config',
    info=True)

  cp_config = features.initial.get('extra_daemon_config',{})          # Finally, check whether we need extra daemon config files
  for k,v in cp_config.items():
    if k not in dp_module:                                            # Skip irrelevant modules
      continue
    node._daemon_config[k+'-daemon'] = v                              # This will include the config file into daemon config
    n_clab.config_templates[k+'-daemon'] = v                          # ... and generate the config file from -daemon template
