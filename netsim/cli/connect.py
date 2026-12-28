#
# netlab connect command
#
# Connect to a lab device using SSH or Docker
#
import argparse
import sys
import typing
from enum import IntEnum

from ..augment import devices as a_devices
from ..data.global_vars import get_topology
from .external_commands import get_combined_output, run_command


class LogLevel(IntEnum):
  NONE = 0
  INFO = 1
  ARGS = 2
  DRY_RUN = 3

from box import Box

from .. import providers
from ..outputs import common as outputs_common
from ..utils import log, ssh, strings, templates
from . import error_and_exit, external_commands, load_snapshot, parser_add_verbose, parser_lab_location, set_dry_run


#
# CLI parser for 'netlab initial' command
#
def connect_parse(args: typing.List[str]) -> typing.Tuple[argparse.Namespace, typing.List[str]]:
  parser = argparse.ArgumentParser(
    prog="netlab connect",
    description='Connect to a network device or an external tool',
    epilog='The rest of the arguments are passed to SSH or docker exec command')
  parser_add_verbose(parser)
  parser.add_argument(
    '--dry-run',
    dest='dry_run',
    action='store_true',
    help='Print the commands that would be executed, but do not execute them')
  parser.add_argument(
    dest='host', action='store',
    help='Device or tool to connect to')
  parser.add_argument(
    '-s','--show',
    dest='show',
    action='store',
    nargs='+',
    help='Show command to execute on the device')
  parser_lab_location(parser,instance=True,action='connect to')

  return parser.parse_known_args(args)

def container_connect(
      data: Box,
      node: Box,
      topology: Box,
      p_args: argparse.Namespace,
      rest: typing.List[str],
      log_level: LogLevel = LogLevel.INFO) -> typing.Union[bool,int,str]:
  host = data.ansible_host or data.host
  need_output = 'output' in p_args and p_args.output
  stdout_only = 'stdout' in p_args and p_args.stdout
  shell = data.get('docker_shell','bash' if rest else 'bash -il')
  if not isinstance(shell,list):
    shell = str(shell).split(' ')

  cmd = list(shell) + ([ '-c',' '.join(rest) ] if rest else [])
  interactive = sys.__stdin__ is not None and sys.__stdin__.isatty() and not need_output
  c_args = providers.execute_node('exec_command',node,topology,cmd=cmd,interactive=interactive,container=host)

  if log_level == LogLevel.DRY_RUN:
    print(f"DRY RUN: {c_args}")
    return True

  if log_level == LogLevel.ARGS:
    print(f"Executing: {c_args}")
  elif log_level == LogLevel.NONE:
    pass
  elif rest:
    sys.stderr.write(f"Connecting to container {host}, executing {' '.join(rest)}\n")
  else:
    sys.stderr.write(f"Connecting to container {host}, starting bash\n")
  sys.stdout.flush()
  sys.stderr.flush()

  timeout = p_args.timeout if 'timeout' in p_args else None
  status = run_command(c_args,check_result=need_output,return_stdout=need_output,ignore_errors=True,timeout=timeout)
  if not need_output or status is False:
    return status
  return get_combined_output(stdout_only)

def ssh_command(
      data: Box,
      p_args: argparse.Namespace,
      rest: typing.List[str],
      log_level: LogLevel = LogLevel.INFO) -> typing.Union[bool,int,str]:
  """
  Runs "ssh" to execute a single command or connect to a lab device
  """
  host = data.ansible_host or data.host
  need_output = 'output' in p_args and p_args.output
  stdout_only = 'stdout' in p_args and p_args.stdout
  clean = log_level == LogLevel.NONE or need_output
  ssh_log_level = 'ERROR' if log.VERBOSE < 2 or clean else 'INFO'
  c_args = ['ssh','-o','UserKnownHostsFile=/dev/null','-o','StrictHostKeyChecking=no','-o',f'LogLevel={ssh_log_level}']
  if log.VERBOSE >= 2 and not clean:
    c_args.append('-' + 'v' * log.VERBOSE)

  if data.netlab_ssh_args:
    c_args.extend(data.netlab_ssh_args.split(' '))

  timeout = p_args.timeout if 'timeout' in p_args else None
  if timeout:                                               # Limit the SSH connection setup time as well
    c_args.extend(['-o',f'ConnectTimeout={max(1,int(timeout))}'])

  if data.ansible_ssh_pass:
    c_args = ['sshpass','-p',data.ansible_ssh_pass ] + c_args

  if data.ansible_ssh_private_key_file:
    data.inventory_hostname = data.host
    c_args.extend(['-i', templates.render_template(data,j2_text=data.ansible_ssh_private_key_file)])

  if data.ansible_port:
    c_args.extend(['-p',str(data.ansible_port)])

  if data.ansible_user:
    c_args.extend([data.ansible_user+"@"+host])
  else:
    c_args.extend([host])

  c_args.extend(rest)
  if log_level == LogLevel.DRY_RUN:
    print(f"DRY RUN: {c_args}")
    return True

  if data.ansible_ssh_pass:
    ssh.check_sshpass(f'netlab connect needs "sshpass" to connect to {host} with a password')

  if log_level != LogLevel.NONE:
    exec_args = ', executing ' + ' '.join(rest) if rest else ''
    sys.stderr.write(f"Connecting to {host} using SSH port {data.ansible_port or 22}{exec_args}\n")

  if p_args.verbose >= 2:
    sys.stderr.write(f'Executing: {" ".join(c_args)}\n')

  sys.stderr.flush()
  status = run_command(c_args,check_result=need_output,return_stdout=need_output,ignore_errors=True,timeout=timeout)
  if not need_output or status is False:
    return status
  return get_combined_output(stdout_only)

