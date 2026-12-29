"""
Device utility functions
"""

import typing
from enum import Enum

from box import Box

from .. import data
from ..data import validate
from ..data.types import must_be_provider
from ..utils import log, strings

"""
Get node provider -- return node-specific provider or the default provider
"""
def get_provider(node: Box, defaults: Box) -> str:
  provider = node.get('provider',defaults.provider)
  return provider if isinstance(provider,str) else defaults.provider   # Invalid node providers are reported in select_primary_provider

"""
Get generic device attribute:

* Use node.device to find device used by the current node
* Use defaults.provider (future: node data) to find the provider
* Fetch required data using the following inheritance rules:

  * If the provider data is not a dictionary, return that (no merge)
  * If the provider data is a dictionary, but the device data is not, return provider data (override)
  * Return a merge of both dictionaries
"""
def get_device_attribute(node: Box, attr: str, defaults: Box) -> typing.Optional[typing.Any]:
  devtype  = node.device
  provider = get_provider(node,defaults)

  if not devtype in defaults.devices:    # pragma: no cover
    log.fatal(f'Internal error: call to get_device_attribute with unknown device {devtype}')
    return None

  pvalue = None
  devdata = defaults.devices[devtype]

  if provider in devdata:                # Does this device have attributes for current provider?
    if attr in devdata[provider]:        # Including the attribute we're looking for?
      pvalue = devdata[provider][attr]   # Get the provider value
      if not isinstance(pvalue,dict):    # Provider-specific value is not a dictionary
        return pvalue                    # No chance of merging, return it

  value = devdata.get(attr,None)         # Non-specific device data
  if isinstance(value,Box) and isinstance(pvalue,Box):
    return value+pvalue                  # Return merged dictionaries

  if attr in devdata[provider]:          # Do we have a provider-specific value?
    return pvalue                        # Provider-specific dictionary overriding non-dictionary device value

  return value                           # Return whatever the device value is

"""
Device feature cache: merging device and provider features is expensive and the merged features
are needed many times per node (for example, for every interface), so we cache them.

The cache is active only while the device data cannot change: it is enabled after the device
settings have been processed (augment_device_settings), and disabled and cleared while plugin
hooks run (plugins could modify device features). The cache key includes the defaults Box (kept
in the cache entry, so its id cannot be reused) to cope with multiple topologies in one process.

The cached features are shared between callers. They are stored in a Box that does not add
missing keys when they are read; the callers must not modify them.
"""
_FEATURE_CACHE: dict = {}
_FEATURE_CACHE_ACTIVE: bool = False

def reset_feature_cache(active: bool) -> bool:   # Clear the cache, set its state, return the previous state
  global _FEATURE_CACHE_ACTIVE
  was_active = _FEATURE_CACHE_ACTIVE
  _FEATURE_CACHE.clear()
  _FEATURE_CACHE_ACTIVE = active
  return was_active

def get_merged_device_features(node: Box, defaults: Box) -> typing.Any:
  if not _FEATURE_CACHE_ACTIVE:
    return get_device_attribute(node,'features',defaults)

  key = (id(defaults),node.device,get_provider(node,defaults))
  if key not in _FEATURE_CACHE:
    features = get_device_attribute(node,'features',defaults)
    if isinstance(features,Box):                  # Store a copy of the features that does not add keys on reads
      features = data.get_box(data.box_to_dict(features),create_on_get=False)
    _FEATURE_CACHE[key] = (defaults,features)     # Keep the defaults Box so its id cannot be reused

  return _FEATURE_CACHE[key][1]

"""
Get device feature flags -- uses get_device_attribute but returns a Box to keep mypy happy
"""
def get_device_features(node: Box, defaults: Box) -> Box:
  n_features = node.get('_features',{})
  if not isinstance(n_features,Box):
    n_features = data.get_empty_box()

  features = get_merged_device_features(node,defaults)
  if not features:
    return n_features

  if not isinstance(features,Box):
    log.fatal(f'Device features for device type {node.device} should be a dictionary')
    return data.get_empty_box()

  if _FEATURE_CACHE_ACTIVE and not n_features:    # Return cached (shared) features unless we have to merge them
    return features

  return features + n_features

