#
# Juniper cSRX quirks
#
from box import Box

from ..augment import devices
from ..utils import log
from . import _Quirks


def csrx_port_num(node: Box, topology: Box) -> None:
  if_count = len(node.get('interfaces', []))
  provider = devices.get_provider(node,topology.defaults)
  node[provider].env.CSRX_PORT_NUM = if_count + 1 # +1 for the management interface
  if if_count > 16:
    log.error(
      f'cSRX supports a maximum of 16 interfaces. Node {node.name} has {if_count} interfaces.',
      category=log.IncorrectValue,
      module=node.device,
      doc_url='caveats/#caveats-csrx')

class CSRX(_Quirks):

  @classmethod
  def device_quirks(self, node: Box, topology: Box) -> None:
    csrx_port_num(node,topology)
