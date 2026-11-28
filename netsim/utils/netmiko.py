"""
netmiko utility functions

* Check whether we can use netmiko
* Prepare netmiko connection parameters from node/topology data
* Connect to a device via SSH
"""
import inspect
import logging
import os
import typing

from box import Box

from ..augment import devices as a_devices
from ..outputs import common as outputs_common
from . import log, templates

NETMIKO_IS_MISSING: bool = False
NETMIKO_LOAD_ERROR: str = ''

try:
  import netmiko as _netmiko  # type: ignore # Do not try to type-check netmiko if it's missing
except Exception as ex:
  NETMIKO_LOAD_ERROR = str(ex)
  NETMIKO_IS_MISSING = True

def check_netmiko(n_data: Box) -> bool:
  """
  Check is we have working netmiko module, generate error on first reference
  """
  global NETMIKO_IS_MISSING, NETMIKO_LOAD_ERROR

  if not NETMIKO_IS_MISSING:                      # Did we manage to load netmiko?
    return True                                   # ... cool, life is good

  if NETMIKO_LOAD_ERROR:                          # Did we already scream at the user?
    log.error(
      f'Cannot load netmiko library to configure {n_data.name}: {NETMIKO_LOAD_ERROR}',
      more_hints='use "pip3 install netmiko" or equivalent to install it',
      category=log.FatalError,
      module='netmiko',
      doc_url='netlab/install/#netlab-install')
    NETMIKO_LOAD_ERROR = ''

  return False

NETMIKO_GROUP_VARS: dict = {
  'ansible_user': 'username',
  'ansible_ssh_pass': '*password',
  'ansible_become_password': '*secret'
}

NETMIKO_PARAM_FEATURES: list = ['device_type']

def prepare_params(n_data: Box, topology: Box, quiet: bool = False) -> typing.Optional[dict]:
  """
  Prepare netmiko connection parameters
  """
  global NETMIKO_GROUP_VARS, NETMIKO_PARAM_FEATURES

  config_err_list = []                            # Accumulated list of errors
  netmiko_params:dict = {}                        # Netmiko connection parameters

  defaults = topology.defaults
  features = a_devices.get_device_features(n_data,defaults).netmiko
  for kw in NETMIKO_PARAM_FEATURES:
    if kw not in features:
      config_err_list.append(f'Netmiko feature {kw} is not defined')
    else:
      netmiko_params[kw] = features[kw]

  for gv,np in NETMIKO_GROUP_VARS.items():        # Translate netsim parameters into netmiko parameters
    gv_value = a_devices.get_node_group_var(n_data,gv,defaults)
    if gv_value is not None:                      # We got a value, but be careful: the target could be optional (marked with '*')
      netmiko_params[np.replace('*','')] = gv_value
    elif '*' not in np:                           # Are we missing a value for a non-optional target?
      config_err_list.append(f'{gv} node/group variable is not set')

  host = outputs_common.adjust_inventory_host(n_data,defaults,group_vars=True)
  key_file = host.get('ansible_ssh_private_key_file',None)
  if key_file:                                    # Key file could be a Jinja2 template (example: Vagrant boxes)
    host.inventory_hostname = n_data.name         # template_vars=True would modify node data
    key_file = templates.render_template(host,j2_text=key_file)
    if os.path.isfile(key_file):                  # paramiko crashes on a missing key file, so we skip it
      netmiko_params['use_keys'] = True
      netmiko_params['key_file'] = key_file

  if 'password' not in netmiko_params and 'key_file' not in netmiko_params:
    config_err_list.append(
      'ansible_ssh_pass node/group variable is not set' +
      (f' and SSH key file {key_file} does not exist' if key_file else ''))

  netmiko_host = n_data.mgmt.get('ipv4',None) or n_data.mgmt.get('ipv6',None)
  if not netmiko_host:                            # Finally, try to add management IP address
    config_err_list.append('Cannot use netmiko with devices that have no management IP addresses')
  else:
    netmiko_params['host'] = netmiko_host

  if config_err_list:                             # Any errors so far?
    if not quiet:
      log.error(
        f'Cannot use netmiko to configure {n_data.name} (device {n_data.device})',
        more_hints=config_err_list,
        category=log.MissingValue,
        module='netmiko')
    return None

  # Cool, we're good to go. Just the final detail: add session log file
  #
  netmiko_params['session_log'] = f'node_files/{n_data.name}/netmiko.log'
  if log.debug_active('netmiko'):
    print(f'Netmiko params for {n_data.name}: {netmiko_params}')
  return netmiko_params

def set_param_timeout(params: dict, timeout: int) -> None:
  """
  Sets all known netmiko timeouts in the netmiko parameters dictionary
  """
  for kw in ('conn_timeout','banner_timeout','auth_timeout','read_timeout_override'):
    params[kw] = timeout

PARAMIKO_LOGGER: typing.Optional[logging.Logger] = None

def connect(
      n_data: Box,
      netmiko_params: dict,
      quiet: bool = False,
      enable: bool = True) -> 'typing.Optional[_netmiko.BaseConnection]':
  """
  Use netmiko to open a SSH session to a lab device
  """

  # Create a null paramiko logger to hide Paramiko tracebacks that are handled as Netmiko
  # exceptions anyway. See https://github.com/ktbyers/netmiko/issues/2615 for details
  #
  global PARAMIKO_LOGGER
  if not log.VERBOSE and not PARAMIKO_LOGGER:
    PARAMIKO_LOGGER = logging.getLogger("paramiko")
    PARAMIKO_LOGGER.addHandler(logging.NullHandler())

  try:
    net_connect = _netmiko.ConnectHandler(**netmiko_params)
    if log.VERBOSE:
      log.info(f'Connected to {n_data.name}',module='netmiko')
    if enable:
      net_connect.enable()
  except Exception as ex:
    err = str(ex).strip("\n")
    if not quiet:
      log.error(
        f'netmiko cannot connect to {n_data.name}',
        more_data=[ err ],
        category=log.FatalError,
        module='netmiko')
    return None

  return net_connect