"""
Get all device data for current provider
"""
def get_provider_data(node: Box, defaults: Box) -> Box:
  devtype  = node.device
  provider = get_provider(node,defaults)

  if not devtype in defaults.devices:
    log.fatal(f'Internal error: call to get_provider_data with unknown device {devtype}')

  return defaults.devices[devtype].get(provider,{})

"""
Get consolidated device data
"""
def get_consolidated_device_data(node: Box, defaults: Box) -> Box:
  devtype  = node.device
  provider = get_provider(node,defaults)

  if not devtype in defaults.devices:
    log.fatal(f'Internal error: call to get_consolidated_device_data with unknown device {devtype}')

  data = defaults.devices[devtype] + defaults.devices[devtype].get(provider,{})
  for p in defaults.providers.keys():
    data.pop(p,None)

  return data

"""
Get group variable from node or device data
"""
def get_node_group_var(node: Box, g_var: str, defaults: Box) -> typing.Any:
  if g_var in node:                               # Is group variable set in node?
    return node.get(g_var)
  else:                                           # Not set, get default device value for the node provider
    dev_data = get_consolidated_device_data(node,defaults)
    return dev_data.get(f'group_vars.{g_var}',None)

"""
Does the node run as a container? Use the 'netlab_container' group variable (set in node data or
in device group variables) instead of checking the node provider
"""
def is_container(node: Box, defaults: Box) -> bool:
  return bool(get_node_group_var(node,'netlab_container',defaults))

"""
Get device loopback name (built-in loopback if ifindex == 0 else an additional loopback)
"""
def get_loopback_name(node: Box, topology: Box, ifindex: int = 0) -> typing.Optional[str]:
  lbname = get_device_attribute(node,'loopback_interface_name',topology.defaults)
  if not lbname:
    return None

  return strings.eval_format(lbname,{ 'ifindex': ifindex })

"""
Check whether the 'data' used in 'node' at 'path' contains valid optional device features

The checking algorithm is specified with the check_mode parameter:

* WHITELIST requires that every element used in 'data' is a feature
* BLACKLIST reports errors for elements in features. The value of those features could
  be 'False' (not supported) or a string (error message)
"""
class FC_MODE(Enum):
  BLACKLIST    = 1
  WHITELIST    = 2
  OK           = 1
  ERR_ATTR     = -2
  ERR_OPTIONAL = -1

def optional_features_error(
      node: Box,
      attribute: str,
      path: str,
      module: str,
      category: typing.Optional[typing.Union[typing.Type[Warning],typing.Type[Exception]]] = None,
      doc_url: typing.Optional[str] = None) -> None:

  log.error(
    f'Device {node.device} does not support {attribute} used in {path}',
    category=log.IncorrectAttr if category is None else category,
    module=module,
    doc_url=doc_url)

def check_optional_features(
        data: Box,                  # The lab topology data to check
        path: str,                  # Path used in error messages
        node: Box,                  # Parent node data
        topology: Box,              # Topology data (needed to fetch device features)
        attribute: str,             # Path to the feature to check
        check_mode: FC_MODE = FC_MODE.WHITELIST,
        category: typing.Optional[typing.Union[typing.Type[Warning],typing.Type[Exception]]] = None,
        features: typing.Optional[Box] = None,
        doc_url: typing.Optional[str] = None) -> FC_MODE:   # Platform support documentation (used in error messages)

  module = attribute.split('.')[0]
  if features is None:              # Fetch the initial device features (we'll set the value in recursive calls)
    d_features = get_device_features(node,topology.defaults)
    features = d_features.get(attribute,False)

  if features is True:              # We got to a TRUE value, this stuff is supported
    return FC_MODE.OK

  if features is False:             # The device has no idea about the required feature, get out of here
    optional_features_error(node,attribute,path,module,category,doc_url)
    return FC_MODE.ERR_OPTIONAL if category is Warning else FC_MODE.ERR_ATTR

  if isinstance(features,str):      # Custom error message
    log.error(
      features,
      category=Warning if category is None else category,
      more_data=f'Used in {path}',
      module=module,
      doc_url=doc_url)
    return FC_MODE.ERR_OPTIONAL if category is None or category is Warning else FC_MODE.ERR_ATTR

  if isinstance(data,Box) and isinstance(features,Box):
    OK = FC_MODE.OK
    for kw in data.keys():          # Check all subfeatures
      if kw in features:            # Subfeature is mentioned, do a recursive check
        stat = check_optional_features(
                  data[kw],f'{path}.{kw}',node,topology,
                  f'{attribute}.{kw}',check_mode,category,features[kw],doc_url)
        if stat.value < OK.value:
          OK = stat
        continue                    # ... and move to the next feature
      if check_mode == FC_MODE.BLACKLIST:
        continue                    # Subfeature is not mentioned, we're in blacklist mode == > OK
      optional_features_error(node,f'{attribute}.{kw}',f'{path}.{kw}',module,category,doc_url)
      OK = FC_MODE.ERR_ATTR         # In whitelisting mode a missing subfeature is an error

    return OK                       # Return the final result
  else:                             # Assume the feature is supported
    return FC_MODE.OK

