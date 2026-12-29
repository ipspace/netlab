#
# Device feature cache: shared read-only results, invalidation around plugin hooks, node _features
#
import pathlib
import types

import pytest
from box import Box

from netsim import augment
from netsim.augment import devices, plugin
from netsim.utils import log
from netsim.utils import read as _read

TOPOLOGY = """
provider: clab
defaults.device: frr
nodes: [ r1, r2 ]
links: [ r1-r2 ]
"""

@pytest.fixture
def topology(tmp_path: pathlib.Path) -> Box:
  topo_file = tmp_path / 'topology.yml'
  topo_file.write_text(TOPOLOGY)
  log.init_log_system(header=False)
  topology = _read.load(str(topo_file),user_defaults=[])
  topology.defaults.netmiko.installed = True
  augment.main.transform(topology)
  return topology

def test_cached_features_are_shared(topology: Box) -> None:
  r1, r2 = topology.nodes.r1, topology.nodes.r2
  f1 = devices.get_device_features(r1,topology.defaults)
  assert f1 is devices.get_device_features(r2,topology.defaults)

  assert not f1.no_such_module.no_such_flag                 # Reading a missing key returns an empty value...
  assert 'no_such_module' not in f1                         # ... but does not add the key to the shared features

def test_plugin_hook_invalidates_cache(topology: Box) -> None:
  r1 = topology.nodes.r1
  assert 'test_flag' not in devices.get_device_features(r1,topology.defaults)

  def change_features(topo: Box) -> None:                   # Plugin hook that modifies device features
    topo.defaults.devices.frr.features.test_flag = True

  fake_plugin = types.SimpleNamespace(post_transform=change_features)
  plugin.execute_plugin_hook('post_transform',fake_plugin,topology)
  assert devices.get_device_features(r1,topology.defaults).test_flag is True

def test_node_features_are_merged(topology: Box) -> None:
  r1, r2 = topology.nodes.r1, topology.nodes.r2
  r1._features.test_node_flag = True
  f1 = devices.get_device_features(r1,topology.defaults)
  assert f1.test_node_flag is True
  assert 'test_node_flag' not in devices.get_device_features(r2,topology.defaults)
