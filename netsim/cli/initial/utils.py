"""
Common functions for the "netlab initial" actions
"""

import argparse
import os
import typing

from box import Box

from ...augment import devices as a_devices
from ...augment import groups
from ...data import global_vars
from ...utils import files as _files
from ...utils import log, strings
from .. import _nodeset, common_parse_args, parser_lab_location


#
# CLI parser for 'netlab initial' command
#
def initial_config_parse(args: typing.List[str]) -> typing.Tuple[argparse.Namespace, typing.List[str]]:
  parser = argparse.ArgumentParser(
    parents=[ common_parse_args() ],
    prog="netlab initial",
    description='Initial device configurations',
    epilog='All other arguments are passed directly to ansible-playbook')

  parser.add_argument(
    '-i','--initial',
    dest='initial', action='store_true',
    help='Deploy just the initial configuration')
  parser.add_argument(
    '-n','--normalize',
    dest='normalize', action='store_true',
    help='Deploy just the normalize configuration')
  parser.add_argument(
    '-m','--module',
    dest='module', action='store',nargs='?',const='*',
    help='Deploy module-specific configuration (optionally including a list of modules separated by commas)')
  parser.add_argument(
    '-l','--limit',
    dest='limit', action='store',
    help='Limit the operation to a subset of nodes')
  parser.add_argument(
    '-c','--custom',
    dest='custom', action='store_true',
    help='Deploy custom configuration templates (specified in "config" group or node attribute)')
  parser.add_argument(
    '--ready',
    dest='ready', action='store_true',
    help='Wait for devices to become ready')
  parser.add_argument(
    '--fast',
    dest='fast', action='store_true',
    help='Use "free" strategy in Ansible playbook for faster configuration deployment')
  parser.add_argument(
    '-o','--output',
    dest='output', action='store',nargs='?',const='config',
    help='Create a directory with initial configurations instead of deploying them (default output directory: config)')
  parser.add_argument(
    '--clean',
    dest='clean', action='store_true',
    help='Clean up the output directory before creating the initial configuration')
  parser.add_argument(
    '--dry-run',
    dest='dry_run', action='store_true',
    help='Print actions that would be executed without executing them')
  parser.add_argument(
    '--no-message',
    dest='no_message', action='store_true',
    help=argparse.SUPPRESS)
  parser.add_argument(
    '--deploy',
    dest='deploy', action='store_true',
    help=argparse.SUPPRESS)
  parser.add_argument(
    '--skip-ready',
    dest='skip_ready', action='store_true',
    help=argparse.SUPPRESS)
  parser.add_argument(
    '--generate',
    dest='generate', action='store',choices=['ansible','internal','compare'],
    help=argparse.SUPPRESS)
  parser.add_argument(
    '--debug', dest='debug', action='store',nargs='*',
    choices=sorted(['template','paths','defaults','ssh','netmiko','ready']),
    help=argparse.SUPPRESS)
  parser_lab_location(parser,instance=True,i_used=True,action='configure')

  return parser.parse_known_args(args)

def common_ansible_args(quiet_callback: str = "selective") -> list:
  rest = []
  if log.VERBOSE:
    rest += ['-' + 'v' * log.VERBOSE]

  if log.QUIET:
    os.environ["ANSIBLE_STDOUT_CALLBACK"] = quiet_callback

  return rest

"""
Build Ansible arguments based on 'netlab initial' parameters
"""
def min_ansible_args(args: argparse.Namespace,quiet_callback: str = "selective") -> list:
  rest = common_ansible_args(quiet_callback)
  if args.limit:
    rest = ['--limit',args.limit] + rest
  if args.fast or os.environ.get('NETLAB_FAST_CONFIG',None):
    rest = ['-e','netlab_strategy=free'] + rest

  return rest

def ansible_args(args: argparse.Namespace) -> list:
  rest = min_ansible_args(args)

  if args.initial:
    rest = ['-t','initial'] + rest

  if args.module:
    if args.module != "*":
      rest = ['-e','modlist='+args.module] + rest
    rest = ['-t','module'] + rest

  if args.generate == 'ansible':
    rest += ['-e','netlab_ansible_skip_module=[]']

  if args.custom:
    rest = ['-t','custom'] + rest

  return rest

