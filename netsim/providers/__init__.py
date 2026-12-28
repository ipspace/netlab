#
# Dynamic virtualization provider framework
#
# Individual virtualization providers are defined in modules within this directory inheriting
# Provider class and replacing or augmenting its methods (most commonly, transform)
#

import ipaddress
import os
import pathlib
import platform
import threading
import typing

# Related modules
from box import Box

from ..augment import devices, links
from ..data import append_to_list, box_to_dict, filemaps, get_box, get_empty_box
from ..data.types import must_be_provider
from ..outputs.ansible import get_host_addresses
from ..utils import files as _files
from ..utils import log, strings, templates
from ..utils.callback import Callback

"""
Constants shared across all providers. They were in the _Provider class, but were moved
here because we need to refer to them from functions that are not class methods.
"""
SHARED_PREFIX = '-shared-'
SHARED_SUFFIX = 'shared'
READ_ONLY_SUFFIX = 'ro'
PRINT_LOCK = threading.Lock()

def get_cpu_model() -> str:
  processor_name = ""
  if platform.system() == "Windows":
    processor_name = platform.processor()
  elif platform.system() == "Darwin":
    processor_name = "arm64"          # Assume Apple silicon for MacOS
  elif platform.system() == "Linux":
    # This might fail on some Linux distributions, but it's a reasonable default
    try:
      processor_name = pathlib.Path("/proc/cpuinfo").read_text().splitlines()[1].split()[2]
    except Exception:
      processor_name = platform.processor()
  return processor_name.lower()

