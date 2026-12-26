import json
import os
import pathlib
import subprocess

import pytest
import yaml
from box import Box

from netsim import augment
from netsim.cli import external_commands
from netsim.providers import get_provider_module
from netsim.providers.c9s import kubernetes_name
from netsim.providers.clab import labops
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
  topology.defaults.providers.clab.batch_size = 1   # The c9s provider must not create the containerlab batches

  monkeypatch.chdir(tmp_path)                       # The provider creates the node files in the current directory
  get_provider_module(topology,'c9s').create(topology,'clab.yml')
  c_nodes = yaml.safe_load((tmp_path / 'clab.yml').read_text())['topology']['nodes']
  assert not [ n_name for n_name,n_data in c_nodes.items() if 'stages' in n_data ]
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

# 'netlab up' and 'netlab down' must not replace or remove a lab with the same name another user
# started from another directory
#
def test_c9s_lab_owner(
      topology: Box, tmp_path: pathlib.Path,
      monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
  monkeypatch.chdir(tmp_path)
  monkeypatch.setenv('CLAB_RUNTIME','docker')       # monkeypatch restores the original value
  c9s = get_provider_module(topology,'c9s')
  def cluster_labs(labs: dict) -> None:
    monkeypatch.setattr(external_commands,'run_command',lambda *args,**kwargs: json.dumps(labs))

  own_node = { 'absLabPath': str(tmp_path / 'clab.yml'), 'owner': 'me' }
  other_node = { 'absLabPath': '/home/other/lab/clab.yml', 'owner': 'other' }
  cluster_labs({ 'other': [ other_node ], topology.name: [ own_node ] })
  c9s.call('pre_start_lab',topology)                # A leftover of this lab is replaced
  assert os.environ['CLAB_RUNTIME'] == 'c9s'
  c9s.call('pre_stop_lab',topology)

  cluster_labs({ topology.name.upper(): [ other_node ] })
  for hook in ('pre_start_lab','pre_stop_lab'):     # Same Kubernetes name, another topology file
    with pytest.raises((SystemExit,log.ErrorAbort)):
      c9s.call(hook,topology)
    text = capsys.readouterr()
    assert 'started by other from /home/other/lab/clab.yml' in text.out + text.err

# 'netlab initial' does not execute the pre-start hook that sets the containerlab runtime
#
def test_c9s_health_check_runtime(topology: Box, monkeypatch: pytest.MonkeyPatch) -> None:
  monkeypatch.setenv('CLAB_RUNTIME','docker')
  monkeypatch.setattr(labops,'health_check',lambda *args,**kwargs: None)
  get_provider_module(topology,'c9s').call('health_check',['h1'],topology)
  assert os.environ['CLAB_RUNTIME'] == 'c9s'

# The c9s provider executes commands and copies files with 'containerlab exec'. The containerlab
# stub executes the command locally
#
def test_c9s_exec_copy(topology: Box, tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
  p_module = get_provider_module(topology,'c9s')
  h1 = topology.nodes.h1
  assert p_module.exec_command(h1,topology,[ 'sh','-il' ],interactive=True) == [
    'containerlab','--log-level','warn','exec','--runtime','c9s','-t','clab.yml',
    '--label','clab-node-name=h1','--stdin','--tty','--cmd','sh -il' ]

  stub = tmp_path / 'containerlab'
  stub.write_text('#!/bin/sh\nwhile [ $# -gt 1 ] && [ "$1" != --cmd ]; do shift; done\nexec sh -c "$2"\n')
  stub.chmod(0o755)
  monkeypatch.setenv('PATH',f'{tmp_path}{os.pathsep}{os.environ["PATH"]}')

  src = tmp_path / 'config script'
  src.write_text('#!/bin/sh\necho configured\n')
  dst = tmp_path / 'config dir' / "node's file"     # The copy creates the directory
  assert subprocess.run(p_module.copy_command(h1,topology,str(src),str(dst))).returncode == 0
  assert dst.read_text() == src.read_text() and dst.stat().st_mode & 0o777 == 0o755

  status = subprocess.run(        # A command gets no standard input and returns its exit code
              p_module.exec_command(h1,topology,[ 'sh','-c','cat; "$0"; exit 3',str(dst) ]),
              input='netlab input',capture_output=True,text=True)
  assert status.returncode == 3 and status.stdout == 'configured\n'
