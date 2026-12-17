#
# Containerlab provider module
#
import json
import os
import pathlib
import shutil
import time

from box import Box

from ...augment import devices
from ...cli import external_commands, is_dry_run
from ...data import append_to_list, get_empty_box
from ...data.types import must_be_dict
from ...utils import linuxbridge, log, strings


def use_ovs_bridge( topology: Box ) -> bool:
  return topology.defaults.providers.clab.bridge_type == "ovs-bridge"

def create_linux_bridge( brname: str ) -> bool:
  if linuxbridge.bridge_exists(brname) and not is_dry_run():
    log.print_verbose(f'Linux bridge {brname} already exists, skipping')
    return True

  status = external_commands.run_command(
      ['sudo','ip','link','add','name',brname,'type','bridge'],check_result=True,return_stdout=True)
  if status is False:
    return False
  log.print_verbose( f"Created Linux bridge '{brname}': {status}" )

  status = external_commands.run_command(
      ['sudo','ip','link','set','dev',brname,'up'],check_result=True,return_stdout=True)
  if status is False:
    return False
  log.print_verbose( f"Enable Linux bridge '{brname}': {status}" )

  status = linuxbridge.configure_bridge_forwarding(brname)
  return status

def destroy_linux_bridge( brname: str ) -> bool:
  status = external_commands.run_command(
      ['sudo','ip','link','del','dev',brname],check_result=True,return_stdout=True)
  if status is False:
    return False
  log.print_verbose( f"Delete Linux bridge '{brname}': {status}" )
  return True

_OVS_OK: bool = False
def check_ovs_installation() -> None:
  global _OVS_OK
  if _OVS_OK:
    return

  if not shutil.which('ovs-vsctl'):
    log.error(
      'Open vSwitch package is not installed, you cannot use OVS bridges with containerlab',
      more_hints = [
        'This error was caused by defaults.providers.clab.bridge_type being set to ovs-bridge',
        'Use "sudo apt install openvswitch-switch" on Ubuntu or an equivalent command to install Open vSwitch'],
      category=log.FatalError,
      module='clab',
      doc_url='labs/clab/#clab-bridges')
    log.exit_on_error()

  _OVS_OK = True

def create_ovs_bridge( brname: str ) -> bool:
  check_ovs_installation()
  status = external_commands.run_command(
      ['sudo','ovs-vsctl','add-br',brname],check_result=True,return_stdout=True)
  if status is False:
    return False
  log.print_verbose( f"Create OVS bridge '{brname}': {status}" )
  return True

def destroy_ovs_bridge( brname: str ) -> bool:
  status = external_commands.run_command(
      ['sudo','ovs-vsctl','del-br',brname],check_result=True,return_stdout=True)
  if status is False:
    return False
  log.print_verbose( f"Delete OVS bridge '{brname}': {status}" )
  return True

'''
get_loaded_kernel_modules: Get the list of loaded kernel modules from '/proc/modules'

Returns an empty list if '/proc/modules' cannot be read (for example, when the kernel
has no loadable module support), so the caller tries to load all the modules it needs
'''
def get_loaded_kernel_modules() -> list:
  try:
    mod_list = pathlib.Path('/proc/modules').read_text().split('\n')
  except OSError:
    return []
  return [ line.split(' ')[0] for line in mod_list ]

'''
load_kmods: Load kernel modules before starting containers

The kernel modules needed for individual netlab modules are defined in provider- or device 'kmods'
dictionary. If the device 'kmods' value is 'None' then the device uses the standard setup, otherwise
you could specify which kernel modules you want to load.
'''
def load_kmods(topology: Box, provider: str) -> None:
  defs = topology.defaults
  clab_kmods = defs.providers.clab.kmods
  kmod_list  = get_empty_box()

  for ndata in topology.nodes.values():                     # Iterate over all nodes
    if ndata.get('provider') != provider:                   # The node is not using this provider, move on
      continue
    ddata = devices.get_provider_data(ndata,defs)           # Get device data for the current node
    if 'kmods' not in ddata:                                # Kmods attribute is not there, the device is not using kernel modules
      continue
    must_be_dict(ddata,'kmods',path=f'defaults.devices.{ndata.device}.{provider}',create_empty=True)
    kdata = clab_kmods + ddata.kmods                        # Merge device-specific modules with system-wide kernel module definition

    # At this point, we have device-specific dictionary mapping netlab modules into kernel modules
    #
    for m in (['initial']+ndata.get('module',[])+ndata.get('config',[])):  # Now iterate over all the netlab modules the node uses
      kmod_key = m.replace('.','@')                         # Module names have no dots, plugins like tunnel.gre need to use @-as-.
      if kmod_key not in kdata:                             # The netlab module does not need any kernel modules
        continue                                            # ... move on
      for kmod in kdata[kmod_key]:                          # Next, add individual kernel modules in the kdata entry
        append_to_list(kmod_list,m,kmod)                    # ... to the module-specific list of kernel mdules

  # Now we have lists of kernel modules that have to be loaded based on netlab modules used in lab topology
  # Next step: for every netlab module, load the missing kernel modules
  #
  for m in kmod_list.keys():
    loaded_kmods = get_loaded_kernel_modules()
    needed_kmods = [ kmod for kmod in kmod_list[m] if kmod.replace('?','') not in loaded_kmods ]
    if not needed_kmods:
      continue

    # Any required modules? If so, print the message
    #
    if [ kmod for kmod in needed_kmods if '?' not in kmod ] or log.VERBOSE:
      mod_names = [ kmod.replace('?','') for kmod in needed_kmods ]
      strings.print_colored_text('[LOADING] ','bright_cyan',None)
      print(f'Loading Linux kernel modules {",".join(mod_names)} required by containers using {m} module',flush=True)

    for kmod in needed_kmods:
      load_mod = kmod.replace('?','')                       # Get the true module name
      status = external_commands.run_command(
        ['sudo','modprobe',load_mod ],
        ignore_errors=True,
        check_result=not log.VERBOSE,                       # Hide STDOUT if we're not in verbose mode
        return_stdout=not log.VERBOSE)                      # ... so we won't annoy users for optional module failures
      if status is False:
        if '?' not in kmod:
          log.error(
            f'Cannot load Linux kernel module {load_mod}',log.IncorrectValue,'clab',
            doc_url='labs/clab/#clab-kernel-modules')
        elif log.VERBOSE:
          log.info(f'Cannot load optional Linux kernel module {load_mod}')

  log.exit_on_error()