"""
Get the list of modules deployed
"""
def get_deploy_parts(args: argparse.Namespace) -> list:
  deploy_parts = []
  if args.initial:
    deploy_parts.append("initial configuration")

  if args.module:
    if args.module != "*":
      deploy_parts.append("module(s): " + args.module)
    else:
      deploy_parts.append("modules")

  if args.custom:
    deploy_parts.append("custom")

  return deploy_parts

"""
Do we need to deploy/create all node configuration snippets?
"""
def deploy_all_configs(args: argparse.Namespace) -> bool:
  return not args.module and not args.initial and not args.custom

"""
node_deploy_list -- Figure out what needs to be deployed on the node
based on CLI arguments
"""
def node_deploy_list(node: Box, args: argparse.Namespace) -> list:
  all_config = deploy_all_configs(args)

  node_configs = []
  skip_config = node.get('skip_config',[])
  if args.normalize:                              # Normalize is an independent step and cannot be combined with other configs
    topology = global_vars.get_topology()
    if topology:
      features = a_devices.get_device_features(node,topology.defaults)
      return ['normalize'] if features.get('initial.normalize',False) else []
    else:
      return []

  if args.module or all_config:
    node_modules = node.get('module',[])
    if args.module == '*' or all_config:
      node_configs = [ m for m in node_modules if m not in skip_config ]
    else:
      node_configs = [ m for m in args.module.split(',') if m in node_modules ]
  if args.initial or all_config:
    node_configs = ['initial'] + node_configs
  if args.custom or all_config:
    node_configs += [ cfg for cfg in node.get('config',[]) if cfg not in skip_config ]

  return node_configs

"""
node_requires_ansible: Figure out whether the node needs deployment through
an Ansible playbook based on what the user wants configured
"""
def node_requires_ansible(node: Box, args: argparse.Namespace) -> bool:
  if args.generate in ['compare','internal']:
    return False

  n_deploy = node_deploy_list(node,args)
  n_skip   = node.get('netlab_ansible_skip_module',[])
  return bool(set(n_deploy) - set(n_skip))

"""
nodeset_ansible_skip: return the list of nodes in the nodeset that do not
need Ansible deployment
"""
def nodeset_ansible_skip(nodeset: list, topology: Box, args: argparse.Namespace) -> list:
  skip_list = []
  for n_name in nodeset:
    n_data = topology.nodes.get(n_name,{})
    if not node_requires_ansible(n_data,args):
      skip_list.append(n_name)

  return skip_list

"""
Filter unmanaged nodes and nodes in the unprovisioned group from the nodeset
"""
def filter_unprovisioned(nodeset: typing.List[str], topology: Box) -> typing.List[str]:
  nodeset = [node for node in nodeset
                    if not topology.nodes[node].get('unmanaged',False)]
  if 'unprovisioned' not in topology.groups:
    return nodeset
  
  unprovisioned_members = groups.group_members(topology, 'unprovisioned')
  return [node for node in nodeset if node not in unprovisioned_members]

"""
Get deployment nodeset from args.limit
"""
def get_deploy_nodeset(args: argparse.Namespace, topology: Box) -> list:
  nodeset = _nodeset.parse_nodeset(args.limit, topology) if args.limit else list(topology.nodes.keys())
  return filter_unprovisioned(nodeset, topology)

"""
ansible_skip_group: Modify Ansible inventory to include _grp_config_skip listing all the
hosts that do not need Ansible deployment
"""
def ansible_skip_group(skip_list: list) -> None:
  if log.VERBOSE and skip_list:
    log.info('Adjusting unprovisioned group in Ansible inventory')
  try:
    hosts = Box().from_yaml(filename='hosts.yml',default_box=True,default_box_create_on_get=True,box_dots=True)
  except Exception:
    log.info("Cannot read Ansible inventory file, skipping the unprovisioned group adjustments")
    return

  hosts.unprovisioned.children.pop('_grp_config_skip',None)
  for node in skip_list:
    hosts.unprovisioned.children._grp_config_skip.hosts[node] = {}

  _files.create_file_from_text('hosts.yml',strings.get_yaml_string(hosts))
