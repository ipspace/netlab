#
# Run external commands from netlab CLI
#
import os
import shlex
import subprocess
import sys
import threading
import typing

from box import Box
from packaging import version as _pv

from ..data import global_vars
from ..utils import log, strings
from . import is_dry_run, lab_status_log


def print_step(n: int, txt: str, spacing: typing.Optional[bool] = False) -> None:
  if spacing:
    print()
  print("Step %d: %s" % (n,txt))
  print("=" * 72,flush=True)

def stringify(cmd : typing.Union[str,list]) -> str:
  if isinstance(cmd,list):
    return shlex.join(cmd)
  return str(cmd)

"""
add_netlab_path: Prepend the directory from which the current copy of netlab was ran to the search path
"""
def add_netlab_path() -> None:
  from . import NETLAB_SCRIPT

  netlab_path = os.path.dirname(NETLAB_SCRIPT)
  path = os.environ['PATH']
  if netlab_path in path:
    return

  if log.VERBOSE or log.debug_active('external'):
    print(f"Adding {netlab_path} to system PATH",flush=True)
  os.environ['PATH'] = netlab_path + ":" + os.environ['PATH']

  if log.VERBOSE or log.debug_active('external'):
    print(f"New system path: {os.environ['PATH']}",flush=True)

  return

"""
run_command: Execute an external command specified as a string or a list of CLI parameters

Flags:
* check_result -- return False if the command does not produce any output
* ignore_errors -- do not print errors to the console
* return_stdout -- return the command output instead of True/False
"""
LOG_COMMANDS: bool = False

def log_command(cmd: typing.Union[str,list], status: str) -> None:
  global LOG_COMMANDS
  if not LOG_COMMANDS:
    return

  topology = global_vars.get_topology()
  if not topology:
    log.fatal('Internal error: topology not set',module='log_command')
    return

  cmd_text = cmd if isinstance(cmd,str) else ' '.join(cmd)
  lab_status_log(topology,f'{status}: {cmd_text}')

_CAPTURED = threading.local()                             # Per-thread captured output (run_command can run in parallel threads)

def set_captured_output(stdout: str = '', stderr: str = '') -> None:
  _CAPTURED.stdout = stdout
  _CAPTURED.stderr = stderr

def get_combined_output(stdout_only: bool = False) -> str:
  """
  Return the output captured by the last run_command call executed in the current thread
  """
  stdout = getattr(_CAPTURED,'stdout','')
  if stdout_only:
    return stdout.strip()
  stderr = getattr(_CAPTURED,'stderr','')
  stderr = stderr.strip() + "\n" if stderr else ""
  return stderr + stdout

def run_command(
    cmd : typing.Union[str,list],
    check_result : bool = False,
    ignore_errors: bool = False,
    return_stdout: bool = False,
    return_exitcode: bool = False,
    run_always: bool = False,
    timeout: typing.Optional[float] = None) -> typing.Union[bool,int,str]:

  set_captured_output()

  if log.debug_active('cli'):
    print(f"Not running: {cmd}")
    return True

  if is_dry_run():
    if run_always:
      print(f"RUNNING: {cmd}",flush=True)
    else:
      print(f"DRY RUN: {cmd}")
      return True

  add_netlab_path()
  if isinstance(cmd,str):
    try:
      cmd = shlex.split(cmd)
    except ValueError as ex:
      log.error(f'Malformed shell command: {cmd}',module='cli',category=log.IncorrectValue,more_data=str(ex))
      return False

  if not cmd:                                               # Skip empty commands
    return True

  if log.VERBOSE or log.debug_active('external'):
    print(f"run_command executing: {shlex.join(cmd)}",flush=True)

  try:
    result = subprocess.run(
                cmd,
                capture_output=check_result,
                check=not return_exitcode,
                text=True,
                timeout=timeout)
    if log.debug_active('external') or log.VERBOSE >= 3:
      print(f'... run result: {result}',flush=True)
    if check_result:
      set_captured_output(result.stdout,result.stderr)
    if return_exitcode:
      log_command(cmd,f'FAIL(result.returncode)' if result.returncode else 'OK')
      return result.returncode
    if not check_result:
      log_command(cmd,'OK')
      return True
    if return_stdout:
      log_command(cmd,'OK')
      return result.stdout

    log_command(cmd,'OK' if result.stdout != "" else 'FAIL')
    return result.stdout != ""
  except subprocess.TimeoutExpired:
    if log.debug_active('external') or log.VERBOSE >= 3:
      print(f'... timeout after {timeout} seconds',flush=True)
    log_command(cmd,'TIMEOUT')
    if not log.QUIET and not ignore_errors:
      print(f"Timeout executing {stringify(cmd)} ({timeout} seconds)",flush=True)
    return 1 if return_exitcode else False
  except subprocess.CalledProcessError as ex:
    if log.debug_active('external') or log.VERBOSE >= 3:
      print(f'... called process error: {ex}',flush=True)
    log_command(cmd,'ERROR')
    if not log.QUIET and not ignore_errors:
      print(f"Error executing {stringify(cmd)}:\n  {ex}",flush=True)
    set_captured_output(ex.stdout or '',ex.stderr or '')  # Make sure they are both strings even when we're not capturing outputs
    return False
  except Exception as ex:
    if log.debug_active('external') or log.VERBOSE >= 3:
      print(f'... other process exception: {ex}',flush=True)
    log_command(cmd,'ERROR')
    print(f"Error executing {stringify(cmd)}:\n  {ex}",flush=True)
    return 1 if return_exitcode else False

