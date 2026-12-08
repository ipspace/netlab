import pathlib
import typing

import pytest
import yaml

from netsim.cli import create, down, external_commands, up
from netsim.utils import log, stats

# The LAN with three nodes needs a bridge that 'netlab up' creates and 'netlab down' removes
TOPOLOGY = '''
name: phase
provider: clab
defaults.device: linux
nodes: [ a, b, c ]
links: [ a-b-c ]
'''

def create_lab(lab: pathlib.Path, topology: str, monkeypatch: pytest.MonkeyPatch) -> pathlib.Path:
  monkeypatch.chdir(lab)
  log.init_log_system(header=False)
  (lab / 'topology.yml').write_text(topology)
  create.run([ '-s',f'defaults.lab_status_file={lab / "status.yaml"}','topology.yml' ])
  return lab

@pytest.fixture
def lab(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> pathlib.Path:
  return create_lab(tmp_path,TOPOLOGY,monkeypatch)

@pytest.fixture
def commands(monkeypatch: pytest.MonkeyPatch) -> typing.List[str]:
  executed: typing.List[str] = []

  def run_command(cmd: typing.Union[str,list], **kwargs: typing.Any) -> bool:
    executed.append(cmd if isinstance(cmd,str) else ' '.join(cmd))
    return True

  monkeypatch.setattr(external_commands,'run_command',run_command)
  monkeypatch.setattr(stats,'update_topo_stats',lambda topology: None)    # Keep the user's usage stats intact
  return executed

def executed(commands: typing.List[str], text: str) -> bool:
  return any(text in cmd for cmd in commands)

def lab_status(lab: pathlib.Path) -> typing.Optional[str]:
  status = yaml.safe_load((lab / 'status.yaml').read_text()) or {}
  return status['default']['status'] if 'default' in status else None

def test_up_phases_skip_the_start_command(lab: pathlib.Path, commands: typing.List[str]) -> None:
  up.run([ '--snapshot','--phase','pre-start' ])
  assert executed(commands,'link add')
  assert not executed(commands,'containerlab deploy')
  assert not executed(commands,'netlab initial')
  assert (lab / 'netlab.lock').exists()
  assert lab_status(lab) == 'starting provider clab'

  commands.clear()
  up.run([ '--phase','post-start' ])
  assert not executed(commands,'link add')
  assert not executed(commands,'containerlab deploy')
  assert executed(commands,'netlab initial')
  assert (lab / 'netlab.lock').exists()
  assert lab_status(lab) == 'started'

def test_down_phases_skip_the_stop_command(lab: pathlib.Path, commands: typing.List[str]) -> None:
  up.run([ '--snapshot','--phase','pre-start' ])
  up.run([ '--phase','post-start' ])

  commands.clear()
  down.run([ '--phase','pre-stop','--cleanup' ])
  assert not executed(commands,'containerlab destroy')
  assert not executed(commands,'link del')
  assert (lab / 'netlab.lock').exists()
  assert (lab / 'clab.yml').exists()
  assert lab_status(lab) is not None

  down.run([ '--phase','post-stop','--cleanup' ])
  assert not executed(commands,'containerlab destroy')
  assert executed(commands,'link del')
  assert not (lab / 'netlab.lock').exists()
  assert not (lab / 'clab.yml').exists()
  assert lab_status(lab) is None

def fails(capsys: pytest.CaptureFixture[str], message: str, command: typing.Callable, args: typing.List[str]) -> None:
  with pytest.raises((SystemExit,log.ErrorAbort)):
    command(args)
  output = capsys.readouterr()
  assert message in output.out + output.err

def test_post_start_needs_pre_start(
      lab: pathlib.Path,
      commands: typing.List[str],
      capsys: pytest.CaptureFixture[str]) -> None:
  fails(capsys,'netlab up --phase pre-start',up.run,[ '--phase','post-start' ])
  assert not executed(commands,'netlab initial')

def test_phases_need_a_single_provider(
      tmp_path: pathlib.Path,
      monkeypatch: pytest.MonkeyPatch,
      commands: typing.List[str],
      capsys: pytest.CaptureFixture[str]) -> None:
  create_lab(tmp_path,'''
name: phase
provider: libvirt
defaults.device: frr
nodes:
  a:
  b:
    provider: clab
links: [ a-b ]
''',monkeypatch)
  fails(capsys,'more than one provider',up.run,[ '--snapshot','--phase','pre-start' ])
  fails(capsys,'more than one provider',down.run,[ '--phase','pre-stop' ])
  assert not commands
