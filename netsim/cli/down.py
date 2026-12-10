#
# netlab down command
#
# * Read transformed lab topology from snapshot file
# * Stop the lab, including provider-specific pre- and post-stop hooks
# * Clean up the working directory (optional)
#
import argparse
import os
import sys
import typing

from box import Box

from .. import providers
from ..utils import log, status, strings
from . import (
  _hooks,
  _phases,
  external_commands,
  fs_cleanup,
  is_dry_run,
  lab_status_change,
  load_snapshot,
  parser_lab_location,
  set_dry_run,
  set_env_args,
)
from .up import prepare_providers, provider_probes


#
# CLI parser for 'netlab down' command
#
def down_parse(args: typing.List[str]) -> argparse.Namespace:
  parser = argparse.ArgumentParser(
    prog="netlab down",
    description='Destroy the virtual lab')

  parser.add_argument(
    '-v','--verbose',
    dest='verbose',
    action='count',
    default = 0,
    help='Verbose logging (where applicable)')
  parser.add_argument(
    '--cleanup',
    dest='cleanup',
    action='store_true',
    help='Remove all configuration files created by netlab create')
  parser.add_argument(
    '--dry-run',
    dest='dry_run',
    action='store_true',
    help='Print the commands that would be executed, but do not execute them')
  parser.add_argument(
    '--force',
    dest='force',
    action='count', default = 0,
    help='Force shutdown or cleanup (use at your own risk)')
  _phases.add_phase_argument(parser)
  parser_lab_location(parser,instance=True,snapshot=True,action='shut down')

  return parser.parse_args(args)

#
# Cleanup common configuration files
#
def down_cleanup(topology: Box, verbose: bool = False) -> None:
  p_provider = topology.provider
  cleanup_list = topology.defaults.providers[p_provider].cleanup or []

  for s_provider in topology[p_provider].providers:
    cleanup_list.extend(topology.defaults.providers[s_provider].cleanup or [])
    s_filename = topology.defaults.providers[p_provider][s_provider].filename
    if s_filename:
      cleanup_list.append(s_filename)

  cleanup_list.extend(topology.defaults.automation.ansible.cleanup)
  cleanup_list.extend(topology.defaults.automation.configs.cleanup)
  for v in topology.get('_cleanup',{}).values():
    cleanup_list += v if isinstance(v,list) else [ v ]

  cleanup_list.append('netlab.snapshot.yml')
  cleanup_list.append('netlab.snapshot.pickle')
  fs_cleanup(cleanup_list,verbose)

#
# Cleanup tool configuration directories and other tool-related stuff
#
def tool_cleanup(topology: Box, verbose: bool = False) -> None:
  for tool in list(topology.tools.keys()):
    cmds = external_commands.get_tool_command(tool,'cleanup',topology,verbose=False) or []
    cmds.append(f'rm -fr {tool}')
    external_commands.execute_tool_commands(cmds,topology)
    if not is_dry_run():
      print(f"... cleaned up {tool} data")

#
# Stop the provider-specific workloads: the steps before, during, and after the provider stop command
#
def pre_stop_provider(topology: Box, pname: str, sname: typing.Optional[str]) -> None:
  p_name = sname or pname
  p_module = providers.get_provider_module(topology,p_name)

  lab_status_change(topology,f'stopping {p_name} provider')
  log.section_header('Stopping',f'{p_name} nodes','yellow')
  _hooks.run_cli_hooks(topology,'down',f'pre_stop_{p_name}')
  p_module.call('pre_stop_lab',providers.select_topology(topology,p_name))

def stop_provider(topology: Box, pname: str, sname: typing.Optional[str]) -> None:
  p_name = sname or pname

  exec_command = None
  if sname is not None:
    exec_command = topology.defaults.providers[pname][sname].stop

  external_commands.stop_lab(topology.defaults,p_name,"netlab down",exec_command)

def post_stop_provider(topology: Box, pname: str, sname: typing.Optional[str]) -> None:
  p_name = sname or pname
  p_module = providers.get_provider_module(topology,p_name)

  p_module.call('post_stop_lab',providers.select_topology(topology,p_name))
  _hooks.run_cli_hooks(topology,'down',f'post_stop_{p_name}')

'''
lab_dir_mismatch -- check if the lab instance is running in the current directory
'''
def lab_dir_mismatch(topology: Box, args: argparse.Namespace) -> bool:
  lab_id = status.get_lab_id(topology)
  lab_status = status.read_status(topology)       # Find current running instance(s)
  if not lab_id in lab_status:                    # This could be a lab instance from pre-status days
    return False                                  # ... in which case we can shut it down
  if lab_id in lab_status and lab_status[lab_id].dir == os.getcwd():
    return False                                 # Lab instance is known  and this is the correct directory        

  if args.force >= 2:
    return True

  print(f'''
According to the netlab status file, the lab instance '{lab_id}' is running
in directory {lab_status[lab_id].dir}.

You could proceed if you want to clean up the netlab artifacts from this
directory, but you might impact the running lab instance.
''')
  if not strings.confirm('Do you want to proceed?'):
    log.fatal('aborting lab shutdown request')

  return True