def test_version(
      p : Box,
      quiet : bool = False,
      pdata : typing.Optional[Box] = None,
      p_name: typing.Optional[str] = None) -> bool:
  """
  Version probe: execute the 'version' command (it should print just the version
  number) and compare its printout with the 'minimum' value. The probe fails
  when the version is too old or cannot be determined.

  A 'minimum' value that does not start with a digit is the name of the provider
  setting with the minimum version (example: 'version' for providers.clab.version)
  """
  minimum = str(p.minimum)
  if not minimum[:1].isdigit():                             # Not a version number, get it from provider settings
    minimum = str(pdata.get(minimum,'')) if pdata else ''

  if not minimum:                                           # No minimum version requirements? Fine with me...
    return True

  try:                                                      # Catch internal bloopers (yeah, they happen)
    min_version = _pv.Version(minimum)
  except _pv.InvalidVersion:
    log.fatal(
      f"Internal error: invalid minimum version '{minimum}' in version probe",
      more_data=p.to_yaml())

  if not p.version or (isinstance(p.version,str) and not p.version.strip()):
    if not quiet:                                           # An empty command would 'succeed' without running
      log.fatal('Version probe has no command to execute',doc_url=p.get('doc_url',None))
    return False

  output = run_command(p.version,check_result=True,ignore_errors=True,return_stdout=True)
  if output is True:                                        # The command was not executed (dry run)
    return True

  txt_sw = str(p.get('software','software'))                # Get the software name to use in error message
  min_flag = f'{p_name}.min_version' if p_name else 'providers.min_version'
  found = output.strip() if isinstance(output,str) else ''  # Empty string would result in versioning error
  try:
    version = _pv.Version(found)
  except _pv.InvalidVersion:                                # Do not reject software just because we cannot read its version
    if not quiet:
      log.warning(                                          # Generate configurable warning message
        text=f'Cannot determine the {txt_sw} version using {stringify(p.version)}',
        more_data=f'Need version {minimum} or later',
        more_hints=p.get('upgrade',None),
        category=log.IncorrectValue,
        flag=min_flag,
        module='cli')
      log.exit_on_error()                                     # Stop if we actually generated an error
      return True                                             # ... otherwise pretend life is good.
    else:
      return False

  if version >= min_version:
    return True

  if not quiet:
    log.fatal(
      f'{txt_sw} version is too old: found version {found}, need {minimum} or later',
      more_hints=p.get('upgrade',None),
      doc_url=p.get('doc_url',None))

  return False

def test_probe(
      p : typing.Union[str,list,Box],
      quiet : bool = False,
      pdata : typing.Optional[Box] = None,
      p_name: typing.Optional[str] = None) -> bool:
  if isinstance(p,str):
    return bool(run_command(p,check_result=True,ignore_errors=quiet))

  elif isinstance(p,list):
    for p_item in p:
      if not test_probe(p_item,quiet,pdata):
        return False
    return True

  elif isinstance(p,Box):
    if 'version' in p:
      return test_version(p,quiet,pdata,p_name)

    OK = bool(run_command(p.cmd,check_result=True,ignore_errors=True))
    if not OK and not quiet:
      log.fatal(p.err,more_hints=p.get('more',None),doc_url=p.get('doc_url',None))
    return OK

  else:
    log.fatal(f"Internal error: invalid probe specification: {p}")
    return False

def set_ansible_flags(cmd : list) -> list:
  if log.VERBOSE:
    cmd.append("-" + "v" * log.VERBOSE)

  if log.QUIET:
    os.environ["ANSIBLE_STDOUT_CALLBACK"] = "selective"

  return cmd

def run_probes(settings: Box, provider: str, step: int = 0) -> None:
  if step:
    print_step(step,f"Checking virtualization provider installation: {provider}",spacing = True)
  elif log.VERBOSE:
    print("Checking virtualization provider installation",flush=True)
  settings.providers[provider]._p_name = provider           # Remember provider name in provider data
  for p in settings.providers[provider].probe:
    if not test_probe(p,pdata=settings.providers[provider],p_name=provider):
      log.fatal("%s failed, aborting" % p)
  if not is_dry_run() and not log.QUIET:
    log.status_success()
    print(f'{provider} installed and working correctly',flush=True)

