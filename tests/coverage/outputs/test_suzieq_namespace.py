#
# Test the tools.suzieq.namespace parameter
#

import pathlib

import pytest
import yaml

from netsim import augment
from netsim.outputs import _TopologyOutput
from netsim.utils import log
from netsim.utils import read as _read

TOPOLOGY = """
provider: clab
defaults.device: eos
nodes: [ r1 ]
tools:
  suzieq:
"""

@pytest.mark.parametrize('params,namespace',[
  ('','netlab_ssh'),
  ('    namespace: mylab\n','mylab')])
def test_suzieq_namespace(
      params: str,
      namespace: str,
      tmp_path: pathlib.Path,
      monkeypatch: pytest.MonkeyPatch) -> None:
  monkeypatch.chdir(tmp_path)
  topo_file = tmp_path / 'topology.yml'
  topo_file.write_text(TOPOLOGY + params)

  log.init_log_system(header=False)
  topology = _read.load(str(topo_file),user_defaults=[])
  topology.defaults.netmiko.installed = True
  augment.main.transform(topology)
  _TopologyOutput.load('tools',topology.defaults.outputs.tools).write(topology)

  inventory = yaml.safe_load((tmp_path / 'suzieq' / 'suzieq-inventory.yml').read_text())
  assert [ ns['name'] for ns in inventory['namespaces'] ] == [ namespace ]
  assert inventory['namespaces'][0]['source'] == inventory['sources'][0]['name']