"""
process_device_inheritance: for devices with 'parent' attribute merge parent settings with the
device settings.

The main work is done in the process_child_device function that is called recursively to process
multi-level inheritance. Please note that the circular references are broken at a random place
in the ring because the 'parent' attribute is removed before the recursive call
"""
def process_child_device(dname: str, devices: Box) -> None:
  if not 'parent' in devices[dname]:                        # This device is not a child device, nothing to do
    return
  
  p_device = devices[dname].parent                          # Remember the parent device
  devices[dname].pop('parent',None)                         # ... and remove it to break potential circular references

  process_child_device(p_device,devices)                    # Process inheritance in parent device
  p_data = data.copy_box(devices[p_device])                 # Build a copy of parent device data

  # Remove fields that should not be inherited
  #
  for kw in ("template","_meta_device","docname","docparent"):
    p_data.pop(kw,None)
  devices[dname] = p_data + devices[dname]                  # ... and merge parent settings with the child device
  data.append_to_list(devices[dname],'_parents',p_device)

  data.remove_null_values(devices[dname])                   # Finally, remove null values from the resulting dictionary

def process_device_inheritance(topology: Box) -> None:
  devices = topology.defaults.devices
  for dname in list(devices.keys()):
    process_child_device(dname,devices)

"""
process_provider_inheritance: for providers with 'parent' attribute merge the device settings for
the parent provider with the device settings for the child provider.

The child provider thus uses the device settings of the parent provider (for example, container
images or interface names) unless the device overrides them with settings for the child provider.
The provider inheritance is processed after the device inheritance, so the device settings for
the parent provider already include the settings inherited from the parent device.

The main work is done in the process_child_provider function that is called recursively to process
multi-level inheritance. Circular references are broken at a random place in the ring because the
provider is marked as processed before the recursive call
"""
def process_child_provider(pname: str, topology: Box, processed: list) -> None:
  if pname in processed:                                    # Provider already processed, nothing to do
    return
  processed.append(pname)

  providers = topology.defaults.providers
  if not isinstance(providers[pname],Box):                  # The provider settings have not been validated yet
    log.error(
      f'Settings of provider {pname} (defaults.providers.{pname}) must be a dictionary',
      category=log.IncorrectType,
      module='providers')
    return

  if 'parent' not in providers[pname]:                      # This provider is not a child provider
    return

  p_parent = must_be_provider(providers[pname],'parent',f'defaults.providers.{pname}',module='providers')
  if not p_parent:                                          # Invalid parent provider, already reported
    return

  process_child_provider(p_parent,topology,processed)       # Process inheritance in parent provider
  for dname,ddata in topology.defaults.devices.items():
    if p_parent not in ddata:                               # No parent provider settings for this device
      continue
    if not isinstance(ddata[p_parent],Box):                 # The device settings have not been validated yet
      log.error(
        f'Settings of device {dname} for provider {p_parent} (defaults.devices.{dname}.{p_parent}) must be a dictionary',
        category=log.IncorrectType,
        module='providers',
        doc_url='dev/devices/#dev-devices-provider-inheritance')
      continue
    try:
      ddata[pname] = data.copy_box(ddata[p_parent]) + ddata.get(pname,{})
      data.remove_null_values(ddata[pname])                 # Remove the settings the child provider set to null
    except Exception as ex:
      log.error(
        f'Cannot merge settings of device {dname} for provider {pname} with provider {p_parent}',
        more_data=str(ex),
        category=log.IncorrectValue,
        module='providers',
        doc_url='dev/devices/#dev-devices-provider-inheritance')

