#
# Dynamic module transformation framework
#
# Individual configuration modules are defined as Python files within this directory inheriting
# Module class and adding transformation methods
#
import typing

from box import Box

# Related modules
from .. import data
from ..augment import devices
from ..data.types import must_be_list
from ..utils import log
from ..utils import sort as _sort
from ..utils.callback import Callback

# List of attributes we don't want propagated from defaults to global/node
#
no_propagate_list = [
  "attributes", "extra_attributes", "features", "feature_defaults", "hooks",
  "requires", "supported_on", "no_propagate",
  "config_after", "transform_after", "warnings", "doc_url" ]

"""
Return the authoritative list of all modules.

A module is a top-level 'defaults' dictionary key if the value is a dictionary with 'supported_on' key
"""
def list_of_modules(topology: Box) -> list:
  if not '_modlist' in topology.defaults._globals:
    topology.defaults._globals._modlist = [
      m for m in topology.defaults.keys() \
        if isinstance(topology.defaults[m],dict) \
          and 'supported_on' in topology.defaults[m] ]

  return topology.defaults._globals._modlist

class _Module(Callback):

  def __init__(self, data: Box) -> None:
    pass

  @classmethod
  def load(self, module: str, data: Box) -> typing.Any:
    module_name = __name__+"."+module
    obj = self.find_class(module_name,abort=True)
    if obj:
      return obj(data)
    else:
      return _Module(data)

"""
pre_default: execute before any validation checks to set up any data structures that might affect other modules
"""
def pre_default(topology: Box) -> None:
  adjust_modules(topology)
  log.exit_on_error()

  module_transform("pre_default",topology)
  node_transform("pre_default",topology)
  link_transform("pre_default",topology)
  if 'module' in topology:
    topology.defaults.module = topology.module

"""
pre_transform: executed just before the main data model transformation is started

* Adjust global and node data structures
* Call module-specific node transformation code
* Call module-specific link transformation code
"""
def pre_transform(topology: Box) -> None:
  module_validate(topology)
  log.exit_on_error()

  module_transform("pre_transform",topology)
  node_transform("pre_transform",topology)
  link_transform("pre_transform",topology)
  log.exit_on_error()

"""
pre/post_node_transform: executed just before/after the node data model transformation is started

"""
def pre_node_transform(topology: Box) -> None:
  module_transform("pre_node_transform",topology)
  node_transform("pre_node_transform",topology)
  link_transform("pre_node_transform",topology)

def post_node_transform(topology: Box) -> None:
  module_transform("post_node_transform",topology)
  node_transform("post_node_transform",topology)
  link_transform("post_node_transform",topology)

"""
pre/post_link_transform: executed just before/after the link data model transformation is started

"""
def pre_link_transform(topology: Box) -> None:
  module_transform("pre_link_transform",topology)
  node_transform("pre_link_transform",topology)
  link_transform("pre_link_transform",topology)

def post_link_transform(topology: Box) -> None:
  module_transform("post_link_transform",topology)
  node_transform("post_link_transform",topology)
  link_transform("post_link_transform",topology)

"""
post_transform:
  execute module-specific code after the main link- and node
  transformations has completed
"""
def post_transform(topology: Box) -> None:
  check_supported_node_devices(topology)       # A bit late, but we can do this check only after node data has been adjusted
  log.exit_on_error()
  copy_node_data_into_interfaces(topology)     # Copy node attributes that match interface attributes into interfaces
  module_transform("post_transform",topology)
  node_transform("post_transform",topology)
  link_transform("post_transform",topology)

"""
cleanup: execute final cleanup actions
"""
def cleanup(topology: Box) -> None:
  module_transform("cleanup",topology)
  node_transform("cleanup",topology)
  link_transform("cleanup",topology)

"""
remove_module: Remove a module from a node
"""
def remove_module(node: Box, module: str, extra: list = []) -> None:
  for attr in extra + [ module ]:
    node.pop(attr,None)                                     # Remove node configuration
    for intf in [ intf for intf in node.interfaces if attr in intf ]:
      intf.pop(attr,None)                                   # Remove interface configuration

  node.module = [ m for m in node.module if m != module ]   # Remove module from the list of node modules

