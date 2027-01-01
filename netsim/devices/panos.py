#
# Palo Alto PAN-OS quirks
#
import re

from box import Box

from ..utils import log
from . import _Quirks


def enable_advanced_routing(node: Box, topology: Box) -> None:
  """
  PAN-OS activates Advanced Routing at boot time, so it cannot be enabled in the device
  configuration. Ask the vrnetlab container to do it before starting the VM.
  """
  if not node.get('panos.advanced_routing',False):
    return

  # Enabling Advanced Routing at boot time needs the VM-Series plugin 4.0 (PAN-OS 11.0)
  version = re.search(r':(\d+)\.\d+',node.box)
  if version and int(version.group(1)) < 11:
    log.error(
      f'panos.advanced_routing requires PAN-OS 11.0 or later (node {node.name} uses {node.box})',
      category=log.IncorrectValue,
      module='panos',
      doc_url='caveats/#caveats-panos')
    return

  node.clab.env.ADVANCED_ROUTING = "true"

class PANOS(_Quirks):

  @classmethod
  def device_quirks(self, node: Box, topology: Box) -> None:
    enable_advanced_routing(node,topology)
