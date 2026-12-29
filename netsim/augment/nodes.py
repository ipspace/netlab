'''
Create detailed node-level data structures from topology

* Discover desired images (boxes)
* Add default module list to nodes without specific modules
* Set management interface data
'''
import importlib.util
import typing

import netaddr
from box import Box

from .. import data, providers, utils
from ..data import append_to_list, global_vars, is_true_int
from ..data.types import must_be_device, must_be_id, must_be_string
from ..data.validate import get_object_attributes, validate_attributes
from ..devices._common import requires_plugin
from ..modules._dataplane import extend_id_set, get_next_id, is_id_used, set_id_counter
from ..utils import log
from . import addressing, devices, groups, links

"""
Reserve a node ID, for example for gateway ID, return True if successful, False if duplicate
"""
def reserve_id(n_id: int) -> bool:
  if is_id_used('node_id',n_id):
    return False

  extend_id_set('node_id',set([n_id]))
  return True

"""
Node data structure is a dictionary. Convert lists of dictionaries (now obsolete)
Or lists of strings into a unified dictionary structure
"""

def create_node_dict(nodes: Box) -> Box:
  if isinstance(nodes,dict):
    node_dict = nodes
  elif nodes is None or isinstance(nodes,list):
    node_dict = data.get_empty_box()
    for n in nodes or []:
      if isinstance(n,dict):
        if not 'name' in n:
          log.error(f'Node is missing a "name" attribute: {n}',log.IncorrectValue,'nodes',doc_url='nodes/#topo-nodes')
          continue
      elif isinstance(n,str):
        n = data.get_box({ 'name': n })
      else:
        log.error(
          f'Nodes in a list of nodes must be specified as names or dictionaries, found {n}',
          log.IncorrectType,
          'nodes',
          doc_url='nodes/#topo-nodes')
        continue
      node_dict[n.name] = n
  else:
    log.error(
      f'Nodes must be specified as a dictionary or a list, found {type(nodes).__name__}',
      log.IncorrectType,
      'nodes',
      more_data=f'nodes: {nodes}',
      doc_url='nodes/#topo-nodes')
    node_dict = data.get_empty_box()

  for name in list(node_dict.keys()):
    ndata = node_dict[name]
    if ndata is None:
      ndata = data.get_box({'name': name})
    elif not isinstance(ndata,dict):
      log.error(
        text=f'Node data for node {name} must be a dictionary',
        category=log.IncorrectType,
        module='nodes',
        doc_url='nodes/#topo-nodes')
      node_dict[name] = { 'name': name, 'extra': ndata }
      ndata = node_dict[name]
    else:
      ndata['name'] = name

    ndata.interfaces = ndata.interfaces or []   # Make sure node.interfaces is always defined
    node_dict[name] = ndata

  log.exit_on_error()
  return node_dict

"""
Validate node attributes
"""
def validate(topology: Box) -> None:
  # Allow provider-, tool- and output- specific node attributes (merge them with valid attributes once)
  extra = get_object_attributes(topology.defaults.attributes.node_extra_ns,topology)
  attributes = topology.defaults.attributes + extra
  for n_name,n_data in topology.nodes.items():
    must_be_id(
      parent=None,
      key=n_name,
      path=f'NOATTR:node name {n_name}',
      max_length=global_vars.get_const('MAX_NODE_ID_LENGTH',16),
      module='nodes')
    validate_attributes(
      data=n_data,                                    # Validate node data
      topology=topology,
      data_path=f'nodes.{n_name}',                    # Topology path to node name
      data_name=f'node',
      attr_list=['node'],                             # We're checking node attributes
      modules=n_data.get('module',[]),                # ... against node modules
      module='nodes',                                 # Function is called from 'nodes' module
      ignored=['_','netlab_','ansible_'],             # Ignore attributes starting with _, netlab_ or ansible_
      attributes=attributes)                          # Allow provider- and tool-specific settings
    if 'loopback' in n_data and isinstance(n_data.loopback,Box):
      validate_attributes(
        data=n_data.loopback,                         # Validate loopback data
        topology=topology,
        data_path=f'nodes.{n_name}.loopback',         # Topology path to node loopback
        data_name=f'loopback',
        attr_list=['loopback'],                       # We're checking loopback attributes
        modules=n_data.get('module',[]),              # ... against node modules
        module='nodes')                               # Function is called from 'nodes' module