"""
The generic provider class. Used as a super class of all other providers
"""
class _Provider(Callback):

  def __init__(self, provider: str, data: Box) -> None:
    self.provider = provider
    if 'template' in data:
      self._default_template_name = data.template

  @classmethod
  def load(self, provider: str, data: Box) -> '_Provider':
    module_name = __name__+"."+provider
    obj = self.find_class(module_name)
    if obj:
      return obj(provider,data)
    else:
      return _Provider(provider,data)

  def init(self,topology: Box) -> None:
    pass

  def get_template_path(self) -> str:
    return 'templates/provider/' + self.provider

  """
  Get the provider modules used to find the provider templates: the current provider and its
  parent providers. A child provider uses the templates of its parent provider unless it has
  its own templates with the same names
  """
  def get_template_providers(self, topology: Box) -> list:
    p_list = [ self ]
    while True:
      p_parent = topology.defaults.providers[p_list[-1].provider].get('parent',None)
      if not p_parent or p_parent in [ p.provider for p in p_list ]:    # Stop at the top provider or in a loop
        return p_list
      p_list.append(get_provider_module(topology,p_parent))

  def get_full_template_path(self, topology: Box) -> list:
    return [ str(_files.get_moddir() / p.get_template_path()) for p in self.get_template_providers(topology) ]

  def get_template_search_path(self, topology: Box) -> list:
    search_path = []
    for p in self.get_template_providers(topology):
      search_path += _files.get_search_path(p.provider,pkg_path_component=p.get_template_path(),topology=topology)
    return search_path

  def get_output_name(self, fname: typing.Optional[str], topology: Box) -> str:
    if fname:
      return fname

    fname = topology.defaults.providers[self.provider].config
    if fname:
      return fname

    return "Vagrantfile"

  _default_template_name = "Vagrantfile.j2"

  def get_root_template(self) -> str:
    return self._default_template_name

  def node_image_version(self, topology: Box) -> None:
    for _,n in topology.nodes.items():
      if '.' in n.box:
        image_spec = n.box.split(':')
        n.box = image_spec[0]
        if len(image_spec) > 1:
          n.box_version = image_spec[1]

  def transform_node_images(self, topology: Box) -> None:
    pass

  def validate_node_image(self, node: Box, topology: Box) -> None:
    pass

  def transform(self, topology: Box) -> None:
    self.transform_node_images(topology)
    if "processor" in topology.defaults:
      return
    else:
      topology.defaults.processor = get_cpu_model()

  def create(self, topology: Box, fname: typing.Optional[str]) -> None:
    self.transform(topology)
    fname = self.get_output_name(fname,topology)
    tname = self.get_root_template()
    try:
      search_path = self.get_template_search_path(topology)
      t_data = box_to_dict(topology)
      t_data['current_provider'] = self.provider          # Provider templates use it to access the provider node data
      r_text = templates.render_template(
        data=t_data,
        j2_file=tname,
        extra_path=search_path)
    except Exception as ex:
      log.error(
        text=f"Error rendering {fname} from {tname}",
        more_data=templates.template_error_data(tname,ex),
        module=self.provider,
        category=log.FatalError,
        exit_on_error=True)

    _files.create_file_from_text(fname,r_text)
    if fname != '-':
      log.status_created()
      print(f"provider configuration file: {fname}",flush=True)
      self.post_configuration_create(topology)
    else:
      print("\n",flush=True)

  def post_start_lab(self, topology: Box) -> None:
    pass

  def pre_start_lab(self, topology: Box) -> None:
    pass

  def pre_stop_lab(self, topology: Box) -> None:
    pass

  def post_stop_lab(self, topology: Box) -> None:
    pass

  def post_configuration_create(self, topology: Box) -> None:
    pass

  def health_check(self, nodeset: list, topology: Box) -> None:
    pass

  def get_lab_status(self,collect_status: dict) -> Box:
    return get_empty_box()
  
  def get_node_name(self, node: str, topology: Box) -> str:
    return node

  """
  Build the command that executes a command within a container node. An interactive
  command gets the standard input and a terminal. The default is 'docker exec' executed
  in the container specified by the caller (for example, the ansible_host inventory
  variable) or in the container named after the node
  """
  def exec_command(
        self, node: Box, topology: Box,
        cmd: list, interactive: bool = False, container: typing.Optional[str] = None) -> list:
    c_args = [ 'docker','exec' ] + ([ '-it' ] if interactive else [])
    return c_args + [ container or self.get_node_name(node.name,topology) ] + cmd

  """
  Build the command that copies a local file into a container node. The default is 'docker cp'
  """
  def copy_command(self, node: Box, topology: Box, src: str, dst: str) -> list:
    return [ 'docker','cp','-q',src,f'{self.get_node_name(node.name,topology)}:{dst}' ]

  def set_tc(self, node: Box, topology: Box, intf: Box) -> None:
    n_provider = devices.get_provider(node,topology.defaults)
    log.warning(
      text=f'tc is not supported (node {node.name}, link {intf.name})',
      module=n_provider,
      flag=f'{n_provider}.tc',
      doc_url='links/#links-netem')

  """
  Generic provider pre-transform processing: Mark multi-provider links
  """
  def pre_transform(self,topology : Box) -> None:
    if not 'links' in topology:
      return

    for l in topology.links:
      for intf in l.interfaces:
        node = topology.nodes[intf.node]
        if not 'provider' in node:
          continue

        p_name = topology.provider                          # Get primary and secondary provider
        s_name = node.provider                              # ... to make the rest of the code more readable
        if p_name == s_name:                                # ... nothing to do if they're the same
          continue

        l[p_name].provider[s_name] = True                   # Collect secondary link provider(s)
        if 'uplink' in l[p_name]:                           # ... and copy primary uplink to secondary uplink
          l[s_name].uplink = l[p_name].uplink

  """
  Generic provider pre-output transform: remove loopback links
  """
  def pre_output_transform(self, topology: Box) -> None:
    if not 'links' in topology:
      return

    topology.links = [
      link for link in topology.links if link.type not in links.VIRTUAL_INTERFACE_TYPES ]

def init_provider_modules(p_set: set, topology: Box) -> None:
  for provider in p_set:
    p_module = get_provider_module(topology,provider)
    p_module.call('init',topology)

