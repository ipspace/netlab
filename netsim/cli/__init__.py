#!/usr/bin/env python3
#
# Main CLI entry point
#

import argparse
import datetime
import importlib
import os
import shutil
import sys
import time
import typing
from pathlib import Path

from box import Box

from .. import PYTHON_DEPRECATED, __version__, augment
from ..data import global_vars
from ..utils import log, stats, strings
from ..utils import read as _read
from ..utils import status as _status
from . import help

DRY_RUN: bool = False
NETLAB_SCRIPT: str = ''
NETLAB_COMMAND: str = ''

def parser_add_debug(parser: argparse.ArgumentParser, add_test: bool = True) -> None:
  parser.add_argument('--debug', dest='debug', action='store',nargs='*',
                  choices=sorted([
                    'all','addr','cli','links','libvirt','clab','modules','plugin','template',
                    'vlan','vrf','quirks','validate','addressing','groups','status','paths',
                    'external','defaults','loadable','lag','prefixset','netmiko','hooks']),
                  help=argparse.SUPPRESS)
  if add_test:
    parser.add_argument('--test', dest='test', action='store',nargs='*',
                    choices=['errors'],
                    help=argparse.SUPPRESS)

# Some CLI utilities might use the 'verbose' flag without other common arguments
#
def parser_add_verbose(parser: argparse.ArgumentParser, verbose: bool = True, quiet: bool = True) -> None:
  if verbose:
    parser.add_argument('-v','--verbose', dest='verbose', action='count', default = 0,
                    help='Verbose logging (add multiple flags for increased verbosity)')
  if quiet:
    parser.add_argument('-q','--quiet', dest='quiet', action='store_true',
                    help='Report only major errors')

def common_parse_args(debugging: bool = False) -> argparse.ArgumentParser:
  parser = argparse.ArgumentParser(description='Common argument parsing',add_help=False)
  parser.add_argument('--log', dest='logging', action='store_true',
                  help='Enable basic logging')
  parser.add_argument('--raise_on_error', dest='raise_on_error', action='store_true',help=argparse.SUPPRESS)
  parser_add_verbose(parser)
  if debugging:
    parser_add_debug(parser)

  return parser

'''
Add --snapshot or --instance parameter, optionally hiding 'snapshot' from the help message
'''
def parser_lab_location(
      parser: argparse.ArgumentParser,
      snapshot: bool = False,
      instance: bool = False,
      i_used: bool = False,
      hide: bool = False,
      action: str = 'work on') -> None:
  i_flags = ['--instance']
  if not i_used:
    i_flags = ['-i'] + i_flags
  if instance:
    parser.add_argument(
      *i_flags,
      dest='instance',
      action='store',
      help=argparse.SUPPRESS if hide else f'Specify the lab instance to {action}')
  if snapshot:
    parser.add_argument(
      '--snapshot',
      dest='snapshot',
      action='store',
      nargs='?',
      default='netlab.snapshot.pickle',
      const='netlab.snapshot.pickle',
      help=argparse.SUPPRESS if hide else 'Transformed topology snapshot file')

'''
Add parser parameters to specify the data source for reporting/graphing commands.
The data source could be the snapshot file, the topology file, or the lab instance
'''
def parser_data_source(
      parser: argparse.ArgumentParser,
      i_used: bool = False,                       # -i flag is used for something else
      t_used: bool = False,                       # -t flag is used for something else
      action: str = '') -> None:

  action = action or 'use as data source'
  parser_lab_location(parser,i_used=i_used,instance=True,snapshot=True,action=action)
  t_flags = ['--topology'] if t_used else ['-t', '--topology']
  parser.add_argument(
    *t_flags,                                     # Add '--topology' and optional '-t' flag
    dest='topology', action='store',
    help='Topology file or URL')

def parser_subcommands(parser: argparse.ArgumentParser, sc_dict: dict) -> None:
  global NETLAB_COMMAND
  subparsers = parser.add_subparsers(
                  title=f'netlab {NETLAB_COMMAND} subcommands',
                  dest='command',
                  required=True)
  for cmd,dispatch in sc_dict.items():
    cmd_parser = subparsers.add_parser(
      cmd,
      prog=f'netlab {NETLAB_COMMAND} {cmd}',
      description=dispatch.get('description',None))

    cmd_parser.set_defaults(execute=dispatch['exec'])
    dispatch['parser'](cmd_parser)