def has_commit(conn: '_netmiko.BaseConnection') -> bool:
  """
  Does the netmiko connection support commit() call?
  """
  if NETMIKO_IS_MISSING:
    return False

  return inspect.getattr_static(conn,'commit') is not _netmiko.BaseConnection.commit

def scp(conn: '_netmiko.BaseConnection', n_name: str, src: str, dst: str) -> bool:
  """
  Use SCP to copy a file to a lab device. The SCP connection is a separate channel
  established off an existing netmiko connection.
  """
  import scp  # type: ignore
  if log.VERBOSE:
    print(f"netmiko SCP: {src} -> {n_name}:{dst}")
  try:
    if not conn.remote_conn_pre:
      raise Exception("netmiko connection data is missing")
    scp_conn = scp.SCPClient(conn.remote_conn_pre.get_transport())
    with scp_conn:
      scp_conn.put(src,dst)
    return True
  except Exception as ex:
    log.error(
      f'SCP error copying {src} to {n_name}:{dst}',
      more_data=str(ex),module='netmiko',skip_header=True,category=log.ErrorAbort)

  return False

def file_transfer(conn: '_netmiko.BaseConnection', n_name: str, src: str, dst: str) -> bool:
  """
  Use netmiko file_transfer function to copy a file to a lab device
  """
  if log.VERBOSE:
    print(f"netmiko file_transfer: {src} -> {n_name}:{dst}")
  if ':' in dst:
    (file_system,dst) = dst.split(':',1)
    file_system += ':'
  else:
    file_system = None
  try:
    status = _netmiko.file_transfer(
                ssh_conn = conn,
                source_file=src,
                dest_file=dst,
                file_system=file_system,
                overwrite_file=True)
    return status['file_exists'] or status['file_transferred']
  except Exception as ex:
    log.error(
      f'file_transfer error copying {src} to {n_name}:{dst}',
      more_data=str(ex),module='netmiko',skip_header=True,category=log.ErrorAbort)

  return False

def execute(
      conn: '_netmiko.BaseConnection',
      n_name: str,
      cmd: str,
      quiet: bool = False,
      get_pty: bool = False,
      timeout: typing.Optional[float] = None) -> typing.Optional[typing.Tuple]:
  """
  Executes a single command over a new SSH (RCE) channel. Returns (stdout,stderr,rc)
  after successful command execution and None after a netmiko error or timeout.

  Use get_pty to execute the command in a PTY (stderr is merged into stdout)
  """
  if not conn.remote_conn_pre:
    raise Exception("netmiko connection data is missing")
  try:
    stdin, stdout, stderr = conn.remote_conn_pre.exec_command(cmd,get_pty=get_pty,timeout=timeout)
  except Exception as ex:
    if not quiet:
      log.error(
        f'Cannot execute a SSH command on {n_name}',
        module='netmiko',
        skip_header=True,
        more_data=str(ex))
    return None

  try:
    output = stdout.read().decode()
    errors = stderr.read().decode()
    rc = stdout.channel.recv_exit_status()
    return (output, errors, rc)
  except TimeoutError:
    if not quiet:
      log.error(
        f'SSH command on {n_name} timed out after {timeout} seconds',
        module='netmiko',
        skip_header=True)
    return None
  except Exception as ex:
    if not quiet:
      log.error(
        f'Cannot fetch results of a SSH command on {n_name}',
        module='netmiko',
        skip_header=True,
        more_data=str(ex))
    return None
  finally:
    stdout.channel.close()
    stdin.close()
    stdout.close()
    stderr.close()

def command(
      conn: '_netmiko.BaseConnection',
      n_name: str,
      cmd: str,
      quiet: bool = False,
      timeout: typing.Optional[float] = None) -> typing.Optional[typing.Tuple]:
  """
  Executes a shell command over the interactive netmiko session. Returns (output,'',rc)
  after successful command execution (stderr is merged into output) and None after a
  netmiko error. Use on Linux-like devices that do not support RCE channels or when you
  need the interactive session context (for example, a root shell)
  """
  # ChatGPT-inspired hack. Ugly, but it works
  #
  cmd_marker = "__NETMIKO_RC:"                                # Use a marker to get back the return code
  try:
    output = str(conn.send_command(
                   f'{cmd}; rc=$?; echo {cmd_marker}$rc',
                   read_timeout=timeout or 10.0))             # 10 seconds is the netmiko default
  except Exception as ex:
    if not quiet:
      log.error(
        f'Cannot execute a command on {n_name}',
        module='netmiko',
        skip_header=True,
        more_data=str(ex))
    return None

  if cmd_marker not in output:
    if not quiet:
      log.error(
        f'Cannot get the return code of a command executed on {n_name}',
        more_data=output,
        module='netmiko',
        skip_header=True)
    return None

  (result,rc) = output.rsplit(cmd_marker,1)                   # Get the command printout and the exit code
  rc = rc.split('\n')[0].strip()                              # Extract the return code from the clutter
  return (result, '', int(rc) if rc.isdigit() else -1)
