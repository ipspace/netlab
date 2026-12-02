import pathlib
import sys
import types

import pytest
from box import Box

from netsim import augment
from netsim.providers import get_provider_module
from netsim.providers.clab import Containerlab
from netsim.utils import log, templates
from netsim.utils import read as _read

TOPOLOGY = pathlib.Path(__file__).parents[1] / 'input' / 'provider-parent.yml'

class Kube(Containerlab):
  pass

@pytest.fixture
def topology(monkeypatch: pytest.MonkeyPatch) -> Box:
  # The child provider module subclasses the containerlab provider class it imports
  kube = types.ModuleType('netsim.providers.kube')
  Kube.__module__ = kube.__name__
  setattr(kube,'Containerlab',Containerlab)
  setattr(kube,'Kube',Kube)
  monkeypatch.setitem(sys.modules,kube.__name__,kube)

  log.init_log_system(header=False)
  topology = _read.load(str(TOPOLOGY),relative_topo_name=True,user_defaults=[])
  topology.defaults.netmiko.installed = True
  augment.main.transform(topology)
  augment.config.make_paths_absolute(topology.defaults.paths)
  return topology

def test_child_provider_class(topology: Box) -> None:
  assert type(get_provider_module(topology,'kube')) is Kube

def test_child_provider_node_data(topology: Box) -> None:
  r2 = topology.nodes.r2
  assert 'clab' not in r2
  assert { 'source': 'hosts', 'target': '/etc/hosts' } in r2.kube.config_templates
  assert { 'source': 'node_files/r2/hosts', 'target': '/etc/hosts' } in r2.kube.binds
  assert r2.kube.exec == [ 'sleep 1' ]

def test_child_provider_templates(topology: Box) -> None:
  p_module = get_provider_module(topology,'kube')
  t_path = p_module.get_full_template_path(topology)
  assert [ pathlib.Path(p).name for p in t_path ] == [ 'kube', 'clab' ]

  hosts = templates.find_provider_template(topology.nodes.r2,'hosts',topology,provider_path=t_path)
  assert hosts and pathlib.Path(hosts).parts[-3:] == ('clab','frr','hosts.j2')

  search_path = [ pathlib.Path(p).name for p in p_module.get_template_search_path(topology) ]
  assert search_path.index('kube') < search_path.index('clab')