def subcommand_usage(sc_dict: dict) -> None:
  global NETLAB_COMMAND
  print(f"""Usage:

    netlab {NETLAB_COMMAND} <action> <parameters>

The 'netlab {NETLAB_COMMAND}' command can execute the following actions:
""")
  d_indent = max([ len(k) for k in sc_dict.keys() ]) + 4
  for k,v in sc_dict.items():
    d_text = ' ' + k + ' '*(d_indent-len(k)-1) + v.get('description','???')
    for line in strings.wrap_text_into_lines(d_text,next_line=' '*d_indent):
      print(line)

  print(f"""
Use 'netlab {NETLAB_COMMAND} <action> --help' to get action-specific help
""")

def topology_parse_args() -> argparse.ArgumentParser:
  parser = argparse.ArgumentParser(description='Common topology arguments',add_help=False)
  parser.add_argument('--defaults', dest='defaults', action='store',nargs='*',
                  help='Local topology defaults file')
  parser.add_argument('-d','--device', dest='device', action='store', help='Default device type')
  parser.add_argument('-p','--provider', dest='provider', action='store',help='Override virtualization provider')
  parser.add_argument('--plugin',dest='plugin',action='append',help='Additional plugin(s)')
  parser.add_argument('-s','--set',dest='settings', action='append',help='Additional parameters added to topology file')
  return parser

def set_dry_run(args: argparse.Namespace) -> None:
  global DRY_RUN

  if 'dry_run' in args:
    DRY_RUN = args.dry_run
  else:
    DRY_RUN = False

def is_dry_run() -> bool:
  global DRY_RUN
  return DRY_RUN

"""
Warn the user that their Python release will not be supported in an upcoming netlab release
"""
def check_python_version() -> None:
  if sys.version_info[:2] > PYTHON_DEPRECATED:
    return

  py_version = f'{sys.version_info.major}.{sys.version_info.minor}'
  min_version = f'{PYTHON_DEPRECATED[0]}.{PYTHON_DEPRECATED[1]+1}'
  log.warning(
    text=f'Python {py_version} will not be supported in an upcoming netlab release',
    more_hints=f'Upgrade to Python {min_version} or later to keep receiving netlab updates',
    module='python')

def set_env_args(args: argparse.Namespace, topology: typing.Optional[Box] = None) -> None:
  """
  Sets environment variables from CLI arguments and topology name

  Primarily used by commands that call CLI hooks to give the hook scripts
  visibility into parent command arguments (see #3355)
  """
  for k,v in vars(args).items():
    if not v:                                     # Set environment variables only for
      continue                                    # arguments specified in the command line
    env_key = f'NETLAB_ARGS_{k.upper()}'
    os.environ[env_key] = str(v)
    if log.VERBOSE >= 3:                          # Tell user what we did if they asked for it
      print(f'Setting environment variable {env_key}={v}')

  if not topology:                                # Try to extract topology name
    return                                        # Nope? Oh, well...
  topo_input = topology.get('input',[])           # Topology name should be the first element
  if not topo_input:                              # of the 'input' list
    return                                        # Empty or missing list? Oh, well...
  os.environ['NETLAB_ARGS_TOPOLOGY'] = topo_input[0]
  if log.VERBOSE >= 3:
    print(f'Setting NETLAB_ARGS_TOPOLOGY={topo_input[0]}')

#
# Common file/directory cleanup routine, used by collect/clab/down
#