"""
Should we propagate global modules to a node?

This function is called during module initialization, but also very early in the
transformation process during BGP group creation, so we cannot assume that
node.device is set
"""
def propagate_global_modules(n: Box, topology: Box) -> bool:
  if 'device' not in n:                                     # Device might not be set yet
    if 'device' not in topology.defaults:                   # Do we have a default device?
      return False                                          # ... we'll have a problem anyway, so we can return whatever

    n = n + {'device': topology.defaults.device}            # Assume default device

  if not isinstance(n.device,str):                          # Invalid device type, reported by the node validation
    return False

  if n.device not in topology.defaults.devices:             # Have to do one more check for valid device type
    return False                                            # ... because we cannot assume it has been checked

  daemon   = devices.get_device_attribute(n,'daemon',topology.defaults) or False
  is_host  = devices.get_device_attribute(n,'role',topology.defaults) == 'host' or n.get('role') == 'host'

  return not is_host or daemon

# Set default list of modules for nodes without specific module list
#
def augment_node_module(topology: Box) -> None:
  g_module = topology.get('module',[])
  mod_list = sorted(list_of_modules(topology))

  for name,n in topology.nodes.items():
    if 'module' in n:
      must_be_list(
        parent=n,
        key='module',
        path=f'nodes.{name}',
        create_empty=False,
        valid_values=mod_list)
    else:
      # Copy global modules (if they exist) into non-host nodes
      #
      # non-host nodes are nodes that do not have 'role' set to 'host' or have 'daemon' set to True
      #
      if g_module and propagate_global_modules(n,topology):
        n.module = g_module

# Check whether the modules defined on individual nodes are valid module names
# and supported by the node device type
#
def check_supported_node_devices(topology: Box) -> None:
  for name,n in topology.nodes.items():
    for m in n.get("module",[]):                                # Iterate across all modules used by a node
      if not m in topology.defaults:                            # Do we know about the module?
        log.error(
          f"Unknown module {m} used by node {name}",
          log.IncorrectValue,
          'modules',
          doc_url='modules/#topo-modules')
        continue
      mod_def = topology.defaults[m]
      if not n.device in mod_def.supported_on:                  # ... and is the device on the list?
        log.error(
          f"Device type {n.device} (node {name}) does not support module {m}",
          log.IncorrectValue,
          'modules',
          doc_url='platforms/#platform-routing-support')
        continue
      if not isinstance(mod_def.supported_on[n.device],Box):    # Provider-specific support?
        continue

      d_provider = devices.get_provider(n,topology.defaults)    # Check per-provider support status
      if not mod_def.supported_on[n.device].get(d_provider,False):
        log.error(
          f"Device type {n.device} (node {name}) does not support module {m} with provider {d_provider}",
          log.IncorrectValue,
          'modules',
          doc_url='platforms/#platform-routing-support')
        continue

# Merge global module parameters with per-node module parameters
#
# Remove "no_propagate" values (default: "attributes")
# before merging the global settings
#

def merge_node_module_params(topology: Box) -> None:
  for name,n in topology.nodes.items():
    if 'module' in n:
      for m in n.module:
        if not m in topology.defaults:      # Cannot propagate parameters of unknown module
          continue                          # ... error will be reported later
        if m in n and n[m] is None:         # Module key without a value == no module settings
          n[m] = data.get_empty_box()
        if m in n and not isinstance(n[m],Box):
          continue                          # Invalid node module settings, attribute validation will report them
        if m in topology and topology[m] is None:
          topology[m] = data.get_empty_box()
        if m in topology and isinstance(topology[m],Box):
          global_settings = get_propagated_global_module_params(m,topology.get(m,{}),topology.defaults[m])
          if global_settings:
            n[m] = global_settings + n[m]

        dev_settings = devices.get_device_attribute(n,m,topology.defaults)
        if dev_settings:
          n[m] = get_propagated_global_module_params(m,dev_settings,topology.defaults[m]) + n[m]

        if isinstance(topology.defaults[m],dict):
          default_settings = get_propagated_global_module_params(m,topology.defaults[m],topology.defaults[m])
          if default_settings:
            n[m] = default_settings + n[m]

# Get propagated global parameters from settings (top-level or device-level)
#
# settings - dictionary with module settings
# mod_settings - default module settings
#
def get_propagated_global_module_params(module: str, settings: Box,mod_settings: Box) -> Box:
  global no_propagate_list

  global_copy = data.get_box(settings)         # Make a fresh copy of the settings
  no_propagate = list(no_propagate_list)       # ... and global no_propagate list
  if "no_propagate" in mod_settings:
    no_propagate.extend(mod_settings.no_propagate)
  no_propagate.extend([ k for k in mod_settings.keys() if "no_propagate" in k ])
  for remove_key in no_propagate:
    global_copy.pop(remove_key,None)
  return global_copy