def select_primary_provider(topology: Box) -> None:
  """
  select_primary_provider: Find the top provider for the topology. For example, you can have
  clab nodes under libvirt provider, but not vice versa
  """
  p_default = topology.provider
  if log.pending_errors():                        # Group data could contain invalid providers (already reported)
    return                                        # ... and the caller exits on errors anyway

  for n_name,ndata in topology.nodes.items():     # Validate node providers before using them
    if 'provider' in ndata:
      must_be_provider(ndata,'provider',f'nodes.{n_name}',module='nodes')

  if log.pending_errors():                        # Found invalid node providers, get out of here
    return

  # Build a set of all providers used in the topology
  p_set = { ndata.provider if 'provider' in ndata else p_default for ndata in topology.nodes.values() }
  init_provider_modules(p_set,topology)
  if len(p_set) == 1:                             # Single-provider topology
    p_used = list(p_set)[0]
    if p_default != p_used:                       # ... but not using the (default) primary provider
      log.warning(
        text=f'Topology provider changed from {p_default} to {p_used}. Nodes are not affected',
        flag='providers.change',
        module='providers',
        doc_url='netlab/up/#netlab-up-provider')
      topology.provider = p_used
      topology.defaults.provider = p_used
      return

  # Now build the list of providers that can be mixed (in relative order)
  p_mix_list = [ x for x in topology.defaults.const.multi_provider if x in p_set ]
  if not p_mix_list:                              # No relevant providers
    return
  
  # Select the top provider from that list
  p_top = p_mix_list[0]
  if p_top == p_default:
    return                                        # No need to change the top provider

  topology.provider = p_top                       # Change the top provider
  topology.defaults.provider = p_top
  for ndata in topology.nodes.values():           # Now set the explicit providers for all nodes that need it
    if not 'provider' in ndata:
      ndata.provider = p_default

  log.warning(
    text=f'Topology provider changed from {p_default} to {p_top}. Nodes are not affected',
    flag='providers.change',
    module='providers',
    doc_url='netlab/up/#netlab-up-provider')

"""
Get a pointer to provider module. Cached in topology._Providers
"""
def get_provider_module(topology: Box, pname: str) -> _Provider:
  if not pname in topology._Providers:
    topology._Providers[pname] = _Provider.load(pname,topology.defaults.providers[pname])

  return topology._Providers[pname]

"""
Execute a topology-wide provider hook
"""
def execute(hook: str, topology: Box) -> None:
  p_module = get_provider_module(topology,topology.provider)
  p_module.call(hook,topology)

  for node in topology.nodes.values():
    execute_node(f'node_{hook}',node,topology)

"""
Execute a node-level provider hook
"""
def execute_node(hook: str, node: Box, topology: Box, **kwargs: typing.Any) -> typing.Any:
  node_provider = devices.get_provider(node,topology.defaults)
  p_module = get_provider_module(topology,node_provider)
  return p_module.call(hook,node,topology,**kwargs)

"""
Mark all nodes and links with relevant provider(s)
"""
def mark_providers(topology: Box) -> None:
  for n in topology.nodes.values():                 # Set 'provider' attribute on all nodes
    if 'provider' in n:
      continue

    n.provider = topology.provider

  for l in topology.links:                          # Set 'providers' attribute on all links
    for intf in l.interfaces:
      if intf.node not in topology.nodes:
        continue
      node = topology.nodes[intf.node]
      l.provider[node.provider] = True

"""
Select a subset of the topology -- links and nodes relevant to the current provider
"""
def select_topology(topology: Box, provider: str) -> Box:
  topology = get_box(topology)                      # Create a copy of the topology
  for n in list(topology.nodes.keys()):             # Remove all nodes not belonging to the current provider
    if topology.nodes[n].provider != provider:
      topology.nodes[n].unmanaged = True

  topology.links = [ l for l in topology.links if provider in l.provider ]      # Retain only the links used by current provider
  return topology