"""
Stop external tools
"""
def stop_external_tools(args: argparse.Namespace, topology: Box) -> None:
  lab_status_change(topology,f'stopping external tools')
  for tool in list(topology.tools.keys()):
    cmds = external_commands.get_tool_command(tool,'down',topology)
    if cmds is None:
      continue
    external_commands.execute_tool_commands(cmds,topology)
    if not is_dry_run():
      print(f"... {tool} tool stopped")

  lab_status_change(topology,f'external tools stopped')

"""
The steps of the "lab shutdown" process
"""
def request_shutdown(args: argparse.Namespace, topology: Box) -> None:
  lab_status_change(topology,f'lab shutdown requested{" in conflicting directory" if args.mismatch else ""}')

def probe_providers(args: argparse.Namespace, topology: Box) -> bool:
  try:
    provider_probes(topology)
  except:
    return False                                  # Skip the steps that need the provider

  return True

def stop_tools(args: argparse.Namespace, topology: Box) -> None:
  if 'tools' in topology:
    log.section_header('Stopping','external tools','yellow')
    stop_external_tools(args,topology)

def pre_stop_lab(args: argparse.Namespace, topology: Box) -> None:
  _hooks.run_cli_hooks(topology,'down','pre_stop_lab')

def stop_providers(args: argparse.Namespace, topology: Box) -> None:
  p_provider = topology.provider
  for s_provider in topology[p_provider].providers:
    try:
      _phases.run_steps(PROVIDER_STEPS,args.phases,topology,p_provider,s_provider)
    except:
      if not args.force:
        sys.exit(1)
    print()

  try:
    _phases.run_steps(PROVIDER_STEPS,args.phases,topology,p_provider,None)
  except:
    if not args.force:
      sys.exit(1)

def post_stop_lab(args: argparse.Namespace, topology: Box) -> None:
  _hooks.run_cli_hooks(topology,'down','post_stop_lab')

def cleanup_lab(args: argparse.Namespace, topology: Box) -> None:
  _hooks.run_cli_hooks(topology,'down','pre_cleanup')
  if 'tools' in topology:
    log.section_header('Cleanup',f'tool configuration','yellow')
    tool_cleanup(topology,True)

  log.section_header('Cleanup',f'configuration files','yellow')
  down_cleanup(topology,True)
  _hooks.run_cli_hooks(topology,'down','post_cleanup')

def lab_stopped(args: argparse.Namespace, topology: Box) -> None:
  if not args.mismatch:
    status.remove_lab_status(topology)

  if not is_dry_run():
    status.unlock_directory()

"""
The provider steps are executed for every provider, starting with the secondary ones. The phases
can split them only in a lab with a single provider.
"""
PROVIDER_PHASES = [ 'pre-stop', 'stop', 'post-stop' ]
PROVIDER_STEPS = [
  _phases.Step('provider-pre-stop',  [ 'pre-stop' ],  pre_stop_provider),
  _phases.Step('provider-stop',      [ 'stop' ],      stop_provider),
  _phases.Step('provider-post-stop', [ 'post-stop' ], post_stop_provider),
]

"""
The steps after the provider probes need the provider. When the probes fail, 'netlab down --force'
skips them and continues with the cleanup steps
"""
DOWN_PHASES = [ 'probe', 'tools', 'pre-stop', 'stop', 'post-stop', 'cleanup' ]
STOP_STEPS = [
  _phases.Step('request',    [ 'pre-stop' ],    request_shutdown),
  _phases.Step('probe',      [ 'probe' ],       probe_providers),
  _phases.Step('tools',      [ 'tools' ],       stop_tools),
  _phases.Step('prepare',    DOWN_PHASES,       prepare_providers),
  _phases.Step('pre-stop',   [ 'pre-stop' ],    pre_stop_lab),
  _phases.Step('providers',  PROVIDER_PHASES,   stop_providers),
  _phases.Step('post-stop',  [ 'post-stop' ],   post_stop_lab),
]
CLEANUP_STEPS = [
  _phases.Step('cleanup',    [ 'cleanup' ],     cleanup_lab),
  _phases.Step('done',       [ 'post-stop' ],   lab_stopped),
]

"""
Get the phases of the "lab shutdown" process. The --cleanup flag adds the cleanup phase
to the default phases, the --phase parameter lists the phases to execute.
"""
def get_phases(args: argparse.Namespace) -> typing.List[str]:
  if args.phase is not None:
    if args.cleanup:
      log.fatal(
        'Cannot combine --phase with --cleanup',
        module='netlab down',
        doc_url='dev/phases/#dev-phases-select')
    return _phases.parse_phases(args.phase,DOWN_PHASES,'netlab down')

  return [ p for p in DOWN_PHASES if p != 'cleanup' or args.cleanup ]

def run(cli_args: typing.List[str]) -> None:
  args = down_parse(cli_args)
  log.set_logging_flags(args)
  set_dry_run(args)
  phases = get_phases(args)

  topology = load_snapshot(args,ghosts=False)
  mismatch = lab_dir_mismatch(topology,args)
  set_env_args(args,topology)
  args.phases = phases                            # Set after the CLI arguments are passed to the CLI hooks
  args.mismatch = mismatch
  _phases.check_provider_phases(topology,phases,PROVIDER_PHASES,'netlab down')

  external_commands.LOG_COMMANDS = True
  if not _phases.run_steps(STOP_STEPS,phases,args,topology) and not args.force:
    return                                        # The provider probes failed

  _phases.run_steps(CLEANUP_STEPS,phases,args,topology)