"""
Sets missing management interface names and MAC, IPv4, and IPv6 addresses from the mgmt pool
"""
def augment_mgmt_if(node: Box, defaults: Box, addrs: typing.Optional[Box]) -> None:
  if 'ifname' not in node.mgmt:
    mgmt_if = devices.get_device_attribute(node,'mgmt_if',defaults)
    if not mgmt_if:
      ifname_format = devices.get_device_attribute(node,'interface_name',defaults)
      if not isinstance(ifname_format,str):
        log.fatal(
          "Missing interface name template for device type %s" % node.device,
          doc_url='dev/devices/#dev-device-parameters')
        return

      ifindex_offset = devices.get_device_attribute(node,'ifindex_offset',defaults)
      if ifindex_offset is None:
        ifindex_offset = 1

      mgmt_if = utils.strings.eval_format(ifname_format,{'ifindex': ifindex_offset - 1 })

    node.mgmt.ifname = mgmt_if

  # The node management MAC address can be specified as a static attribute (in which case
  # it's parsed and accepted as-is), or generated from the addressing.mgmt.mac prefix
  #
  # The MAC prefix for node IDs lower than 256 is generated by inserting the node ID 
  # into the 4th octet of the MAC address to retain the backward compatibility triggered
  # by Cumulus NVUE peculiarity. For node IDs above 255, the node ID is added to the
  # base MAC address.
  #
  if 'mac' in node.mgmt:                          # Check static management MAC address
    try:
      node.mgmt.mac = netaddr.EUI(node.mgmt.mac).format(netaddr.mac_unix_expanded)
    except Exception as Ex:
      log.error(
        f'Incorrect management MAC address {node.mgmt.mac} on node {node.name}',
        more_hints=str(Ex),
        category=log.IncorrectValue,
        module='nodes',
        doc_url='nodes/#node-augment')
  elif addrs and addrs.mac_eui:                   # ... or assign one from the pool
    mgmt_mac = netaddr.EUI(int(addrs.mac_eui) + node.id * (65536 if node.id < 256 else 1))
    node.mgmt.mac = mgmt_mac.format(netaddr.mac_unix_expanded)

  # If the mgmt ipaddress is statically set (IPv4 or IPv6 address) and there are no
  # other parameters, skip the address assignment part
  #
  has_static = [ af for af in log.AF_LIST if af in node.mgmt and isinstance(node.mgmt[af],str) ]
  has_other =  [ af for af in log.AF_LIST if af in node.mgmt and not isinstance(node.mgmt[af],str) ]
  if has_static and not has_other:
    return

  if not addrs:                                                       # We need a management address pool, but there's none
    log.error(
      f"Node {node.name} does not have a management IP address and there's no 'mgmt' address pool",
      log.MissingValue,
      'nodes',
      doc_url='nodes/#node-augment')
    return

  start = addrs.get('start',1)                                        # Get first address, skipping the default GW
  for af in 'ipv4','ipv6':                                            # Try to assign IPv4 or IPv6 management address
    static_addr = node.mgmt.get(af,None)                              # Get configured node address
    if isinstance(static_addr,str):                                   # Static?
      continue
    if static_addr is False:                                          # No address in this AF?
      node.mgmt.pop(af,None)
      continue

    pfx = af + '_pfx'
    if not pfx in addrs:                                              # ... desired AF not in management pool, try the next one
      node.mgmt.pop(af,None)                                          # ... and we also cannot assign a node address
      continue

    if not is_true_int(static_addr):                                  # Address specified as integer?
      node.mgmt[af] = node.id + start                                 # Nope, use node ID + offset

    try:                                                              # Try to assign management address (might fail due to large ID)
      node.mgmt[af] = str(addrs[pfx][node.mgmt[af]])
    except Exception:
      log.error(
        f'Cannot assign management address #{node.mgmt[af]} for node {node.name} from prefix {str(addrs[pfx])}',
        more_data=f'Node id {node.id}, management address offset {addrs.start}',
        category=log.IncorrectValue,
        module='nodes',
        doc_url='nodes/#node-augment')

  if not 'ipv4' in node.mgmt and not 'ipv6' in node.mgmt:             # Final check: did we get a usable management address?
    log.error(
      f'Node {node.name} does not have a usable management IP addresss',
      category=log.MissingValue,
      module='nodes',
      doc_url='nodes/#node-augment')