def process_provider_inheritance(topology: Box) -> None:
  validate.list_of_providers = list(topology.defaults.providers.keys())   # Needed by must_be_provider
  processed: list = []
  for pname in list(topology.defaults.providers.keys()):
    process_child_provider(pname,topology,processed)

  log.exit_on_error()                                       # Don't use device settings that could not be inherited

"""
Add device features (optionally provider-limited) to module support list
"""
def add_device_module_support(
      topology: Box,
      features: Box,
      dname: str,
      provider: typing.Optional[str] = None) -> None:
  sets = topology.defaults
  for m in list(features.keys()):                   # Iterate over device features
    f_value = features[m]
    if f_value is None or f_value is True:          # Normalize features to dicts
      features[m] = {}

    if not m in sets:
      continue                                      # Weird feature name, skip it

    mdata = sets[m]                                 # Get module data
    if not isinstance(mdata,Box):                   # Hope it's a box or something is badly messed up
      log.fatal(f'Internal error: definition of module {mdata} is not a dictionary')

    if not 'attributes' in mdata:                   # Is this a valid module?
      continue                                      # ... not without attributes

    if f_value is False:                            # Device definitely DOES NOT support the feature
      features.pop(m)                               # Remove the feature so it won't crash the transformation
      if provider and dname in mdata.supported_on:  # Does the device support the module with other providers?
        if mdata.supported_on[dname] is True:       # Replace device-wide support with per-provider support
          mdata.supported_on[dname] = data.get_box({ p: True for p in sets.providers.keys() })
        mdata.supported_on[dname][provider] = False # ... and remove support for this provider
      continue                                      # ... and skip it

    if provider:                                    # Append device to module support list if needed
      if mdata.supported_on.get(dname,None) is not True:
        mdata.supported_on[dname][provider] = True  # ... unless the device supports the module with all providers
    elif not dname in mdata.supported_on:
      mdata.supported_on[dname] = True

    if provider:
      features[m]._provider = provider              # Remember we're dealing with provider-specific features

"""
Build module supported_on lists based on device features settings
"""
def build_module_support_lists(topology: Box) -> None:
  sets = topology.defaults
  devs = sets.devices

  for dname in sorted(list(devs.keys())):                   # Iterate over all known devices
    ddata = devs[dname]
    if not 'features' in ddata:                             # Skip devices without features
      continue

    add_device_module_support(topology,ddata.features,dname,None)

    for p_name in sets.providers.keys():                    # Finally, iterate over providers
      if p_name in ddata and 'features' in ddata[p_name]:   # Do we have provider-specific features?
        add_device_module_support(topology,ddata[p_name].features,dname,p_name)

"""
Merge daemons definitions into device definitions
"""
def merge_daemons(topology: Box) -> None:
  if not 'daemons' in topology.defaults:
    return

  daemons = topology.defaults.daemons
  devices = topology.defaults.devices

  for dname in daemons.keys():                              # To be on the safe side...
    if not isinstance(daemons[dname],Box):                  # ... validate daemon definition data type
      log.fatal(f'Internal error: definition of daemon {dname} is not a dictionary')
    if dname in devices:                                    # ... and check for duplicate names
      log.fatal(f'Internal error: duplicate name {dname} for a device and a daemon')

  for dname in list(daemons):
    devices[dname] = daemons[dname]
    devices[dname].daemon = True                            # Mark the device as a daemon
    if 'netlab_device_type' not in devices[dname].group_vars:
      devices[dname].group_vars.netlab_device_type = dname  # Remember the device type (needed for config templates)
    if not 'parent' in devices[dname]:
      devices[dname].parent = 'linux'                       # Most daemons run on Linux

    devices[dname].daemon_parent = devices[dname].parent    # Save the parent for future use (it is removed when merging parent device data)

"""
Add device-specific attributes
"""
def add_device_attributes(topology: Box) -> None:
  for dev_def in topology.defaults.devices.values():        # Iterate over all devices
    if 'attributes' in dev_def:                             # ... and add device specific attributes to the data model
      topology.defaults.attributes = topology.defaults.attributes + dev_def.attributes