'''
adjust_global_modules: last phase of global module adjustments

* add node-specific modules into global list of modules after the node
  modules have been set to default global values
* merge default settings with global settings
* copy global settings into node settings (apart from no_propagate attributes)
'''
def adjust_global_modules(topology: Box) -> None:
  if 'module' in topology:
    mod_list = sorted(list_of_modules(topology))
    must_be_list(
      parent=topology,
      key='module',
      path='topology',
      create_empty=False,
      valid_values=mod_list)

  mods = list(topology.module)
  for name,n in topology.nodes.items():
    if not 'module' in n:
      continue

    mods.extend(n.module)

  if not mods:
    topology.pop('module',None)
  else:
    topology.module = sorted(set(mods))

"""
Merge default module parameters with global module parameters

A caveat: don't merge key specified in defaults "no_propagate" list --
forces us to do a deep copy of global parameters, and then eliminate
the ones we don't want.

We couldn't just iterate because we need a deep merge, and we can't remove
the no_propagate parameters from the global settings because they might be
needed in further transformation code.
"""

def merge_global_module_params(topology: Box) -> None:
  global no_propagate_list

  for m in topology.module:                                     # Iterate over all configured modules
    if not m in topology.defaults:                              # Does this module have defaults?
      log.error(
        f"Unknown module {m} (we found no system defaults for it)",
        log.IncorrectValue,
        'module',
        doc_url='modules/#modules-specify')
      continue                                                  # Nope. Weird, but doesn't matter right now.
    mod_def = topology.defaults[m]
    if not isinstance(mod_def,dict):                            # Are module defaults a dict?
      log.fatal(f"Defaults for module {m} should be a dict")    # Nope? Too bad, crash right now, we can't live like that...

    default_copy = data.get_box(mod_def)                        # Got module defaults. Now copy them (we're gonna clobber them)
    no_propagate = list(no_propagate_list)                      # Always remove these default attributes (and make a fresh copy of the list)
    no_propagate.extend(default_copy.get("no_propagate", []))   # ... and whatever the module wishes to be removed
    no_propagate.extend([ k for k in mod_def.keys() if "no_propagate" in k ])
                                                                # ... including all attributes with 'no_propagate' in the name
    for remove_key in no_propagate:                             # We got the list of unwanted attributes.
      default_copy.pop(remove_key,None)                         # ... remove them with extreme prejudice

    if m in topology and topology[m] is None:    # Module key without a value == no module settings
      topology[m] = data.get_empty_box()
    if m in topology and not isinstance(topology[m],Box):
      continue                                   # Invalid global module settings, attribute validation will report them
    if len(default_copy):                        # Anything left? Let's merge it with existing settings
      topology[m] = default_copy + topology[m]   # Have to use this convoluted way to prevent generating empty dict

  reorder_node_modules(topology,'transform_after')

'''
adjust_modules: somewhat intricate multi-step config module adjustments

* Set node default modules based on global modules
* Adjust global module list based on node modules + copy default settings into topology settings
* Check whether the module parameters specified globally, or on node/link level, are valid
* Merge global module parametres into nodes
'''
def adjust_modules(topology: Box) -> None:
  augment_node_module(topology)
  adjust_global_modules(topology)
  if not 'module' in topology:
    return
    
  log.exit_on_error()
  module_transform("init",topology)
  merge_node_module_params(topology)
  merge_global_module_params(topology)

"""
Validate module parameters and dependencies
"""
def module_validate(topology: Box) -> None:
  check_module_dependencies(topology)