"""
Check duplicate management MAC/IPv4/IPv6 addresses
"""
def check_duplicate_mgmt_addr(topology: Box) -> None:
  used_addr: dict = {}
  for af in ['ipv4','ipv6','mac']:
    used_addr[af] = {}
    for nname,ndata in topology.nodes.items():
      n_addr = ndata.get(f'mgmt.{af}',None)
      if n_addr is None:
        continue
      if n_addr in used_addr[af]:
        log.error(
          f'Duplicate management {af} address {n_addr} on {nname} and {used_addr[af][n_addr]}',
          category=log.IncorrectValue,
          module='nodes',
          doc_url='nodes/#node-augment')
      else:
        used_addr[af][n_addr] = nname

def netmiko_fallback_config_mode(ddata: Box, pname: str) -> bool:
  """
  When netmiko is missing, remove netlab_config_mode group variable(s) depending on it
  """
  gv_path = 'group_vars.netlab_config_mode'       # Setup: the path to the relevant group var
  nm_values = ['netmiko']                         # ... and the netmiko-based config methods
  if pname == 'libvirt':                          # ... which include deprecated sh/cp_sh under libvirt
    nm_values += ['sh','cp_sh']                   # TODO: remove together with the libvirt compatibility shim

  removed = False
  for gv_key in (f'{pname}.{gv_path}',gv_path):   # Now try provider-specific and generic group var
    if gv_key not in ddata:                       # No opinion on config mode, check the less-specific value
      continue
    if ddata.get(gv_key,None) not in nm_values:   # No problem with the most-specific value, return
      return removed                              # ... reporting what we found so far
    ddata.pop(gv_key)                             # The group variable is present and netmiko-based
    removed = True                                # ... remove it, but also check the less-specific value

  return removed                                  # Report what we found

def check_netmiko_config_mode(topology: Box) -> None:
  """
  Check all devices used in the lab for netmiko config modes, generate warning if netmiko is missing
  """

  defaults = topology.defaults
  if defaults.get('netmiko.installed',importlib.util.find_spec('netmiko')):
    return                                        # Someone claims using netmiko is OK. Fine with me

  checked_devices = set()
  netmiko_miss_list = []
  netmiko_rq_list = []

  for n_data in topology.nodes.values():
    n_device = n_data.device
    n_provider = devices.get_provider(n_data,defaults)
    ck_key = f'{n_device}/{n_provider}'
    if ck_key in checked_devices:                 # Did we already check this device?
      continue                                    # Cool, move on

    checked_devices.add(ck_key)
    d_data = defaults.devices[n_device]
    if netmiko_fallback_config_mode(d_data,n_provider):
      features = devices.get_device_features(n_data,defaults)
      if features.get('netmiko.required',False):
        netmiko_rq_list.append(n_device)
      else:
        netmiko_miss_list.append(n_device)

  if topology.get('_input.report_only',False):     # Transformed topology used only for reporting (netlab graph...)
    return                                        # ... missing netmiko does not matter

  nm_hints = 'use "netlab install netmiko" to install Netmiko and Paramiko libraries'
  if netmiko_rq_list:
    log.error(
      f'netlab needs Netmiko library to work with device(s) {",".join(netmiko_rq_list)}',
      category=log.MissingDependency,
      module='netmiko',
      more_hints=nm_hints,
      doc_url='netlab/install/#netlab-install')

  if netmiko_miss_list:
    log.warning(
      text=f'Netmiko is not installed, device(s) {",".join(netmiko_miss_list)} will be configured with Ansible',
      flag='installed',
      module='netmiko',
      more_hints=nm_hints,
      doc_url='netlab/install/#netlab-install')

