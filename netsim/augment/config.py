#
# Utility routines to augment configuration files
#

import textwrap
import typing

from box import Box, BoxList

from .. import data
from ..utils import files as _files
from ..utils import log

'''
copy_merge_attributes: Copy or merge attribute definitions between various attribute namespaces

An attribute definition is copied/merged if:

* The attribute contains 'copy' keyword
* The attribute exists in the target namespace
'''
def copy_merge_attributes(attr: Box) -> None:
  for ns in attr.keys():                                              # Iterate over attribute namespaces
    if not isinstance(attr[ns],Box):                                  # This is clearly not an attribute namespace
      continue
    for attr_name in attr[ns].keys():                                 # Now iterate over attribute names
      if not isinstance(attr[ns][attr_name],Box):                     # Clearly not something that could request a copy
        continue
      source_ns = attr[ns][attr_name].get('copy',None) or attr[ns][attr_name].get('merge',None)
      if not source_ns:                                               # Do we have a copy/merge request?
        continue
      if not source_ns in attr:                                       # Unknown source namespace? Ignore the request
        log.error(
          f'Incorrect source attribute namespace {source_ns} specified for {ns} attribute {attr_name}',
          log.IncorrectValue,'attributes')
        continue
      if not isinstance(attr[source_ns],Box):                         # Source NS not a box. Weird, skip it
        log.error(
          f'Source attribute namespace {source_ns} specified for {ns} attribute {attr_name} is not a dictionary',
          log.IncorrectValue,'attributes')
        continue
      src_def = data.copy_box(attr[source_ns][attr_name])             # Copy the source definition (don't share it)
      if 'copy' in attr[ns][attr_name]:                               # Request seems legit, now either...
        if len(attr[ns][attr_name]) > 1:                              # Copy would lose the other keys, report an error
          extra = ", ".join(k for k in attr[ns][attr_name] if k != 'copy')
          log.error(
            f'The definition of {ns} attribute {attr_name} contains a copy request and other keys ({extra})',
            more_hints=[ 'Use a merge request to add parameters to the copied attribute definition' ],
            category=log.IncorrectValue,
            module='attributes',
            doc_url='dev/validation/#dev-valid-copy')
          continue
        attr[ns][attr_name] = src_def                                 # ... copy the attribute
      elif 'merge' in attr[ns][attr_name]:                            # ... or merge the values
        if not isinstance(src_def,Box):                               # Can merge only dictionaries
          log.error(
            f'Cannot merge {source_ns} attribute {attr_name} into {ns} attribute {attr_name}:'+\
            f' the source definition is a {type(src_def).__name__}, not a dictionary',
            more_hints=[ 'Use a dictionary (for example, { type: str }) to define the source attribute' ],
            category=log.IncorrectValue,
            module='attributes',
            doc_url='dev/validation/#dev-valid-copy')
          continue
        attr[ns][attr_name] = src_def + attr[ns][attr_name]
        attr[ns][attr_name].pop('merge',None)                         # ... and remove the merge request

"""
copy_merge_device_features -- merge features across similar devices

The processing of merge requests is a bit awkward. For example, 'merge: ios' within csr.features.bgp means
'merge from ios.features.bgp'
"""
def copy_merge_device_features(
      data: Box,
      devices: typing.Optional[Box] = None,
      path: str = "") -> None:
  for kw in data.keys():
    if not isinstance(data[kw],Box):
      continue
    if 'merge' not in data[kw] and 'copy' not in data[kw]:
      copy_merge_device_features(data[kw],devices or data,f'{path}.{kw}' if path else kw)
    else:
      src_path = data[kw].get('merge',None) or data[kw].get('copy',None)
      if devices and path:
        if '.' in path:
          src_path += '.' + path.split('.',1)[1]
        src_path += '.' + kw
      else:
        devices = data

      if not src_path in devices:
        log.fatal(f'Cannot process copy/merge request in {path}.{kw}: {src_path} does not exist')

      data[kw] = (devices[src_path] + data[kw]) if 'merge' in data[kw] else devices[src_path]

'''
process_copy_requests: process 'copy attribute' requests from a late defaults data structure
'''
def process_copy_requests(defaults: Box) -> None:
  if 'attributes' in defaults:                                        # Process copy/merge requests in core attributes
    copy_merge_attributes(defaults.attributes)

  for def_name,def_data in defaults.items():                          # Iterate over default values
    if not isinstance(def_data,Box):                                  # Value not a dictionary => nothing to do
      continue
    if 'attributes' in def_data:
      copy_merge_attributes(def_data.attributes)                      # Process copy/merge attribute requests

  if 'devices' in defaults:
    copy_merge_device_features(defaults.devices)                      # Merge features across similar devices

def attributes(topology: Box) -> None:
  defaults=topology.defaults
  copy_merge_attributes(defaults.attributes)
  for modname,moddata in defaults.items():                            # Iterate over top-level defaults
    if not isinstance(moddata,Box) or not 'attributes' in moddata:    # Skip everything that does not have attributes
      continue
    copy_merge_attributes(moddata.attributes)

'''
paths: adjust system paths, replacing package: and topology: prefixes
'''
def paths(topology: Box) -> None:
  adjust_paths(topology.defaults.paths)
  make_paths_absolute(topology.defaults.paths,limit=['plugin'])

'''
adjust_paths: prepend or append path elements to default paths
'''
def adjust_paths(paths: Box) -> None:
  if 'prepend' in paths and isinstance(paths.prepend,Box):
    adjust_path_list(paths.prepend,paths,False)
    paths.pop('prepend',None)

  if 'append' in paths and isinstance(paths.append,Box):
    adjust_path_list(paths.append,paths,True)
    paths.pop('append',None)

def adjust_path_list(adjust: Box, paths: Box, append: bool) -> None:
  for k,v in adjust.items():                                          # Iterate over prepend/append elements
    if isinstance(v,BoxList):                                         # ... act only on lists
      if k not in paths:                                              # Unknown path specification?
        paths[k] = v                                                  # ... just use it, maybe it's not a typo
      else:
        if isinstance(paths[k],BoxList):                              # Otherwise modify only if the target is a list
          paths[k] = paths[k] + v if append else v + paths[k]         # ... prepend or append the adjustment
    elif isinstance(v,Box) and isinstance(paths[k],Box):              # If both trees have further branches recurse
      adjust_path_list(adjust[k],paths[k],append)

'''
Recursive function that traverses the 'paths' tree and converts every list into
a list of absolute paths... unless the key starts with 'files' or 'tasks' in
which case the list is a list of potential file names and should not be changed.
'''
def make_paths_absolute(p_top: Box, parents: str = 'defaults.paths', limit: list = []) -> None:
  for k in list(p_top.keys()):
    if limit and k not in limit:
      continue
    if k.startswith('files') or k.startswith('tasks'):
      p_top[k] = [ fn.replace('\n','') for fn in p_top[k] ]
      p_top[f'f_{k}'] = [ fn.replace('{{','{').replace('}}','}') for fn in p_top[k] ]
      continue
    v = p_top[k]
    if isinstance(v,str):
      v = [ v ]
    if isinstance(v,BoxList):
      if log.debug_active('paths'):
        log.info(f'Paths: transforming/pruning {parents}.{k}',more_data=textwrap.indent(v.to_yaml(),'  '))
      p_top[k] = _files.absolute_search_path(v,skip_missing=True)
      if log.debug_active('paths'):
        log.info(f'Active path for {parents}.{k}',more_data=textwrap.indent(p_top[k].to_yaml(),'  '))
    elif isinstance(v,Box):
      make_paths_absolute(v,f'{parents}.{k}')