def fs_cleanup(filelist: typing.List[str], verbose: bool = False) -> None:
  global DRY_RUN
  for fname in filelist:
    if os.path.isdir(fname):
      if DRY_RUN:
        print(f"DRY RUN: removing directory tree {fname}")
        continue
      if verbose:
        print(f"... removing directory tree {fname}")
      try:
        shutil.rmtree(fname)
      except Exception as ex:
        log.fatal(f"Cannot clean up directory {fname}",more_data=str(ex))
    elif os.path.exists(fname):
      if DRY_RUN:
        print(f"DRY RUN: removing {fname}")
        continue
      if verbose:
        print(f"... removing {fname}")
      try:
        os.remove(fname)                                  # Remove the file
        if '/' not in fname:                              # ... and move on if it was from current directory
          continue
        try:                                              # Otherwise try to remove the parent directory
          f_parent = Path(fname).parent
          f_parent.rmdir()
          print(f"... removing empty directory {str(f_parent)}")
        except Exception:                           # No worries if we cannot do that
          pass
      except Exception as ex:                             # Finally, report an error if we cannot remove the file
        log.fatal(f"Cannot remove {fname}",more_data=str(ex))

# Common topology loader (used by create)

def load_topology(args: typing.Union[argparse.Namespace,Box]) -> Box:
  log.set_logging_flags(args)
  relative_name = 'test' in args and args.test and 'errors' in args.test
  topology = _read.load(args.topology,args.defaults,relative_topo_name=relative_name)

  if args.settings or args.device or args.provider or args.plugin:
    topology.nodes = augment.nodes.create_node_dict(topology.nodes)
    _read.add_cli_args(topology,args)

  log.exit_on_error()
  return topology

"""
Find a lab instance and change directory so the rest of the shutdown
process works from that directory
"""
def change_lab_instance(instance: typing.Union[int,str], quiet: bool = False) -> None:
  topology = _read.system_defaults()
  lab_states = _status.read_status(topology)
  try:                                                      # Maybe the instance is an integer?
    instance = int(instance)
  except:
    pass

  if not instance in lab_states:
    error_and_exit(
      f'Unknown instance {instance}',
      more_hints=[ "Use 'netlab status --all' to display running instances" ],
      doc_url='example/lab-start/#tutorial-lab-another-dir')

  target_dir = lab_states[instance].dir
  try:
    os.chdir(target_dir)
  except Exception as ex:
    log.fatal(f'Cannot change directory to {target_dir}',more_data=str(ex))
  
  if not quiet:
    log.status_green('CHANGED','')
    print(f'Selected instance {instance}, current directory changed to {target_dir}')

#
# Snapshot loading code -- loads the specified snapshot file and checks its modification date
#
def load_snapshot(
      args: typing.Union[argparse.Namespace,Box],
      ghosts: bool = True,
      warn_modified: bool = True) -> Box:
  if 'instance' in args and args.instance:
    change_lab_instance(args.instance,args.quiet if 'quiet' in args else False)
  
  snapshot = 'netlab.snapshot.pickle'
  if 'snapshot' in args and args.snapshot and args.snapshot != snapshot:
    snapshot = args.snapshot
    if 'quiet' not in args or not args.quiet:
      log.info(f'Using lab snapshot file {args.snapshot}')

  if not os.path.isfile(snapshot):
    error_and_exit(
      f"The topology snapshot file {snapshot} does not exist",
      more_hints=[
          "Looks like no lab was started from this directory",
          "Use 'netlab status --all' to display labs running on this system"],
      doc_url='example/lab-start/#tutorial-find-lab')

  if '.pickle' in snapshot:
    topology = _read.load_pickled_data(snapshot)
  else:
    yaml_topology = _read.read_yaml(filename=snapshot)
    if yaml_topology is None:
      log.fatal(f"Cannot read the topology snapshot file {args.snapshot}")
    topology = yaml_topology

  topology._input.snapshot = snapshot

  if '_netlab_version' not in topology:
    log.fatal(f"{args.snapshot} is either not a netlab snapshot file or was created with an older netlab version")

  if not ghosts:
    topology = augment.nodes.ghost_buster(topology)

  topology.defaults._cache.timestamp = time.time()
  global_vars.init(topology)
  log.skip_error_header()                         # Errors found from now on are not lab topology errors
  check_modified_source(snapshot,topology,warn_modified)
  return topology