"""
get_forwarded_ports -- build a list of default provider forwarded ports for the specified node
"""
def get_provider_forwarded_ports(node: Box, topology: Box) -> list:
  p = devices.get_provider(node,topology.defaults)
  fmap = topology.defaults.providers[p].get('forwarded',{})     # Provider-specific forwarded ports
  if not fmap:                                                  # No forwarded ports?
    return []                                                   # ... return an empty list

  pmap = topology.defaults.ports                                # Mappings of port names into TCP numbers
  node_fp = []                                                  # Forwarded ports for the current node

  for fp,fstart in fmap.items():                                # Iterate over forwarded ports
    if not fp in pmap:                                          # Is the port we're trying to forward known to netlab?
      continue                                                  # ... nope, bad luck, move on
    node_fp.append([ fstart + node.id, pmap[fp]])               # Append [host,device] port mapping

  return node_fp

def node_add_forwarded_ports(node: Box, fplist: list, topology: Box) -> None:
  if not fplist:
    return

  p = devices.get_provider(node,topology.defaults)
  for port_map in fplist:                                       # Iterate over forwarded port mappings
    port_map_string = f'{port_map[0]}:{port_map[1]}'            # Build the provider-compatible map entry
    append_to_list(node[p],'ports',port_map_string)             # ... and add it to the list of forwarded ports

"""
validate_images -- check the images used by individual nodes against provider image repo
"""
def validate_images(topology: Box) -> None:
  for n_data in topology.nodes.values():
    execute_node('validate_node_image',n_data,topology)

  log.exit_on_error()

"""
validate_mgmt_ip -- Validate management IP addresses
"""
def validate_mgmt_ip(
      node: Box,
      provider: str,
      mgmt: Box,
      required: bool = False,
      v4only: bool = False) -> None:

  valid_af = ['ipv4'] if v4only else ['ipv4','ipv6']
  n_mgmt = node.mgmt
  doc_url = f'labs/{provider}/#{provider}-mgmt-ip'
  node_af = [ n_af for n_af in n_mgmt.keys() if n_af in valid_af ]
  if not node_af and required:
    log.error(
      f'Node {node.name} must have {" or ".join(valid_af)} management address',
      category=log.MissingValue,
      module=provider,
      doc_url=doc_url)

  if not mgmt:
    return

  for af in ['ipv4','ipv6']:
    if af not in n_mgmt:
      continue
    m_addr = ipaddress.ip_interface(n_mgmt[af])
    pfx = mgmt.get(f'{af}_pfx',None)
    if pfx is None:
      log.error(
        f'Node {node.name} has an {af} management address, but the mgmt pool does not have an {af} prefix',
        category=log.IncorrectValue,
        module=provider,
        doc_url=doc_url)
    elif not m_addr.network.subnet_of(pfx):
      log.error(
        f'Management {af} address of node {node.name} ({n_mgmt[af]}) is not part of the management subnet',
        category=log.IncorrectValue,
        module=provider,
        doc_url=doc_url)

"""
Execute tc commands
"""
def execute_tc_commands(topology: Box) -> None:
  for ndata in topology.nodes.values():
    for intf in ndata.interfaces:
      if 'tc' not in intf:
        continue
      execute_node('set_tc',node=ndata,topology=topology,intf=intf)

"""
Apply tc netem parameters to the specified interface
"""
NETEM_KW_MAP = {
  'delay': ' delay {delay}ms {jitter}ms'
}

NETEM_SIMPLE_KW = [ 'loss', 'corrupt', 'duplicate', 'reorder', 'rate' ]

def tc_extract_netem_parameters(qdisc: str) -> str:
  if 'qdisc netem' not in qdisc:
    return ''

  if 'root refcnt' not in qdisc:
    log.error(f'Cannot parse netem qdisc parameters: {qdisc}',doc_url='links/#links-netem')
    return ''

  params = qdisc.split('root refcnt')[1].strip(' \n')
  return ' '+params.split(' ',maxsplit=1)[1]