def ssh_netmiko(
      data: Box,
      p_args: argparse.Namespace,
      rest: typing.List[str],
      log_level: LogLevel,
      features: Box,
      topology: Box) -> typing.Union[bool,int,str]:

  from ..utils import netmiko
  timeout = p_args.timeout if 'timeout' in p_args else None
  quiet = log_level < LogLevel.INFO
  nm_args = netmiko.prepare_params(data,topology,quiet)
  if not nm_args:
    return False

  if timeout:
    netmiko.set_param_timeout(nm_args,timeout)

  cmd = ' '.join(rest)
  need_output = 'output' in p_args and p_args.output
  stdout_only = 'stdout' in p_args and p_args.stdout

  if log_level == LogLevel.DRY_RUN:
    print(f"DRY RUN: netmiko would execute {cmd}")
    return True

  if log.debug_active('netmiko'):
    print(f'Netmiko arguments: {nm_args}')

  if not quiet:
    exec_args = f', executing {cmd}'
    sys.stderr.write(f"Connecting to {nm_args['host']} using SSH port {data.ansible_port or 22}{exec_args}\n")
  conn = netmiko.connect(data,nm_args,quiet,enable=False)
  if not conn:
    return False

  try:
    if features.get('netmiko.execute') == 'rce':
      result = netmiko.execute(conn,data.name,cmd,quiet)
      if result:
        (stdout,stderr,rc) = result
        output = (stderr.strip() + "\n" if stderr else "") + stdout.strip()
        if need_output:
          return False if rc else stdout.strip() if stdout_only else output
        print(output)
        if log.VERBOSE and rc:
          log.info(f'Command returned error code {rc}')
        return rc or True
    else:
      cmd_result = conn.send_command(cmd)
      if isinstance(cmd_result,list):
        cmd_result = "\n".join(str(line) for line in cmd_result)
      if not isinstance(cmd_result,str):
        if not quiet:
          log.error(
            f'Unexpected netmiko result type {type(cmd_result).__name__} for "{cmd}" on {data.name}',
            module='netmiko')
        return False
      if need_output:
        return cmd_result
      else:
        print(cmd_result)
        return True
  except Exception as ex:
    if not quiet:
      log.error(f'Cannot execute command on {data.name}',module='netmiko',more_data=str(ex))
    return False
  finally:
    conn.disconnect()

  return False

def ssh_connect(
      data: Box,
      p_args: argparse.Namespace,
      rest: typing.List[str],
      log_level: LogLevel = LogLevel.INFO) -> typing.Union[bool,int,str]:
  """
  Connect to a lab device via SSH. Can use SSH command or netmiko
  """
  topology = get_topology()
  if topology is not None and rest:
    n_data = data + { 'name': data.host }
    features = a_devices.get_device_features(n_data,topology.defaults)
    if features.get('netmiko',False) is not False:
      from ..utils import netmiko
      if not netmiko.NETMIKO_IS_MISSING:
        return ssh_netmiko(n_data,p_args,rest,log_level,features,topology)

  return ssh_command(data,p_args,rest,log_level)

def quote_list(args: list) -> list:
  return [ f'"{arg}"' if " " in arg else arg for arg in args ]

def create_show_command(host: Box, rest: list) -> list:
  got_args = False
  show_cmd = []
  for arg in host.netlab_show_command:
    if '$@' in arg:
      show_cmd.append(arg.replace('$@',' '.join(rest)))
      got_args = True
    else:
      show_cmd.append(arg)

  if not got_args:
    show_cmd.extend(rest)

  return show_cmd