"""
Load data for a reporting/graphing command. The data source could be specified as

* A lab instance -- unconditionally change directory and load the snapshot file
* A snapshot file -- used when exist
* A topology file
"""
def load_data_source(args: argparse.Namespace, ghosts: bool = True) -> Box:
  from . import create

  global NETLAB_COMMAND

  if not args.topology:
    # No topology specified, try to load data from instance/snapshot
    # but only if the instance is specified or the snapshot file exists
    #
    if args.instance or os.path.isfile(args.snapshot):
      return load_snapshot(args)
    
    args.topology = 'topology.yml'                # no instance/valid snapshot, try default topology
  else:                                           # topology file was specified, so we must use it
    if args.instance:                             # ... but not together with instance
      error_and_exit('Cannot specify --topology together with --instance or --snapshot')

  # If we got here, either the use specified topology file or we failed to
  # load snapshot and have to try to load default topology file. In both
  # cases, the args.topology argument will be set.
  #
  if os.path.isfile(args.topology):
    if not args.quiet:
      log.info(f'Using lab topology file {args.topology}')
    topology = create.run([ args.topology, '-o', 'none' ],report_only=True)
    log.exit_on_error()
    if not topology:
      error_and_exit(f'Could not transform the topology file {args.topology}')
    log.skip_error_header()                       # Errors found from now on are not lab topology errors
    return augment.nodes.ghost_buster(topology)

  error_and_exit(
    f'Could not get the data from {args.snapshot} or lab topology {args.topology}',
    more_hints='Start the lab or specify an alternate topology file with the --topology flag')

def check_modified_source(
      snapshot: str,
      topology: typing.Optional[Box] = None,
      warning: bool = True) -> typing.Optional[str]:

  if topology is None:
    return None

  snap_time = os.path.getmtime(snapshot)

  for infile in topology.get('input',[]):
    if not os.path.exists(infile):
      continue
    in_time = os.path.getmtime(infile)
    if in_time <= snap_time:
      continue

    if warning:
      log.warning(
        text=f'Lab topology source file {infile} has been modified',
        module='cli',
        flag='snapshot.modified',
        more_data=f'after the snapshot {snapshot} has been created',
        hint='recreate')

    topology._input.modified = infile
    return infile

  return None

# get_message: get action-specific message from topology file
#

def get_message(topology: Box, action: str, default_message: bool = False) -> typing.Optional[str]:
  global DRY_RUN
  if not 'message' in topology or DRY_RUN:
    return None

  if isinstance(topology.message,str):                      # We have a single message
    return topology.message if default_message else None    # If the action is OK with getting the default message return it

  if not isinstance(topology.message,Box):                  # Otherwise we should be dealing with a dict
    log.fatal('topology message should be a string or a dict',module='topology',header=True)

  return topology.message.get(action,None)                  # Return action-specific message if it exists

"""
lab_status_update -- generic lab status callback

* Get the lab ID (or default)
* Map lab ID into current directory
* Merge status dictionary or perform status-specific callback
"""

def lab_status_update(
      topology: Box,
      status: Box,
      update: typing.Optional[dict] = None,
      cb: typing.Optional[typing.Callable] = None) -> None:

  if DRY_RUN:                                               # Don't update status if we're in dry-run mode 
    return
  lab_id = _status.get_lab_id(topology)                     # Get the lab ID (or default)
  if not lab_id in status:
    status[lab_id].dir = os.getcwd()                        # Map lab ID into current directory
  if not 'providers' in status[lab_id]:                     # Initialize provider list
    status[lab_id].providers = []

  if update is not None:                                    # Update lab status from a dictionary
    status[lab_id] = status[lab_id] + update
    if 'status' in update:                                  # Append change in lab status to log
      update['log_line'] = update['status']

    if 'log_line' in update:
      if not 'log' in status[lab_id]:                       # Create empty log if needed
        status[lab_id].log = []

      # Append status change to log if it's not a duplicate of the last entry
      # This is to avoid excessive log entries when the status is updated multiple times
      # in a row (e.g. when a lab is being created)
      #
      # However, we want to add duplicate entries if there's some significant time between them
      # (currently 15 seconds)
      #
      time_now  = datetime.datetime.now(datetime.timezone.utc)
      update_log = not isinstance(status[lab_id].timestamp,datetime.datetime)
      if not update_log:
        try:
          update_log = (time_now - status[lab_id].timestamp).seconds > 15
        except:
          pass

      if not status[lab_id].log or not f': {update["log_line"]}' in status[lab_id].log[-1] or update_log:
        timestamp = time_now.astimezone().isoformat()
        status[lab_id].timestamp = time_now
        status[lab_id].log.append(f'{timestamp}: {update["log_line"]}')

  if cb is not None:                                        # If needed, perform status-specific callback        
    cb(status[lab_id])