"""
Set up the default loopback interface
"""
def augment_loopback_interface(n: Box, pools: Box, topology: Box) -> None:
  lb_value = n.get('loopback',None)
  lb_ifname = devices.get_loopback_name(n,topology)

  if lb_value is False:                           # If 'loopback' is set to false, the user doesn't want it
    n.pop('loopback',None)                        # ... so remove any loopback data
    return                                        # ... and get out
  elif lb_value is True:                          # Or maybe the user is adamant he wants a loopback?
    n.loopback = {}                               # ... we can do that, will start with no extra data
  elif lb_value is None:                          # Oh, the user doesn't care
    if n.get('role','router') != 'router':        # ... so they will not get a loopback for a non-router device
      return
    if not lb_ifname:                             # ... we can also skip lookbacks for routers that can't configure them
      return

  if not lb_ifname:                               # We need/want a loopback. Did we get a usable loopback name?
    log.error(
      f'Device {n.device} (node {n.name}) cannot have loopback interfaces',
      category=log.IncorrectType,
      module='nodes',
      doc_url='platforms/#platform-initial-config')

  n.loopback.type = 'loopback'                    # Back to regular programming: set loopback interface data
  n.loopback.neighbors = []
  n.loopback.virtual_interface = True
  n.loopback.ifindex = 0
  n.loopback.ifname = lb_ifname

  pool = n.get('loopback.pool','loopback')
  prefix_list = addressing.get(pools,[ pool ],n.id)

  for af in log.AF_LIST:                          # Merge pool-allocated loopback prefixes with static data
    if af not in prefix_list:                     # pool data has nothing about this AF
      continue
    if prefix_list[af] is False:                  # AF explicitely disabled in the pool
      continue                                    # ... skip AF allocation
    if prefix_list[af] is True:                   # Pool specifies unnumbered/LLA address -- useless on loopbacks
      log.error(
        f"Address pool {pool} cannot contain unnumbered/LLA addresses",
        category=log.IncorrectType,
        module='nodes',
        doc_url='nodes/#node-loopback')
      continue
    if n.loopback.get(af,True) is not True:       # Static loopback address
      continue
    if prefix_list[af].prefixlen == prefix_list[af].max_prefixlen:
      n.loopback[af] = str(prefix_list[af])
    else:
      n.loopback[af] = addressing.get_nth_ip_from_prefix(prefix_list[af],1)

  for af in log.AF_LIST:
    if af in n.loopback:
      if n.loopback[af] is False:                 # Disabled AF on loopback interface?
        n.loopback.pop(af)                        # ... get rid of it and move on
        continue
      if isinstance(n.loopback[af],str):          # If we have a valid loopback address
        n.af[af] = True                           # ... set the node.af data structure
        continue

      log.error(
        f'{af} address on the main loopback interface of node {n.name} must be a CIDR prefix',
        category=log.IncorrectType,
        module='nodes',                           # ... otherwise report an error
        doc_url='nodes/#node-loopback')

  links.check_interface_host_bits(n.loopback,n)

"""
Add device data to nodes
"""

def find_node_device(n: Box, topology: Box) -> bool:
  if 'device' not in n:
    n.device = topology.defaults.device

  if not n.device:
    u_node = n.get('unmanaged',False)
    log.error(
      f'No device type specified for {"unmanaged " if u_node else ""}node {n.name} and there is no default device type',
      log.MissingValue,
      'nodes',
      hint='unmanaged_device' if u_node else None,
      doc_url='defaults/#default-device-type')
    return False

  try:
    must_be_device(n,'device',f'nodes.{n.name}',module='nodes',_abort=True)
  except Exception:
    return False

  devtype = n.device

  dev_def = topology.defaults.devices[devtype]
  if not isinstance(dev_def,Box):
    log.fatal(f"Device data for device {devtype} must be a dictionary")

  # Force a device-specific provider if it's specified and different from the lab provider
  #
  if 'provider' in dev_def and dev_def.provider != topology.provider:
    n.provider = dev_def.provider

  if dev_def.get('node.module') and 'module' not in n:      # Have to copy default device module into node data
    n.module = dev_def.node.module                          # ... before modules are initialized

  for group in dev_def.features.get('group',[]):
    groups.add_node_to_group(n.name,group,topology)

  p_list = dev_def.get('plugin',None) or []                 # Check the required plugins
  for plugin in [ p_list ] if isinstance(p_list,str) else p_list:
    requires_plugin(n,plugin,topology)

  return True

