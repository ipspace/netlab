#
# clabernetes provider module: deploys the containerlab topology into a Kubernetes
# cluster with the containerlab c9s runtime
#
import argparse
import json
import os
import re
import typing

from box import Box

from ..augment import devices, links
from ..cli import external_commands
from ..data import append_to_list, get_box, get_empty_box
from ..utils import log
from . import PRINT_LOCK, _Provider
from .clab import Containerlab, binds, configs

RUNTIME_FILES: typing.Final[typing.List[str]] = [ '/etc/hosts', '/etc/hostname', '/etc/resolv.conf' ]
SUPPORTED_HINT: typing.Final[str] = \
  'The c9s provider supports netlab create, netlab up --no-config, netlab down, and netlab status'

"""
Change a lab or node name into the Kubernetes name the containerlab c9s runtime uses: lowercase,
a dash instead of every run of other characters, no leading or trailing dashes, and starting with
a letter
"""
def kubernetes_name(name: str) -> str:
  k_name = re.sub('[^a-z0-9-]+','-',name.lower()).strip('-')
  return 'clab-' + k_name if k_name[:1].isdigit() else k_name

def not_supported(action: str) -> typing.NoReturn:
  log.fatal(
    f'The c9s provider cannot {action} yet',
    module='c9s',
    more_hints=[ SUPPORTED_HINT ],
    doc_url='labs/c9s/#c9s-limitations')