"""
lab_status_change -- change current lab status
"""
def lab_status_change(topology: Box, new_status: str) -> None:
  global DRY_RUN
  if DRY_RUN:                                              # Don't update status if we're in dry-run mode 
    return

  _status.change_status(
    topology,
    callback = lambda s,t:
      lab_status_update(t,s,
        update = { 'status': new_status }))

"""
lab_status_log -- change current lab status
"""
def lab_status_log(topology: Box, log_line: str) -> None:
  _status.change_status(
    topology,
    callback = lambda s,t:
      lab_status_update(t,s,
        update = { 'log_line': log_line }))

"""
error_and_exit -- display an error message nicer than log.fatal and exit
"""

def error_and_exit(errmsg: str,**kwargs: typing.Any) -> typing.NoReturn:
  global NETLAB_COMMAND
  if 'module' not in kwargs:
    kwargs['module'] = NETLAB_COMMAND
  if 'category' not in kwargs:
    kwargs['category'] = log.FatalError

  for kw in ['skip_header','exit_on_error']:
    if kw not in kwargs:
      kwargs[kw] = True

  log.error(errmsg,**kwargs)
  sys.exit(1)

#
# Main command dispatcher
#
# The command to execute is the first CLI argument. We try to load a module with the same name
# and if the module load fails for whatever reason we generate an error and exit.
#
# However, the module load could fail due to coding errors within the module (not because the module
# does not exist), in which case the 'debug' command becomes useful - it loads the required module
# without the exception handling, resulting in a nice error printout.
#
# After we have the module that we hope will execute the desired command, we check whether it has
# a 'run' function, and if it does, we call it with the remaining arguments.
#

def main() -> None:
  script = sys.argv[0]                                      # Find how netlab was executed
  script = shutil.which(script) or script                   # Find the actual command if no directory was specified
  lab_commands(os.path.realpath(script))                    # Turn that into real path so 'netlab' can be called even after cwd()

def loading_error(ex: Exception, modname: str) -> typing.NoReturn:
  error_and_exit(
    f"Internal error: cannot import {modname}: {str(ex)}",
    more_hints=[f'Start python3 and execute "import {modname}" for more details'],
    module='netlab')

def lab_commands(script: str) -> None:
  global NETLAB_SCRIPT,NETLAB_COMMAND
  NETLAB_SCRIPT = script
  if len(sys.argv) < 2:
    help.run([])
    sys.exit()

  arg_start = 2
  mod = None
  cmd = sys.argv[1]

  if cmd in ['-h','--help']:
    cmd = 'help'

  NETLAB_COMMAND = cmd
  modname = f"{__name__}.{cmd}"
  try:
    mod = importlib.import_module("."+cmd,__name__)
  except ModuleNotFoundError as ex:
    if getattr(ex,'name',None) == modname:
      error_and_exit(
        f'Unknown command {cmd}',
        module='netlab',
        more_hints=[ "Use 'netlab help' to get the list of valid commands" ],
        doc_url='netlab/cli/#netlab-cli')
    else:
      loading_error(ex,modname)
  except Exception as ex:
    loading_error(ex,modname)

  stats.stats_counter_update(f'cli.{cmd}.start')
  if mod:
    if hasattr(mod,'run'):
      mod.run(sys.argv[arg_start:])   # type: ignore
      stats.stats_counter_update(f'cli.{cmd}.done')
      return
    else:
      error_and_exit(f"Module {modname} does not have a valid entry point")
  else:
    error_and_exit(f'Could not import module {modname}')

  sys.exit(1)