"""
check_module_dependencies:

For every module used by the topology, check is the module has "requires" attribute, and if
it does, check that everything in that list is also in the topology modules list.
"""
def check_module_dependencies(topology:  Box) -> None:
  fcache: dict = {}

  for m in topology.get("module",[]):               # Use this format in case we don't use any modules
    mod_def = topology.defaults.get(m,{})           # Get module defaults
    if mod_def:                                     # Are they meaningful?
      mod_requires = topology.defaults[m].get('requires',[])
      for rqm in mod_requires:                      # Loop over prerequisite modules
        if not rqm in topology.module:              # Now we can be explicit - we know topology.modules exists
          log.error(
            f"Module {m} requires module {rqm} which is not enabled in your topology",
            log.MissingValue,
            'modules',
            doc_url='modules/#topo-modules')

      for n in topology.nodes.values():                   # Now iterate over nodes and check device-specific requirements
        if not m in n.get('module',[]):                   # Is the module we're currently checking used by this node?
          continue                                        # ... nope, no worries, move on
        features = fcache.get(n.name) or \
                     devices.get_device_features(n,topology.defaults)
        fcache[n.name] = features                         # Get device features and save them in per-node cache
        if m in features and isinstance(features[m],Box): # If the module has device feature flags, add device requirements to global ones
          node_requires = mod_requires + features[m].get('requires',[])
        else:
          node_requires = mod_requires                    # ... otherwise use global module requirements
        for rqm in node_requires:                         # Iterate over module requirements for this node (global + device-specific)
          if not rqm in n.get('module'):                  # ... is required module listed in the node?
            log.error(
              f"Module {m} on device {n.device} (node {n.name}) requires {rqm} module",
              log.IncorrectValue,
              'modules',
              doc_url='modules/#topo-modules')

"""
reorder_node_modules:

For every node with at least two modules: sort the list of modules based on their _requires_ and
_config_after_/_transform_after_ dependencies preserving the original order as much as possible.
"""

def reorder_node_modules(topology: Box, secondary_sort: str = "config_after") -> None:
  mod_list = topology.get('module',[])
  x_mod = topology.get('_extra_module',[])
  mod_list += [ m for m in x_mod if m not in mod_list ]
  if mod_list:
    topology.module = sort_module_list(mod_list,topology.defaults, secondary_sort)
    topology.defaults.module = topology.module

  for name,n in topology.nodes.items():
    if 'module' in n:
      n.module = sort_module_list(n.module,topology.defaults, secondary_sort)

def sort_module_list(mods: list, mod_params: Box, secondary_sort: str = "config_after") -> list:
  mods = [ m for m in mods if m in mod_params ]
  return _sort.dependency(mods,lambda m: mod_params[m].get('requires',[]) + mod_params[m].get(secondary_sort,[]))

"""
Copy node data into interface data:

For every module configured on a node, merge attributes listed in node_copy list
from node data to interface data.

Example: copy node-level OSPF area into interfaces that don't have explicit area configuration.
"""

def copy_node_data_into_interfaces(topology: Box) -> None:
  for n in topology.nodes.values():
    for m in n.get('module',[]):                                 # Iterate over node modules
      mod_attr = topology.defaults[m].attributes                 # ... get a pointer to module attributes to make code easier to read
      if not mod_attr.node_copy:                                 # Any copyable attributes for this module?
        continue                                                 # ... nope, get out of here

      copy_attr = data.get_box({ k: v
        for k,v in n.get(m,{}).items()
          if k in mod_attr.node_copy })                          # Build a Box of node attributes that could be copied to interfaces

      for intf in n.get('interfaces',[]):                        # We might have some work to do, iterate over all interfaces
        if not isinstance(intf.get(m,{}),dict):                  # ... if the interface module data is not a dict, we can't merge
          continue
        vrf_attr = data.get_empty_box()                          # Assume we have no VRF attributes
        if 'vrf' in intf and mod_attr.vrf_aware:                 # Do we have to deal with VRF-aware attributes?
          vrf_mod_data = n.vrfs[intf.vrf].get(m,{})
          if not vrf_mod_data is False:                          # Deal with things like 'ospf: False' on VRF level
            vrf_attr = data.get_box({ k: v
              for k,v in vrf_mod_data.items()
                if k in mod_attr.vrf_aware })                    # Build a Box of VRF attributes that could be copied to interfaces

        if copy_attr or vrf_attr:                                # ... modify interface data only if we have something to merge
          intf[m] = copy_attr + vrf_attr + intf[m]