"""
Get the list of devices used in the lab topology before the topology transformation starts:

* Devices specified in nodes, include requests, components, and component nodes
* Devices specified in groups and default groups
* Default device (when at least one node does not have a device attribute)

The nodes (including component nodes) have already been transformed into dictionaries,
but the group data (including the default groups) has not been copied into the nodes yet.

The function might return devices that are not used in the lab topology (for example,
devices specified in unused components or default groups). Loading an extra plugin in
those rare cases is better than replicating the group and component logic.

The list of devices determines the order of device plugins, and thus the order in which
the plugin hooks are executed. We cannot use a set to remove the duplicates: the order of
set elements depends on string hashes that are randomized in every Python process, which
would result in nondeterministic transformation results.
"""
def used_devices(topology: Box) -> list:
  n_list = list(topology.nodes.values())                    # Topology nodes
  c_list = list(topology.get('components',{}).values())
  for c_data in c_list:                                     # ... and nodes in topology components
    n_list += list(c_data.get('nodes',{}).values())
  g_list = list(topology.get('groups',{}).values())         # Groups and default groups
  g_list += list(topology.get('defaults.groups',{}).values())

  d_default = topology.defaults.get('device',None)
  d_list = [ n_data.get('device',None) or                   # Node devices, include request devices,
              (None if 'include' in n_data else d_default)  # ... or the default device for regular nodes
                for n_data in n_list ]
  d_list += [ x_data.get('device',None)                     # Component and group devices
                for x_data in c_list + g_list if isinstance(x_data,dict) ]

  return list(dict.fromkeys(                                # Remove duplicates, preserve order (see above)
           d_name for d_name in d_list if isinstance(d_name,str)))
"""
Get the device plugins. Device plugins could be inherited from the parent device, and
the daemons use 'linux' as the parent device unless specified otherwise.
"""
def get_device_plugins(d_name: typing.Optional[str], defaults: Box) -> typing.Any:
  visited: list = []
  while d_name and d_name not in visited:                   # Walk up the parent chain, avoid loops
    visited.append(d_name)
    dm_data = defaults.get(f'daemons.{d_name}',None)        # Daemons are not merged into devices yet
    d_data = defaults.devices.get(d_name,None) or dm_data   # ... so we have to check both dictionaries
    if not isinstance(d_data,Box):                          # Unknown device or invalid device data
      return None                                           # ... errors are reported later
    if 'plugin' in d_data:                                  # Device plugins found, no need to check the parents
      return d_data.plugin
    d_name = d_data.get('parent','linux' if dm_data else None)

  return None

"""
Add plugins specified in the 'plugin' attribute of used devices to the list of topology plugins

This function is called before the plugins are loaded and before the device settings
inheritance is processed. It ignores invalid data; the errors are reported later.
"""
def add_device_plugins(topology: Box) -> None:
  try:
    for d_name in used_devices(topology):
      p_list = get_device_plugins(d_name,topology.defaults)
      if p_list:
        data.append_to_list(topology,'plugin',p_list,flatten=True)
  except Exception:                                         # Invalid data structures are reported later
    pass

"""
Initial device setting augmentation:

* Inherit device data from parent devices and parent providers
* Build supported_on module lists
"""
def augment_device_settings(topology: Box) -> None:
  devices = topology.defaults.devices

  if not isinstance(devices,Box):
    log.fatal('Internal error: defaults.devices must be a dictionary')

  for dname in devices.keys():                    # To be on the safe side...
    if not isinstance(devices[dname],Box):        # ... validate device definition data type
      log.fatal(f'Internal error: definition of device {dname} is not a dictionary')

  reset_feature_cache(active=False)               # Device data is changing, don't cache device features
  merge_daemons(topology)
  add_device_attributes(topology)
  process_device_inheritance(topology)
  process_provider_inheritance(topology)
  build_module_support_lists(topology)

  for dname in list(devices.keys()):              # After completing device transformation, do a few sanity checks
    if 'template' in devices[dname]:              # Remove template devices
      data.append_to_list(topology.defaults.const,'template_devices',dname)
      devices.pop(dname,None)
      continue

    for kw in ['interface_name','description']:   # List of mandatory attributes
      if not kw in devices[dname]:
        log.error(
          f'Device {dname} defined in defaults.devices.{dname} does not have {kw} attribute',
          log.IncorrectValue,
          'devices',
          doc_url='dev/devices/#dev-device-parameters')

  log.exit_on_error()
  reset_feature_cache(active=True)                # Device data is complete, start caching device features