"""
Find the image/box for the container/device
"""
def find_node_image(n: Box, topology: Box) -> bool:
  provider = devices.get_provider(n,topology.defaults)

  pdata = devices.get_provider_data(n,topology.defaults)
  if 'node' in pdata:
    if not isinstance(pdata.node,Box):    # pragma: no cover
      log.fatal(f"Node data for device {n.device} provider {provider} must be a dictionary")
      return False
    n[provider] = pdata.node + n.get(provider,{})

  if n.box:
    return True

  if 'image' in n:
    n.box = n.image
    n.pop('image',None)
    return True

  if 'image' in topology.defaults.devices[n.device]:
    if not must_be_string(topology.defaults.devices[n.device],'image',f'defaults.devices.{n.device}',module='nodes'):
      return False

    n.box = topology.defaults.devices[n.device].image
    return True

  if 'image' in pdata:
    if not must_be_string(pdata,'image',f'defaults.devices.{n.device}.{provider}.image',module='nodes'):
      return False

    n.box = pdata.image
    return True

  log.error(
    f'No image specified for device {n.device} (provider {provider}) used by node {n.name}',
    log.MissingValue,
    'nodes',
    doc_url='defaults/#default-device-image')

  return False

"""
Validate provider setting used in a node
"""

def validate_node_provider(n: Box, topology: Box) -> bool:
  if not 'provider' in n:
    return True

  if n.provider == topology.get('provider',None):
    n.pop('provider',None)
    return True

  if not n.provider in topology.defaults.providers[topology.provider]:
    log.error(
      f'Provider {n.provider} specified in node {n.name} is not compatible with lab topology provider {topology.provider}',
      log.IncorrectValue,
      'nodes',
      doc_url='labs/multi-provider/#labs-multi-provider')
    return False

  topology[topology.provider].providers[n.provider] = True
  return True

"""
Add provider data to nodes:

* Check whether the node device exists
* Copy device.provider.node into node.provider
* Get device image
"""
def augment_node_provider_data(topology: Box) -> None:
  if not topology.defaults.devices:
    log.fatal('Device defaults (defaults.devices) are missing')

  for name,n in topology.nodes.items():
    if not validate_node_provider(n,topology):
      continue

    if not find_node_device(n,topology):
      continue

    if not find_node_image(n,topology):
      continue

"""
Add system data to devices -- hacks that are not yet covered in the settings structure
"""
def augment_node_system_data(topology: Box) -> None:
  if 'mtu' in topology.defaults.get('interfaces',{}):
    d_mtu = topology.defaults.interfaces.mtu
    mtu_attr = topology.defaults.attributes.node.mtu                    # Use the limits from the node MTU attribute
    if not is_true_int(d_mtu) or not mtu_attr.min_value <= d_mtu <= mtu_attr.max_value:
      log.error(
        f'defaults.interfaces.mtu setting should be an integer between {mtu_attr.min_value} and {mtu_attr.max_value}',
        log.IncorrectValue,
        'topology',
        doc_url='links/#links-mtu')
    else:
      for n in topology.nodes.values():
        if not 'mtu' in n:
          n.mtu = topology.defaults.interfaces.mtu

"""
augment_node_device_data: copy attributes that happen to be node attributes from device defaults into node data
"""