def create_command_list(host: Box, args: argparse.Namespace, rest: list) -> list:
  if rest and args.show:
    log.fatal(
      'Cannot run a command and a show command at the same time',
      more_hints='Make --show the first argument after the node name',
      doc_url='netlab/connect/#netlab-connect-show')

  if args.show:
    show_cmd = create_show_command(host,args.show)
    if host.netlab_show_command:
      return quote_list(show_cmd)
    else:
      return [ 'show' ] + args.show
  else:
    return rest

def connect_to_node(      
      node: str, 
      args: argparse.Namespace,
      rest: list,
      topology: Box,
      log_level: LogLevel = LogLevel.INFO) -> typing.Union[bool,int,str]:

  node_data = topology.nodes[node]
  host_data = outputs_common.adjust_inventory_host(
                node=node_data,
                defaults=topology.defaults,
                group_vars=True)
  host_data.host = node
  host_data.device = node_data.device
  connection = host_data.get('netlab_console_connection',None) or host_data.get('ansible_connection',None) or 'ssh'

  rest = create_command_list(host_data,args,rest)

  if connection == 'docker':
    return container_connect(host_data,node_data,topology,args,rest,log_level)
  elif connection in ['paramiko','ssh','network_cli','netconf','httpapi']:
    if connection in ['netconf','httpapi']:
      print(f"Using SSH to connect to a device configured with {connection} connection")
    return ssh_connect(host_data,args,rest,log_level)
  else:
    log.fatal(
      f'Unknown connection method {connection} for host {node}',
      module='connect',
      doc_url='netlab/connect/#netlab-connect')

def connect_to_tool(
      tool: str,
      rest: typing.Union[str,list],
      topology: Box,
      log_level: LogLevel = LogLevel.INFO,
      need_output: bool = False) -> typing.Optional[typing.Union[bool,int,str]]:

  cmds = external_commands.get_tool_command(tool,'connect',topology,verbose=False)

  loc_addr = external_commands.get_local_addr()
  topology.sys.ipaddr = loc_addr
  topology.sys.ipurl = f'[{loc_addr}]' if ':' in loc_addr else loc_addr

  if cmds is None:
    msg = external_commands.get_tool_message(tool,topology)
    if not msg:
      log.fatal(
        f'Cannot connect to {tool}: the tool has no "connect" command',
        module='connect',
        doc_url='dev/extools/#dev-extools-commands')
    else:
      print(msg)
    return None

  for cmd in cmds:
    cmd = strings.eval_command_format(cmd,topology)
    rest_cmd = ' '.join(rest) if isinstance(rest,list) else rest
    if rest_cmd:
      rest_cmd = ' '+rest_cmd
    exec_arg = [ 'bash', '-c', cmd+rest_cmd ]
    if log_level == LogLevel.DRY_RUN:
      print(f"DRY RUN: {cmd}")
      continue
    if log_level == LogLevel.ARGS:
      print(f"Executing: {exec_arg}")
    elif log_level == LogLevel.INFO:
      print(f"Connecting to {tool}...")

  return run_command(exec_arg,check_result=need_output,return_stdout=need_output,ignore_errors=True)

def get_log_level(args: argparse.Namespace) -> LogLevel:
  if args.dry_run:
    return LogLevel.DRY_RUN
  elif args.quiet:
    return LogLevel.NONE
  elif args.verbose:
    return LogLevel.ARGS
  else:
    return LogLevel.INFO

def run(cli_args: typing.List[str]) -> None:
  (args,rest) = connect_parse(cli_args)
  log.set_logging_flags(args)
  log_level = get_log_level(args)
  set_dry_run(args)

  rest = quote_list(rest)     # Quote arguments with whitespaces
  topology = load_snapshot(args)
  host = args.host

  try:
    if host in topology.nodes:
      if topology.nodes[host].get('unmanaged',False):
        error_and_exit(
          f'"netlab connect" command cannot be used to connect to unmanaged node {args.host}',
          doc_url='example/external/#external-unmanaged-caveats')
      connect_to_node(node=host,args=args,rest=rest,topology=topology,log_level=log_level)
    elif host in topology.tools:
      connect_to_tool(host,rest,topology,log_level)
    else:
      log.fatal(f'Unknown host or external tool {host}',doc_url='netlab/connect/#netlab-connect')
  except KeyboardInterrupt:
    print("")
    log.fatal('User interrupted the session')
