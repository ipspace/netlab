#
# Containerlab provider module
#
import pathlib
import subprocess
import typing

from box import Box

from ...augment import devices
from ...cli import external_commands
from ...data import append_to_list
from ...utils import log, strings
from .. import PRINT_LOCK, _Provider


def set_node_config_targets(node: Box, topology: Box) -> None:
  '''
  Set target filenames for sh/cp_sh config scripts that have no assigned target
  '''
  if '_node_config' not in node:
    return

  nc_dict = node._node_config
  node_cfg_path: typing.Optional[str] = None
  for nc_idx,nc_module in enumerate(nc_dict,start=100):
    # We have to assign targets to bare sh/cp_sh methods
    if nc_dict[nc_module] not in [':sh',':cp_sh']:
      continue
    if not node_cfg_path:                         # Find a viable config path
      node_cfg_path = devices.get_node_group_var(node,'netlab_config_path',topology.defaults) or '/etc/cfg-'
    nc_dict[nc_module] = f'{node_cfg_path}{nc_idx}-{nc_module}.sh{nc_dict[nc_module]}'

def get_templates_with_mode(n: Box, provider: str, mode: typing.Optional[str]) -> list:
  '''
  Get all configuration snippets with the specified mode
  '''
  t_list = n.get(f'{provider}.config_templates',[])
  return [ item for item in t_list                              # Collect config template items
              if 'mode' in item and                             # ... that have mode set
                 (item.mode == mode or mode is None) ]          # ... and match the requested mode (None == all modes)

'''
Add startup configuration point if the node has config_templates with 'startup' mode
'''
def add_startup_config(n: Box, provider: str) -> None:
  if not get_templates_with_mode(n,provider,'startup'):
    return
  n[provider]['startup-config'] = f'node_files/{n.name}/startup.partial.config'

'''
Generate node startup configuration from configuration snippets with 'startup' mode
in node_files/node folder into the file specified in n.clab.startup-config
'''
def generate_startup_config(n: Box, provider: str) -> None:
  startup_snippets = get_templates_with_mode(n,provider,'startup')
  if not startup_snippets:                        # No startup config snippets
    return

  startup_path = n[provider]['startup-config']
  try:
    with pathlib.Path(startup_path).open("w") as startup_cfg:
      for item in startup_snippets:
        startup_cfg.write(pathlib.Path(f"node_files/{n.name}/{item.source}").read_text())
        startup_cfg.write("\n")
  except Exception as ex:
    log.error(
      f'Cannot open/write startup configuration file {startup_path}',
      more_data=[ str(ex) ],
      module='clab')
    return

  if not log.QUIET:
    log.status_created()
    print(f"startup configuration for {n.name}",flush=True)

def deploy_container_config(node: Box, topology: Box, deploy_list: list, p_module: _Provider) -> None:
  node_name = p_module.get_node_name(node.name,topology)      # Get container/namespace name
  for cfg_item in node[p_module.provider].config_templates:   # Go through configuration files (we know they exist)
    mod_name = cfg_item.source                                # Get module name
    f_type = cfg_item.get('mode',None)
    if mod_name not in deploy_list:                           # ... and skip it if we're not deploying it
      continue
    if f_type == 'cp_sh' and cfg_item.target:                 # Note: checking for non-existent attribute is OK
      cp_status = external_commands.run_command(
                    cmd=p_module.copy_command(
                          node,topology,f'node_files/{node.name}/{cfg_item.source}',cfg_item.target),
                    ignore_errors=True)
      if not cp_status:
        log.error(
          f'Cannot copy configuration file {cfg_item.source} into container {node_name} as {cfg_item.target}',
          category=log.FatalError,
          module='clab',
          skip_header=True)
        continue
      elif log.VERBOSE:
        log.info(f'Copying {mod_name} configuration into {node_name} as {cfg_item.target}')

    config_cmd = None                                         # Command to execute
    if f_type == 'ns':                                        # Is this a host-side script?
      config_cmd = ['sudo','ip','netns','exec',node_name,'sh',f'node_files/{node.name}/{mod_name}' ]
      log.info(f'Executing {mod_name} configuration for node {node.name} (namespace {node_name})')
    elif f_type in ('sh','cp_sh'):
      if not cfg_item.target:
        log.error(
          f'Internal error: bash script for module {mod_name} is not mapped into a container file',
          more_data = [f'node: {node.name} / device: {node.device}'],
          category=log.FatalError,
          module='clab')
        break
      config_cmd = p_module.exec_command(node,topology,[ cfg_item.target ]) # Container-side script
      log.info(f'Executing {mod_name} configuration for node {node.name}')
    elif f_type == 'startup':                                 # Is this part of startup config?
      append_to_list(node._deploy,'startup',mod_name)

    if not config_cmd:                                        # Not an executable file?
      continue

    if log.VERBOSE > 1:
      print(f'clab deploy: running {config_cmd}')
    try:
      status = subprocess.run(config_cmd,capture_output=True,text=True,check=False)
    except Exception as ex:
      status = subprocess.CompletedProcess(config_cmd,returncode=1,stdout='',stderr=str(ex))
    printout = ''                                           # Collect any printout we might have received
    if status.stdout:                                       # ... making sure it ends with a single newline
      stdout = status.stdout.strip(" \n") + "\n"
      printout +='  '+strings.wrap_error_message(stdout,indent=2)
    if status.stderr:
      stderr = status.stderr.strip(" \n") + "\n"
      printout +='  '+strings.wrap_error_message(stderr,indent=2)
    if status.returncode == 0:                              # Everything OK?
      if log.VERBOSE:
        with PRINT_LOCK:
          log.info(f"Results of executing {mod_name} configuration on {node.name}")
          strings.print_colored_text(txt=printout,color='green')
      append_to_list(node._deploy,'success',mod_name)
    else:                                                     # Otherwise we failed
      with PRINT_LOCK:
        if printout:                                            # And print it
          strings.print_colored_text(txt=printout,color='bright_black')
        log.error(
          f'{mod_name} configuration in namespace {node_name} failed for node {node.name}',
          category=log.FatalError,
          more_data=f'Executed command: {config_cmd}',
          skip_header=True,
          module='initial')
      append_to_list(node._deploy,'failed',mod_name)
      break