def augment_node_device_data(n: Box, topology: Box) -> None:
  defaults = topology.defaults
  node_attr = defaults.attributes.get('node',[])
  dev_data  = devices.get_consolidated_device_data(n,defaults)

  for attr in node_attr:                      # Copy known node attributes from device+provider data into node data
    if attr in dev_data and not attr in n:
      n[attr] = dev_data[attr]

  if 'node' in defaults.devices[n.device]:    # Copy everything within device (but not provider) node dictionary into node data
    for k in defaults.devices[n.device].node.keys():
      if not k in n:
        n[k] = defaults.devices[n.device].node[k]

  if n.device in topology:                        # Do we have global device-specific settings?
    n[n.device] = topology[n.device] + n[n.device]

  if dev_data.get('daemon',False):                # Special handling of daemons
    n._daemon = True                              # First, set the daemon flag so we don't have to look up the device data
    n._daemon_parent = dev_data.daemon_parent     # Next, remember the parent device -- we need that in template search paths
    if 'daemon_config' in dev_data:               # Does the daemon need special configuration files?
      skip_config = n.get('skip_config',[])       # Do we need to skip some daemon configs?
      n._daemon_config = {
        k:v for k,v in dev_data.daemon_config.items()
          if k not in skip_config }               # Save adjusted daemon_config for later (clab binds or Ansible playbooks)

  if 'node_config' in dev_data:                   # Do we have a node with non-Ansible configuration templates?
    n._node_config = dev_data.node_config         # Remember the templates

  # Do a sanity check on non-Ansible config dictionaries. Remove faulty values to prevent downstream crashes
  #
  for kw in ('daemon','node'):
    attr_kw = f'_{kw}_config'
    if attr_kw in n and not isinstance(n[attr_kw],Box):
      log.error(
        f"{attr_kw} node attribute for node {n} must be a dictionary",
        module='nodes',
        category=log.IncorrectType)
      n.pop(attr_kw,None)

  features = devices.get_device_features(n,defaults)

  role = n.get('role',None)
  if role:
    allowed_roles = features.initial.get('roles',['router'])
    if role not in allowed_roles:
      d_provider = devices.get_provider(n,defaults)
      log.warning(
        text=f"Node {n.name} (device {n.device}/provider {d_provider}) cannot have role '{role}'",
        more_hints=[ f'Allowed roles for this device type are: {",".join(allowed_roles) }' ],
        flag='nodes.roles',
        category=log.IncorrectType,
        module='nodes',
        doc_url='platforms/#platform-host')

  if not features.get('initial.reload',False):
    append_to_list(topology.groups.netlab_no_reload,'members',n.name)
  if not features.get('initial.collect',False):
    append_to_list(topology.groups.netlab_no_collect,'members',n.name)

'''
Main node transformation code

* set node ID
* copy device data from defaults
* set management IP and MAC addresses
'''
def transform(topology: Box, defaults: Box, pools: Box) -> None:
  MAX_NODE_ID = global_vars.get_const('MAX_NODE_ID',150)

  for name,n in topology.nodes.items():
    if 'id' not in n:                                       # No static node ID, will be assigned later
      continue
    if not reserve_id(n.id):
      log.error(
        f'Duplicate static node ID {n.id} on node {n.name}',
        log.IncorrectValue,
        more_hints='Conflicts with gateway ID' if n.id==topology.get('gateway.id') else '', 
        module='nodes',
        doc_url='nodes/#node-augment')

  log.exit_on_error()
  set_id_counter('node_id',1,MAX_NODE_ID)
  for name,n in topology.nodes.items():
    if not 'id' in n:
      n.id = get_next_id('node_id',hint='Change defaults.const.MAX_NODE_ID parameter to increase the maximum node ID')

    if not n.name: # pragma: no cover (name should have been checked way before)
      log.fatal(f"Internal error: node does not have a name {n}",'nodes')
      return

    augment_node_device_data(n,topology)

    n.af = {}                                                 # Nodes must have AF attribute

    augment_mgmt_if(n,defaults,topology.addressing.mgmt)
    providers.execute_node("augment_node_data",n,topology)
    augment_loopback_interface(n,pools,topology)

  check_duplicate_mgmt_addr(topology)
  check_netmiko_config_mode(topology)

'''
Cleanup non-Ansible configuration file data -- remove all daemon/node config mappings that
are not used by a module, a plugin (based on "config" data) or a device itself
'''
def cleanup_non_ansible_config(n: Box) -> None:
  for kw in ('_daemon_config','_node_config'):
    if kw not in n:
      continue
    for k in list(n[kw].keys()):
      if k.startswith('_'):                                   # Skip internal mappings (will have to be redone later)
        continue

      kn = k.replace('@','.')                                 # A workaround for aggressive de-dotting
      # Leave config mappings for device configuration, module configuration, or extra configs
      # ... also, build netlab_ansible_skip_module list because the module will be configured
      # ... in another way
      #
      if kn == n.device or kn in n.get('module',[]) or kn in n.get('config',[]) or kn == 'initial':
        data.append_to_list(n,'netlab_ansible_skip_module',kn)
      else:
        n[kw].pop(k,None)                                     # Config template not used, remove it