"""
get_effective_module_attribute:

Walk through the inheritance chain as supplied by the caller and extract desired module attribute
"""
def get_effective_module_attribute(
    path: str,
    intf: typing.Optional[Box] = None,
    link: typing.Optional[Box] = None,
    node: typing.Optional[Box] = None,
    topology: typing.Optional[Box] = None,
    defaults: typing.Optional[Box] = None,
    merge_dict: bool = True) -> typing.Optional[typing.Any]:

  composite_value: typing.Optional[Box] = None
  for obj in (intf,link,node,topology,defaults):            # Iterate over all supplied objects
    if obj is None:
      continue
    if data.removed_attributes(obj,path):                   # Was the specified item removed from this object?
      return composite_value                                # ... that breaks the inheritance chain, return what we got
    value = obj.get(path,None)                              # Try to get the value from current object
    if not value:
      continue
    if not isinstance(value,Box) or not merge_dict:         # We got the value, but cannot/wont merge
      return value
    if composite_value:
      composite_value = data.merge_with_removed_attributes(d_to=composite_value,d_with=value)
    else:
      composite_value = value

  return composite_value

"""
Callback transformation routines

* call_module_hook: generic function to use the specified method in the specified module
* execute_module_hooks: execute static hooks for modules with 'hooks' attribute
* module_transform: call specified method for every module used in lab topology
* node_transform: for all nodes, call specified method for every module used by the node
* link_transform: for all links, call specified method for every module used by any node on the link

Note: mod_load is a global cache of loaded modules
"""

mod_load: typing.Dict = {}

def call_module_hook(module: str, method: str, topology: Box, **kwargs: typing.Any) -> None:
  global mod_load

  if not mod_load.get(module):
    mod_load[module] = _Module.load(module,topology.get(module))
  if log.debug_active('modules'):
    if hasattr(mod_load[module],method):
      print(f'Calling module {module} {method}')
      if kwargs:
        print(f'... args: {kwargs}')
  mod_load[module].call(method,topology=topology,**kwargs)

def execute_module_hooks(method: str, topology: Box) -> None:
  for m in list_of_modules(topology):
    if method in topology.defaults[m].get('hooks',[]):
      call_module_hook(m,f'module_{method}',topology)

def module_transform(method: str, topology: Box) -> None:
  if log.debug_active('modules'):
    print(f'Processing module_{method} hooks')

  m_list = topology.get('module',[])
  m_list += [ m for m in topology.get('_extra_module',[]) if m not in m_list ]
  for m in m_list:
    call_module_hook(m,method=f'module_{method}',topology=topology)

def node_transform(method: str , topology: Box) -> None:
  if log.debug_active('modules'):
    print(f'Processing node_{method} hooks')

  for name,n in topology.nodes.items():
    for m in n.get('module',[]):
      call_module_hook(m,method=f"node_{method}",topology=topology,node=n)

def check_extra_modules(l: Box, mod_list: dict, topology: Box, topo_mods: list) -> None:
  """Checks whether the link has attributes from modules that no attached node uses"""
  if 'vlan' in l:                               # Do not check VLAN links
    return                                      # ... we don't have full visibility at this point

  extra_mod = [ m for m in topo_mods if m in l and m not in mod_list ]
  if not extra_mod:                             # Nope?
    return                                      # ... great, move on
  if '_warning_extra_mod' in l:                 # Did we already warn about them?
    extra_mod = [ m for m in extra_mod if m not in l._warning_extra_mod ]
    if not extra_mod:                           # Any attributes not warned about?
      return                                    # ... everything was covered. Cool, move on

  log.warning(                                  # Tell the user this makes little sense
    text=f'Module attribute(s) {",".join(extra_mod)} are used on link {l._linkname} '+ \
          f'but no attached nodes use these module(s)',
    flag='no_nodes',
    module='modules',
    more_hints=['A module attribute on a link makes sense only when an attached node uses that module'],
    doc_url='modules/#modules-specify')

  # ... and remember what warnings we already generated
  data.append_to_list(l,'_warning_extra_mod',extra_mod,flatten=True)

def link_transform(method: str, topology: Box) -> None:
  if log.debug_active('modules'):
    print(f'Processing link_{method} hooks')

  topo_mods = topology.get('module',[])
  for l in topology.get("links",[]):
    iflist = l.get('interfaces',[])               # Carefully get the list of attached interfaces
    if not iflist:                                # Do we have anything attached to this link?
      continue                                    # Nope, move on (hoping it's a LAG link)

    mod_list: typing.Dict = {}                    # Build the list of modules used by attached nodes
    for node_data in iflist:
      mod_list.update({ m: None for m in topology.nodes[node_data.node].get("module",[]) })
    for m in mod_list.keys():                     # And call link hooks only for relevant (node) modules
      call_module_hook(m,method=f"link_{method}",topology=topology,link=l)

    check_extra_modules(l,mod_list,topology,topo_mods)
