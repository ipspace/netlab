import os

from ..cli import external_commands
from . import log

"""
Per-port forwarding mask: STP, LACP, 802.1X, and LLDP (the same mask containerlab 0.84 sets
on the ports it attaches to a bridge). The kernel accepts the STP and LACP bits only on bridge
ports, not on the bridge itself (it rejects only the MAC Pause bit on bridge ports)
"""
PORT_FWD_MASK: int = 0x400d

"""
The shell scripts get the bridge name as their first argument ($1), so the shell never
parses it as part of the script
"""
BRIDGE_FWD_SCRIPT: str = 'echo 65528 >"/sys/class/net/$1/bridge/group_fwd_mask"'
PORT_FWD_SCRIPT: str = \
  'for m in "/sys/class/net/$1/brif/"*/group_fwd_mask; do ' + \
  f'[ -e "$m" ] || continue; echo {PORT_FWD_MASK:#x} >"$m" || exit 1; done'

"""
configure_bridge_forwarding - Enables LLDP (and some other L2 protocols) forwarding on the given Linux bridge

Note that STP or LACP forwarding cannot be enabled this way (in regular Linux kernels).
Use configure_port_forwarding to enable them on the bridge ports.
See https://interestingtraffic.nl/2017/11/21/an-oddly-specific-post-about-group_fwd_mask/ for details
"""
def configure_bridge_forwarding(brname: str) -> bool:
  status = external_commands.run_command(
      ['sudo','sh','-c',BRIDGE_FWD_SCRIPT,'sh',brname],
      check_result=True,
      return_stdout=True)
  if status is False:
    return False
  log.print_verbose( f"Enable LLDP forwarding on Linux bridge '{brname}': {status}" )
  return True

"""
configure_port_forwarding - Enables LACP (and STP) forwarding on all ports of the given Linux bridge

The bridge uses the forwarding mask of the port on which a frame is received, so the mask has to be
set on every port attached to the bridge. Ports attached to the bridge later (for example, after a VM
restart) do not get the mask.
"""
def configure_port_forwarding(brname: str) -> bool:
  status = external_commands.run_command(
      ['sudo','sh','-c',PORT_FWD_SCRIPT,'sh',brname],
      check_result=True,
      return_stdout=True)
  if status is False:
    return False
  log.print_verbose( f"Enable LACP forwarding on the ports of Linux bridge '{brname}': {status}" )
  return True

"""
bridge_exists - Checks whether a Linux bridge with the given name exists

The kernel creates the 'bridge' sysfs directory only for bridge interfaces
"""
def bridge_exists(brname: str) -> bool:
  return os.path.isdir(f'/sys/class/net/{brname}/bridge')