def check_unique_ifnames(n: Box) -> None:
  '''
  Check uniqueness of interface names
  '''
  ifnames: dict = {}
  for intf in n.interfaces:
    if 'ifname' not in intf:
      log.fatal(f'Interfaces {intf.ifindex} on node {n.name} does not have an interface name')
    if intf.ifname in ifnames:
      log.error(
        f'Node {n.name} has overlapping interface name {intf.ifname} ' +\
        f'between interfaces #{intf.ifindex} and #{ifnames[intf.ifname].ifindex}',
        category=log.IncorrectValue,
        module='nodes',
        doc_url='links/#links-ifname')
    else:
      ifnames[intf.ifname] = intf

def get_node_interface(
      ndata: Box,
      ifindex: typing.Optional[int] = None,
      ifname: typing.Optional[str] = None
    ) -> typing.Optional[Box]:
  '''
  Get the node interface with the specified ifindex
  '''
  for intf in ndata.interfaces:
    if ifindex is not None and intf.ifindex == ifindex:
      return intf
    if ifname is not None and intf.ifname == ifname:
      return intf

  return None

'''
Cleanup node MTU values:

* Check the minimum and maximum MTU values
* For devices with system MTU remove the interface MTU values identical to system MTU
* Set _use_ip_mtu flag if the interface MTU is lower than min_phy_mtu

Also, throw errors if:

* MTU is lower than 1280 but the node uses IPv6
* MTU is lower than min_mtu or higher than max_mtu
'''
def cleanup_mtu(node: Box, topology: Box) -> None:
  features = devices.get_device_features(node,topology.defaults).initial
  system_mtu = bool(features.system_mtu) and 'mtu' in node
  if system_mtu:
    if 'min_phy_mtu' in features and node.mtu < features.min_phy_mtu:
      log.error(
        f'Node MTU {node.mtu} on node {node.name} is lower than the minimum physical ' + \
        f'MTU for {node.device} ({features.min_phy_mtu})',
        category=log.IncorrectValue,
        doc_url='platforms/#platform-initial-interfaces')
    elif 'min_mtu' in features and node.mtu < features.min_mtu:
      log.error(
        f'Node MTU {node.mtu} on node {node.name} is lower than the minimum MTU for {node.device} ({features.min_mtu})',
        category=log.IncorrectValue,
        doc_url='platforms/#platform-initial-interfaces')
    elif 'ipv6' in node.get('af',{}) and node.mtu < 1280:
      log.error(
        f'Node MTU cannot be lower than 1280 on IPv6-enabled devices. Node {node.name} has MTU {node.mtu}',
        category=log.IncorrectValue,
        doc_url='links/#links-mtu')
    if 'max_mtu' in features and node.mtu > features.max_mtu:
      log.error(
        f'Node MTU {node.mtu} on node {node.name} is higher than the maximum MTU for {node.device} ({features.max_mtu})',
        category=log.IncorrectValue,
        doc_url='platforms/#platform-initial-interfaces')

  for intf in node.interfaces:
    if 'mtu' not in intf:
      continue
    if system_mtu and intf.mtu == node.mtu:
      intf.pop('mtu',None)
      continue
    if 'max_mtu' in features and intf.mtu > features.max_mtu:
      log.error(
        f'Interface MTU {intf.mtu} on node {node.name}/{intf.ifname}({intf.name}) is higher '+\
        f'than the maximum MTU for {node.device} ({features.max_mtu})',
        category=log.IncorrectValue,
        doc_url='platforms/#platform-initial-interfaces')
    if 'min_mtu' in features and intf.mtu < features.min_mtu:
      log.error(
        f'Interface MTU {intf.mtu} on node {node.name}/{intf.ifname}({intf.name}) is lower '+\
        f'than the minimum MTU for {node.device} ({features.min_mtu})',
        category=log.IncorrectValue,
        doc_url='platforms/#platform-initial-interfaces')
    elif 'ipv6' in intf and intf.mtu < 1280:
      log.error(
        f'IPv6-enabled interface {intf.ifname}({intf.name}) on node {node.name} cannot have '+\
        f'MTU lower than 1280 (now: {intf.mtu})',
        category=log.IncorrectValue,
        doc_url='links/#links-mtu')
    if 'min_phy_mtu' in features and intf.mtu < features.min_phy_mtu:
      intf._use_ip_mtu = True

