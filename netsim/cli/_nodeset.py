'''
This module implements nodesets -- a subnet of nodes specified in the
'--node' parameter of some netlab commands.

The nodeset string specification could contain a single element or
multiple elements separated by commas. Each element could be a 
node name or a glob.
'''

import argparse
import fnmatch
import sys

from box import Box

from .. import data
from ..augment import groups
from ..utils import log
from . import error_and_exit
from .initial import utils as i_utils


# Is a string a glob expression?
#
def is_glob(pattern: str) -> bool:
  return any([c in pattern for c in ['*','?','[']])

# Find all names matching a glob expression and append them to the node name list
#
def add_glob(glob: str, names: list, results: list) -> int:
  g_count = 0
  for name in names:
    if fnmatch.fnmatch(name,glob):
      g_count += 1
      if name not in results:
        results.append(name)

  return g_count

"""
Given a nodeset (as a string) and the lab topology, return the list
of nodes matching the nodeset. Generate errors as appropriate and
abort if needed.

Nodeset is a comma-separate list of:

* Node names
* Group names
* Glob expressions matching node names

The function does its best to maintain the order in which the nodes
were specified.
"""
def parse_nodeset(ns: str, topology: Box) -> list:
  n_names = list(topology.nodes.keys())
  d_names = list(topology.defaults.devices.keys())
  n_list: list = []
  for n_element in ns.split(','):
    if n_element in n_list:
      continue

    if is_glob(n_element):
      if not add_glob(n_element,n_names,n_list):
        log.error(
          f'Wildcard node specification {n_element} does not match any nodes',
          module='-',
          skip_header=True,
          doc_url='netlab/inspect/#netlab-inspect-node')
    elif n_element in topology.groups:
      node_list = groups.group_members(topology,n_element)
      n_list = n_list + [ n for n in node_list if n not in n_list ]
    elif n_element in n_names:
      n_list.append(n_element)
    elif n_element.lower() == 'all':
      add_glob('*',n_names,n_list)
    elif n_element in d_names:
      d_list = [ n_name for n_name,n_data in topology.nodes.items() if n_data.device == n_element ]
      if d_list:
        n_list = n_list + [ n_name for n_name in d_list if n_name not in n_list ]
      else:
        log.error(
          f'The current lab topology has no {n_element} devices',
          module='-',
          skip_header=True,
          doc_url='netlab/inspect/#netlab-inspect-node')
    else:
      log.error(
        f'{n_element} is not a glob or a valid node, group, or device name',
        module='-',
        skip_header=True,
        doc_url='netlab/inspect/#netlab-inspect-node')

  if log.get_error_count():
    sys.exit(2)
  return n_list

"""
Given a lab topology and a list of nodes, create a subset of the topology (to make our life easier)
"""
def get_nodeset(topology: Box, node_list: list) -> Box:
  pruned_box = data.get_box(topology)
  for node in list(pruned_box.nodes.keys()):
    if node not in node_list:
      pruned_box.nodes.pop(node,None)

  return pruned_box

def from_args(args: argparse.Namespace, topology : Box, skip_unprovisioned: bool = False) -> list:
  """
  Create a nodeset from '--limit' argument or '--node, optionally excluding unprovisioned nodes
  """
  if hasattr(args,'node'):
    pattern = ','.join(args.node) if isinstance(args.node,list) else args.node
  elif hasattr(args,'limit'):
    pattern = args.limit
  else:
    error_and_exit('Internal error: the command does not have --limit or --node argument')

  cli_nodeset = parse_nodeset(pattern,topology) if pattern is not None else list(topology.nodes.keys())

  if skip_unprovisioned:
    nodeset = i_utils.filter_unprovisioned(cli_nodeset,topology)
  else:
    nodeset = cli_nodeset
  if not nodeset:
    if not cli_nodeset:
      error_and_exit(
        'The specified nodeset is empty, there are no nodes to configure',
        doc_url='netlab/inspect/#netlab-inspect-node')
    else:
      error_and_exit(
        'The specified nodeset contains only unprovisioned nodes',
        doc_url='netlab/inspect/#netlab-inspect-node')

  return nodeset
