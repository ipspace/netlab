import pathlib

import pytest
import yaml
from box import Box

from netsim import augment
from netsim.providers import get_provider_module
from netsim.providers.c9s import kubernetes_name
from netsim.utils import log, templates
from netsim.utils import read as _read

TOPOLOGY = pathlib.Path(__file__).parents[2] / 'topology' / 'input' / 'c9s-provider.yml'

@pytest.fixture
def topology() -> Box:
  log.init_log_system(header=False)
  topology = _read.load(str(TOPOLOGY),relative_topo_name=True,user_defaults=[])
  augment.main.transform(topology)
  augment.config.make_paths_absolute(topology.defaults.paths)
  return topology

def test_c9s_topology_file(topology: Box, tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
  assert topology.groups
  topology.defaults.providers.clab.batch_size = 1   # The c9s provider must not create the containerlab batches

  monkeypatch.chdir(tmp_path)                       # The provider creates the node files in the current directory
  get_provider_module(topology,'c9s').create(topology,'clab.yml')
  c_nodes = yaml.safe_load((tmp_path / 'clab.yml').read_text())['topology']['nodes']
  assert not [ n_name for n_name,n_data in c_nodes.items() if 'group' in n_data or 'stages' in n_data ]
  assert c_nodes['h1']['restart-policy'] == 'always'
  assert c_nodes['h2']['restart-policy'] == 'unless-stopped'
  assert not [ b for n_data in c_nodes.values() for b in n_data.get('binds',[]) if b.endswith(':/etc/hosts') ]

def test_c9s_config_templates(topology: Box, tmp_path: pathlib.Path) -> None:
  h1 = topology.nodes.h1
  p_path = get_provider_module(topology,'c9s').get_full_template_path(topology)
  for module in ('initial','routing'):              # The Linux container templates, not the VM templates
    t_path = templates.find_provider_template(h1,module,topology,provider_path=p_path)
    assert t_path and pathlib.Path(t_path).parts[-2:] == (module,'linux-clab.j2')

  (tmp_path / 'initial').mkdir()                    # A c9s template replaces the clab template
  (tmp_path / 'initial' / 'linux-c9s.j2').write_text('#!/bin/sh\n')
  topology.defaults.paths.templates.dirs = [ str(tmp_path) ] + topology.defaults.paths.templates.dirs
  t_path = templates.find_provider_template(h1,'initial',topology,provider_path=p_path)
  assert t_path == str(tmp_path / 'initial' / 'linux-c9s.j2')

def test_c9s_kubernetes_names() -> None:
  names = [ 'R_1', 'a__b', '_r2', 'r1_', '_1r', 'Lab-X' ]
  assert [ kubernetes_name(n) for n in names ] == [ 'r-1', 'a-b', 'r2', 'r1', 'clab-1r', 'lab-x' ]