def tc_netem_set(intf: str, tc_data: Box, pfx: str = '') -> typing.Union[str,bool]:
  global NETEM_KW_MAP,NETEM_SIMPLE_KW
  from ..cli import external_commands

  netem_params = ''
  if 'jitter' in tc_data and 'delay' not in tc_data:        # Delay and jitter have to be specified
    tc_data.delay = 0                                       # ... in a single netem parameter
  if 'delay' in tc_data and 'jitter' not in tc_data:        # ... so we have to ensure both of them
    tc_data.jitter = 0                                      # ... are set at the same time

  for kw in tc_data:
    if kw in NETEM_SIMPLE_KW:
      netem_params += f' {kw} {tc_data[kw]}'
    elif kw in NETEM_KW_MAP:
      netem_params += NETEM_KW_MAP[kw].format(**tc_data)

  if 'sudo' not in pfx:
    pfx = 'sudo '+pfx
  qdisc = external_commands.run_command(
    cmd=pfx + f' tc qdisc show dev {intf}',
    ignore_errors=True,return_stdout=True,check_result=True)
  tc_action = tc_data.get('action',None)
  if isinstance(qdisc,str) and 'noqueue' not in qdisc:
    if tc_action == 'show':
      return tc_extract_netem_parameters(qdisc)
    if 'qdisc netem' not in qdisc or tc_action != 'modify' or not(netem_params):
      external_commands.run_command(
        cmd=pfx + f' tc qdisc del dev {intf} root',
        ignore_errors=True,return_stdout=True,check_result=True)
      tc_action = ''
    if not netem_params:
      return ' disabled'

  if netem_params:
    tc_action = 'change' if tc_action == 'modify' else 'add'
    status = external_commands.run_command(pfx + f' tc qdisc {tc_action} dev {intf} root netem'+netem_params)
    return netem_params if status else False
  else:
    return ''

def add_default_config_mode(node: Box, topology: Box) -> bool:
  '''
  If the netlab_config_mode is set, add configured modules to _node_config dictionary
  '''
  cfg_mode = devices.get_node_group_var(node,'netlab_config_mode',topology.defaults)
  if not cfg_mode:
    return False

  d_features = devices.get_device_features(node,topology.defaults)
  if cfg_mode not in d_features.get('initial.config_mode',[]):
    log.error(
      f'Configuration mode {cfg_mode} is not valid for device {node.device} (node {node.name})',
      module='config',
      category=log.IncorrectValue,
      doc_url='platforms/#platform-config-mode')
    return False

  # Get what's already been processed and the list of configuration snippets. That list
  # has to include initial configuration, all modules, and custom config templates
  #
  features = devices.get_device_features(node,topology.defaults)
  mod_list = ['normalize'] if features.initial.get('normalize',False) else []
  mod_list += ['initial'] + node.get('module',[]) + node.get('config',[])
  node_cfg = node.get('_node_config',{}) + node.get('_daemon_config',{})
  node_cfg_path = devices.get_node_group_var(node,'netlab_config_path',topology.defaults)
  for idx,m in enumerate(mod_list,start=1):
    append_to_list(node,'netlab_ansible_skip_module',m)
    m = m.replace('.','@')                        # Use the @-as-. hack for things like bgp.session
    if m in node_cfg:                             # Module already processed, move on
      continue
    file_target = ''                              # By default, config file is not accessible in the container
    if cfg_mode == 'sh':                          # File mapped into container using a containerlab bind
      cfg_path = node_cfg_path or '/etc/config/'
      file_target = f'{cfg_path}{idx:02d}-{m}.sh'
    elif cfg_mode == 'cp_sh':                     # File copied into container, must use existing directory
      cfg_path = node_cfg_path or '/etc/cfg-'
      file_target = f'{cfg_path}-{idx:02d}-{m}.sh'

    # Finally, store the mapping of this config item into _node_config
    node._node_config[m] = f'{file_target}:{cfg_mode}'

  return True
