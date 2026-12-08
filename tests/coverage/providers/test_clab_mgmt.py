import pathlib

import netaddr
import pytest
import yaml

from netsim import augment
from netsim.providers import get_provider_module
from netsim.utils import log
from netsim.utils import read as _read

TOPOLOGY = pathlib.Path(__file__).parents[1] / 'input' / 'frr-clab-daemons.yml'

def test_clab_mgmt_ipv6_subnet(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
  monkeypatch.chdir(tmp_path)                       # The provider writes the node files into the current directory
  log.init_log_system(header=False)
  topology = _read.load(str(TOPOLOGY),relative_topo_name=True,user_defaults=[])
  augment.main.transform(topology)
  get_provider_module(topology,'clab').create(topology,'clab.yml')

  clab = yaml.safe_load((tmp_path / 'clab.yml').read_text())
  assert clab['mgmt']['ipv6-subnet'] == '2001:db8:cafe::/64'
  for name,node in clab['topology']['nodes'].items():
    assert netaddr.IPAddress(node['mgmt-ipv6']) in netaddr.IPNetwork(clab['mgmt']['ipv6-subnet']), name