'''
Final cleanup of node data
'''
'''
check_ipv6_support -- report IPv6 addresses on devices that cannot configure them
(initial.ipv6 feature set to False). Reports a single error per node.
'''
def check_ipv6_support(node: Box, topology: Box) -> None:
  features = devices.get_device_features(node,topology.defaults)
  if features.get('initial.ipv6',None) is not False:
    return

  lb_data = node.get('loopback',None)
  intf_list = ([ lb_data ] if isinstance(lb_data,Box) else []) + node.get('interfaces',[])
  for intf in intf_list:
    if 'ipv6' not in intf:
      continue
    log.warning(
      text=f'Device {node.device} (node {node.name}) cannot have IPv6 addresses',
      more_data=f'Found an IPv6 address on {intf.get("ifname","loopback")} ({intf.get("name","loopback")})',
      flag='nodes.ipv6',
      category=log.IncorrectValue,
      module='nodes',
      doc_url='platforms/#platform-initial-addresses')
    return

'''
check_bandwidth_support -- warn the user when a device that cannot configure interface
bandwidth (initial.bandwidth feature is not set) has interfaces with 'bandwidth' attribute

The bandwidth is only relevant to routing protocols, so we don't check non-router nodes
'''
def check_bandwidth_support(node: Box, topology: Box) -> None:
  if node.get('role','router') != 'router':
    return

  features = devices.get_device_features(node,topology.defaults)
  if features.get('initial.bandwidth',False):
    return

  bw_list = [ f'{intf.ifname}({intf.get("name","")})' for intf in node.get('interfaces',[]) if 'bandwidth' in intf ]
  if bw_list:
    log.warning(
      text=f'Device {node.device} (node {node.name}) cannot configure interface bandwidth',
      more_data=f'Interface(s) with bandwidth attribute: {", ".join(bw_list)}',
      flag='nodes.bandwidth',
      module='nodes',
      doc_url='platforms/#platform-initial-interfaces')

def cleanup(topology: Box) -> None:
  plugin_config = topology.get('_plugin_config',[])

  for name,n in topology.nodes.items():
    check_unique_ifnames(n)
    check_ipv6_support(n,topology)
    check_bandwidth_support(n,topology)
    cleanup_mtu(n,topology)
    cleanup_non_ansible_config(n)

    # Put plugin configs in front of node custom configs
    if 'config' in n:
      n.config = [ cfg for cfg in n.config if cfg in plugin_config ] + \
                 [ cfg for cfg in n.config if cfg not in plugin_config ]

  topology.pop('_plugin_config',None)

'''
Return a copy of the topology (leaving original topology unchanged) with unmanaged devices removed
'''
def ghost_buster(topology: Box) -> Box:
  log.print_verbose('Removing unmanaged devices from topology')
  # Create a copy of topology
  topo_copy = data.get_box(topology)
  
  # Remove all nodes with "unmanaged" flag set
  topo_copy.nodes = { k:v for k,v in topo_copy.nodes.items() if not v.get('unmanaged',False) }

  # Remove unmanaged nodes frop links
  for link in topo_copy.links:
    o_cnt = len(link.interfaces)
    link.interfaces = [ intf for intf in link.interfaces if intf.node in topo_copy.nodes ]
    if len(link.interfaces) == o_cnt:                   # No changes in interfaces, move on
      continue

    if link.node_count == o_cnt:                        # Adjust link count only if nobody hacked it (example: libvirt)
      link.node_count = len(link.interfaces)

    if o_cnt == 2:                                      # What seems like a P2P link might have become a stub link
      link.type = links.get_default_link_type(link)     # But don't change LAN links to P2P links

    # Oh, and based on the new link type we might need a bridge name
    links.set_link_bridge_name(link,{'name': topology.name } + topo_copy.get('defaults',{}))

  # Finally, remove links between unmanaged nodes
  topo_copy.links = [ link for link in topo_copy.links if link.node_count > 0 ]

  return topo_copy