class Clabernetes(Containerlab):

  """
  containerlab implements stub links with dummy interfaces and links with more than two nodes
  with bridges. clabernetes supports neither, so we can use only the point-to-point links between
  managed nodes (a link to an unmanaged node becomes a stub link) and the stub links turned into
  loopbacks. The containerlab c9s runtime also changes the node names into Kubernetes names, which
  must be unique
  """
  def post_transform(self, topology: Box) -> None:
    for link in topology.get('links',[]):
      m_count = len([ intf for intf in link.interfaces if not topology.nodes[intf.node].get('unmanaged',False) ])
      if link.type in links.VIRTUAL_INTERFACE_TYPES or not m_count or (link.node_count == 2 and m_count == 2):
        continue
      if link.node_count > 2:
        l_name = f'Multi-access link {link._linkname}'
      elif link.node_count == 1:
        l_name = f'Stub link {link._linkname}'
      else:
        l_name = f'Link {link._linkname} with an unmanaged node'
      log.error(
        f'{l_name} cannot be used with the c9s provider',
        category=log.IncorrectValue,
        module='c9s',
        doc_url='labs/c9s/#c9s-limitations')

    k_names: typing.Dict[str,str] = {}
    for n_name,n_data in topology.nodes.items():
      if n_data.get('unmanaged',False):
        continue
      k_name = self.get_node_name(n_name,topology)
      if k_name in k_names:
        log.error(
          f'Nodes {k_names[k_name]} and {n_name} would get the same Kubernetes name {k_name}',
          more_hints=[ 'The containerlab c9s runtime changes the node names into Kubernetes names' ],
          category=log.IncorrectValue,
          module='c9s',
          doc_url='labs/c9s/#c9s-limitations')
      k_names[k_name] = n_name

  def node_post_transform(self, node: Box, topology: Box) -> None:
    super().node_post_transform(node,topology)
    c_targets = [ item.target for item in node.get(f'{self.provider}.config_templates',[]) ]
    for item in node.get(f'{self.provider}.binds',[]):
      if item.get('target') not in RUNTIME_FILES or item.target in c_targets:
        continue                                          # The clab code reports binds colliding with templates
      log.error(
        f'Node {node.name} cannot map {item.source} into {item.target}',
        more_hints=[ f'clabernetes manages {", ".join(RUNTIME_FILES)} in the containers' ],
        category=log.IncorrectValue,
        module='c9s',
        doc_url='labs/c9s/#c9s-limitations')

    for kw in ('config_templates','binds'):               # clabernetes rejects binds onto the runtime files
      if f'{self.provider}.{kw}' in node:
        n_list = node[self.provider][kw]
        node[self.provider][kw] = [ item for item in n_list if item.get('target') not in RUNTIME_FILES ]

    c9s_kind = node.get(f'{self.provider}.kind',node.device)
    if c9s_kind == 'linux' and f'{self.provider}.restart-policy' not in node:
      node[self.provider]['restart-policy'] = 'always'    # clab.j2 would set it to 'no', which clabernetes rejects

    ns_list = [ item.source for item in configs.get_templates_with_mode(node,self.provider,'ns') ]
    if ns_list:
      log.error(
        f'Node {node.name} uses configuration scripts executed in the container network namespace' +
        f' ({", ".join(ns_list)})',
        more_hints=[ 'The c9s provider cannot access the network namespaces of containers running in Kubernetes' ],
        category=log.IncorrectValue,
        module='c9s',
        doc_url='labs/c9s/#c9s-limitations')

    tc_list = [ intf.ifname for intf in node.interfaces if 'tc' in intf ]
    if tc_list:
      log.error(
        f'Node {node.name} uses traffic control (tc) on {", ".join(tc_list)}',
        more_hints=[ 'The c9s provider does not support traffic control yet' ],
        category=log.IncorrectValue,
        module='c9s',
        doc_url='labs/c9s/#c9s-limitations')

  """
  Create the containerlab topology file without the containerlab batches and stages (clabernetes
  does not support them, so we skip the Containerlab.create method adding them) and the node
  groups (clabernetes uses the node group as a Kubernetes label that cannot contain a list of groups)
  """
  def create(self, topology: Box, fname: typing.Optional[str]) -> None:
    c_topology = get_box(topology)
    c_topology.pop('groups',None)
    _Provider.create(self,c_topology,fname)

  """
  The lab runs in the Kubernetes cluster: there are no bridges, kernel modules, or OVS installation
  to check or set up on the local host (this is the Containerlab method without the OVS check)
  """
  def post_configuration_create(self, topology: Box) -> None:
    for n in topology.nodes.values():
      if devices.get_provider(n,topology.defaults) != self.provider:
        continue
      binds.check_node_binds(n,self.provider)
      configs.generate_startup_config(n,self.provider)

  """
  The containerlab commands that don't specify the runtime (for example, the container health
  check) have to use the c9s runtime
  """
  def pre_start_lab(self, topology: Box) -> None:
    os.environ['CLAB_RUNTIME'] = 'c9s'

  def pre_stop_lab(self, topology: Box) -> None:
    os.environ['CLAB_RUNTIME'] = 'c9s'

  def post_stop_lab(self, topology: Box) -> None:
    pass

  def get_lab_status(self,collect_status: dict) -> Box:
    stat_box = get_empty_box()
    try:
      status = external_commands.run_command(
                  'containerlab --runtime c9s inspect --all --format json',
                  check_result=True,
                  ignore_errors=True,
                  return_stdout=True,
                  run_always=True)
      if not isinstance(status,str):
        return stat_box

      for lab_data in json.loads(status).values():
        for c_data in lab_data:
          c_state = c_data.get('state','')
          c_status = c_data.get('status','')
          stat_box[c_data['name']].status = f'{c_state} ({c_status})' if c_status and c_status != c_state else c_state
          stat_box[c_data['name']].image = c_data.get('image','')
    except Exception as ex:
      log.error('Cannot get clabernetes lab status',category=log.FatalError,module='c9s',more_data=str(ex))

    return stat_box

  """
  The containerlab c9s runtime names the lab nodes <lab>-<node> regardless of the containerlab
  prefix, and changes the lab and node names into Kubernetes names
  """
  def get_node_name(self, node: str, topology: Box) -> str:
    return f'{kubernetes_name(topology.name)}-{kubernetes_name(node)}'

  def validate_node_image(self, node: Box, topology: Box) -> None:
    pass                                                  # The Kubernetes cluster pulls the images

  """
  The c9s provider cannot execute commands in the lab containers or copy files into them yet, so
  it cannot deploy the device configurations, connect to the lab nodes, capture packets, set
  traffic control, or control individual nodes
  """
  def exec_command(
        self, node: Box, topology: Box,
        cmd: list, interactive: bool = False, container: typing.Optional[str] = None) -> list:
    not_supported('execute commands in the lab containers')

  def copy_command(self, node: Box, topology: Box, src: str, dst: str) -> list:
    not_supported('copy files into the lab containers')

  def capture_command(self, node: Box, topology: Box, args: argparse.Namespace) -> list:
    not_supported('capture packets')

  def control_node(self, node: Box, topology: Box, action: str) -> bool:
    not_supported('control individual lab nodes')

  def set_tc(self, node: Box, topology: Box, intf: Box, error: bool = True) -> None:
    not_supported('set traffic control')

  """
  netlab deploys the device configurations in parallel threads that cannot abort netlab, so we
  mark the configuration deployment as failed instead
  """
  def deploy_node_config(self, node: Box, topology: Box, deploy_list: list) -> None:
    with PRINT_LOCK:
      log.error(
        f'The c9s provider cannot deploy the configuration of {node.name} yet',
        category=log.FatalError,
        module='c9s',
        more_hints=[ SUPPORTED_HINT ],
        doc_url='labs/c9s/#c9s-limitations')
    for item in deploy_list:
      append_to_list(node._deploy,'failed',item)
