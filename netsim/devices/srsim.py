#
# Nokia SR SIM quirks
#
from box import Box

from . import _Quirks, need_ansible_collection


class SRSIM(_Quirks):

  @classmethod
  def device_quirks(self, node: Box, topology: Box) -> None:
    from .sros import SROS
    return SROS.device_quirks(node,topology)

  def check_config_sw(self, node: Box, topology: Box) -> None:
    need_ansible_collection(
      node,'nokia.openconfig',version='2.0.2',install='netlab install grpc',doc_url='caveats/#caveats-sros')