def set_clab_runtime(topology: Box, provider: str) -> None:
  runtime = topology.defaults.providers[provider].get('runtime',None)
  if not runtime:
    return

  if runtime == 'podman' and os.geteuid() != 0:
    log.fatal('You must run netlab as the root user when using podman',doc_url='labs/clab/#clab-podman')

  if os.environ.get('CLAB_RUNTIME',None) == str(runtime):
    return

  log.info(f'Setting containerlab runtime to {runtime}')
  os.environ['CLAB_RUNTIME'] = str(runtime)

def health_ready_setup(topology: Box, provider: str) -> None:
  """
  Modify device definitions to prepare for the container healthcheck. For every
  device that has the initial.healthcheck feature, add 'health' to clab
  netlab_ready group variable.
  """
  dev_done: dict = {}
  defaults = topology.defaults

  for n_data in topology.nodes.values():
    n_device = n_data.get('device',defaults.get('device',None))
    if not isinstance(n_device,str) or n_device in dev_done:   # Invalid devices are reported by the node validation
      continue
    n_provider = devices.get_provider(n_data,defaults)
    if n_provider != provider:
      continue

    dev_done[n_device] = True
    dev_data = defaults.devices.get(n_device,{})
    dev_health = dev_data.get(f'{provider}.features.initial.healthcheck',False)
    if not dev_health:
      continue

    if f'{provider}.group_vars.netlab_ready' not in dev_data:
      if 'group_vars.netlab_ready' in dev_data:
        dev_data[provider].group_vars.netlab_ready = dev_data.group_vars.netlab_ready

    append_to_list(dev_data[provider].group_vars,'netlab_ready','health')

def health_check(containers: list, timeout: int, topology: Box, provider: str) -> None:
  """
  Check container health. Keep executing "get_unhealthy_containers" until all devices are healthy
  or the timeout expires.
  """
  start_time = time.time()
  end_time = start_time + timeout
  waitset = []
  while time.time() < end_time:
    waitset = get_unhealthy_containers(containers,topology,provider)
    if not waitset:
      elapsed = round(time.time() - start_time,1)
      log.info(f"All containers are healthy after {elapsed} seconds, continuing the lab configuration process")
      return
    w_time = int(time.time() - start_time)
    if not log.QUIET:
      print(
        f'Waiting for {len(waitset)} container(s) ({w_time} seconds)   ',end='\r',flush=True)
    time.sleep(1)

  log.error(
    f'{len(waitset)} containers were not healthy after {timeout} seconds',
    skip_header=True,
    module='clab',
    category=log.FatalError,
    more_hints=['Increase or remove the defaults.providers.clab.healthy_timeout parameter'],
    doc_url='labs/clab/#vrnetlab-wait')

'''
get_topology_file: get the name of the containerlab topology file. A secondary provider uses
the file name specified in the primary provider settings (for example, clab-augment.yml)
'''
def get_topology_file(topology: Box, provider: str) -> str:
  if topology.provider == provider:
    return topology.defaults.providers[provider].config
  return topology.defaults.providers[topology.provider][provider].filename

def get_unhealthy_containers(containers: list,topology: Box,provider: str) -> list:
  topo_name = get_topology_file(topology,provider)
  cmd = f'containerlab inspect --topo {topo_name} --format json'
  out = external_commands.run_command(
    cmd=cmd,
    ignore_errors=True,return_stdout=True,check_result=True)
  if not isinstance(out,str) or not out:
    log.fatal(f'Cannot get container health status: {cmd} failed',header=False)
  try:
    data = json.loads(out)
  except Exception:
    return ['*']

  unhealthy = []
  for lab_data in data.values():
    for container in lab_data:
      cname = container['name']
      if cname not in containers:
        continue
      if container.get('state','') != 'running':
        log.fatal(f'Container {cname} has crashed, aborting...')
      if container.get('status','') != 'healthy':
        unhealthy.append(container['name'])

  return unhealthy