def deploy_configs(
      command: str = "test",
      fast: typing.Optional[bool] = False,
      deploy_only: bool = True) -> None:
  cmd = ["netlab","initial","--no-message"]
  if deploy_only:
    cmd.append("--deploy")

  if log.VERBOSE:
    cmd.append("-" + "v" * log.VERBOSE)

  if os.environ.get('NETLAB_FAST_CONFIG',None) or fast:
    cmd.append("--fast")

  if not run_command(set_ansible_flags(cmd),ignore_errors=not log.VERBOSE):
    log.fatal("netlab initial failed, aborting...",command)

  log.status_success()
  print("Lab devices configured",flush=True)

def stop_lab(settings: Box, provider: str, command: str = "test", exec_command: typing.Optional[str] = None) -> None:
  if exec_command is None:
    exec_command = settings.providers[provider].stop
  if exec_command:
    print(f"provider {provider}: executing {exec_command}",flush=True)
  if not run_command(exec_command):
    log.fatal(f"{exec_command} failed, aborting...",command)

"""
Get a runtime-related parameter for a tool
"""
def get_tool_runtime_param(tool: str, param: str, verbose: bool, topology: Box) -> typing.Optional[typing.Any]:
  tdata = topology.defaults.tools[tool] + topology.tools[tool]
  runtime = tdata.runtime or 'docker'
  if not runtime in tdata:
    if verbose:
      print(f"... skipping {tool} tool, no {runtime} runtime configuration",flush=True)
    return None

  tdata = tdata[runtime] + tdata
  topology[tool] = tdata                       # Enable 'tool.param' syntax in tool commands
  if not tdata[param]:
    if verbose:
      print(f"... skipping {tool} tool, no {runtime} {param} command",flush=True)
    return None

  return tdata[param]

"""
Get a list of external tool commands to execute
"""
def get_tool_command(tool: str, cmd: str, topology: Box,verbose: bool = True) -> typing.Optional[list]:
  cmds = get_tool_runtime_param(tool,cmd,verbose,topology)
  if cmds is None:
    return None
  
  return cmds if isinstance(cmds,list) else [ cmds ]

"""
Check if the current topology uses docker in any way: does it have clab as primary or secondary provider?
"""
def docker_is_used(topology: Box) -> bool:
  if topology.provider == 'clab':
    return True

  return 'clab' in topology[topology.provider].providers

#
# Get local IP address, either the endpoint of the SSH connection or loopback
#
def get_local_addr() -> str:
  ssh_connection = os.environ.get("SSH_CONNECTION")
  if ssh_connection:
    ssh_list = ssh_connection.split(" ")
    if len(ssh_list) >= 4:
      return ssh_list[2]
    
  return "127.0.0.1"

#
# Execute external tool commands
#
def execute_tool_commands(cmds: list, topology: Box) -> typing.Optional[str]:
  topology.sys.docker_net = ""

  loc_addr = get_local_addr()
  topology.sys.ipaddr = loc_addr
  topology.sys.ipurl = f'[{loc_addr}]' if ':' in loc_addr else loc_addr

  if docker_is_used(topology):
    topology.sys.docker_net = f"--network={topology.addressing.mgmt.get('_network',None) or 'netlab_mgmt'}"

  output = ''
  for cmd in cmds:
    cmd = strings.eval_command_format(cmd,topology)
    status = run_command(
              cmd = [ 'bash', '-c', cmd + " 2>&1"],   # Redirect STDERR to STDOUT to collect it
              check_result=True,                      # I want to get the status
              ignore_errors=True,                     # ... returned but not reported
              return_stdout=True)                     # ... and we need STDOUT content to look for the warnings
    if is_dry_run():                                  # run_command printed the command in dry-run mode
      continue                                        # ... and there's no output to check
    if not isinstance(status,str):
      log.error(
        f'Failed to execute {cmd}',module='tools',
        category=log.ErrorAbort,
        skip_header=True,
        more_data=get_combined_output())
      return None
    else:
      output += status

  return output

#
# Get the "how to connect to the tool" message
#
def get_tool_message(tool: str, topology: Box) -> typing.Optional[str]:
  msg = get_tool_runtime_param(tool,'message',False,topology)
  if msg is None:
    return None

  return strings.eval_format(msg,topology)

#
# Keyboard interrupt handler
#
def interrupted(cmd: str, hint: str = 'interrupt') -> typing.NoReturn:
  print()
  msg = f'{cmd} command was interrupted'
  log.error(
    msg,
    category=log.ErrorAbort,
    module='cli',
    hint=hint,
    skip_header=True)
  topology = global_vars.get_topology()
  if topology is not None:
    lab_status_log(topology,msg)
  sys.exit(1)
