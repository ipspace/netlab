#
# Test the 'version' virtualization provider probe (containerlab is not needed)
#
import typing

import pytest
from box import Box

from netsim.cli import external_commands
from netsim.cli.show import providers
from netsim.utils import log
from netsim.utils import read as _read

PROBE = {
  'version': 'tool version',
  'minimum': '0.83.0',
  'upgrade': "Please upgrade with 'sudo tool upgrade'" }

def mock_output(monkeypatch: pytest.MonkeyPatch, output: typing.Union[str,bool]) -> None:
  monkeypatch.setattr(external_commands,'run_command',lambda *args,**kwargs: output)

def run_probe(quiet: bool = True) -> bool:
  return external_commands.test_probe(Box(PROBE),quiet)

# String comparison would get 0.100.0 and 0.9.0 wrong
#
@pytest.mark.parametrize('output,result',[
  ('0.83.0\n',True),
  ('0.83.1',True),
  ('0.100.0',True),
  ('1.0',True),
  ('    version: 0.84.0\n     commit: 1a2b3c4d\n',True),
  ('0.83.0-rc1',False),                                     # A prerelease does not meet the minimum
  ('0.83.1-rc1',True),
  ('0.84.0-amd64',True),                                    # A platform suffix is not a prerelease
  ('0.82.99',False),
  ('0.9.0',False),
  ('no version number here',True),                          # Unknown version is a warning, not a failure
  ('',True),
  (False,True) ])                                           # The version command failed
def test_version_probe(monkeypatch: pytest.MonkeyPatch, output: typing.Union[str,bool], result: bool) -> None:
  mock_output(monkeypatch,output)
  assert run_probe() == result

@pytest.mark.parametrize('command',['','   ',[]])
def test_version_probe_empty_command(command: typing.Union[str,list]) -> None:
  probe = { **PROBE, 'version': command }                   # Empty command must not count as a skipped probe
  assert not external_commands.test_probe(Box(probe),True)

def test_version_probe_dry_run(monkeypatch: pytest.MonkeyPatch) -> None:
  mock_output(monkeypatch,True)                             # run_command returns True when it does not run the command
  assert run_probe()

def test_version_probe_too_old(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
  mock_output(monkeypatch,'0.82.0')
  monkeypatch.setattr(log,'_ERROR_LOG',[])
  with pytest.raises((SystemExit,log.ErrorAbort)):
    run_probe(quiet=False)

  text = capsys.readouterr()
  assert 'found version 0.82.0, need 0.83.0 or later' in text.out + text.err
  assert 'sudo tool upgrade' in text.out + text.err

@pytest.mark.parametrize('output',['no version number here',False])
def test_version_probe_unknown(
      monkeypatch: pytest.MonkeyPatch,
      capsys: pytest.CaptureFixture,
      output: typing.Union[str,bool]) -> None:
  mock_output(monkeypatch,output)
  monkeypatch.setattr(log,'_WARNING_CACHE',[])
  assert run_probe(quiet=False)                             # The probe passes with a warning

  text = capsys.readouterr()
  assert 'Cannot determine the version' in text.out + text.err
  assert 'need 0.83.0 or later' in text.out + text.err

# The minimum version can be the name of a provider setting
#
@pytest.mark.parametrize('output,result',[('0.83.0',True),('0.82.99',False)])
def test_version_probe_provider_setting(monkeypatch: pytest.MonkeyPatch, output: str, result: bool) -> None:
  mock_output(monkeypatch,output)
  probe = Box({ **PROBE, 'minimum': 'version' })
  assert external_commands.test_probe(probe,True,Box({ 'version': '0.83.0' })) == result
  assert external_commands.test_probe([ probe ],True,Box({ 'version': '0.83.0' })) == result

@pytest.mark.parametrize('pdata',[None,Box({}),Box({ 'version': 'latest' })])
def test_version_probe_missing_setting(monkeypatch: pytest.MonkeyPatch, pdata: typing.Optional[Box]) -> None:
  mock_output(monkeypatch,'0.83.0')
  monkeypatch.setattr(log,'_ERROR_LOG',[])
  with pytest.raises((SystemExit,log.ErrorAbort)):
    external_commands.test_probe(Box({ **PROBE, 'minimum': 'version' }),True,pdata)

# The containerlab probe takes the minimum version from providers.clab.version
# and has to cope with the full 'containerlab version' printout
#
def test_clab_version_probe(monkeypatch: pytest.MonkeyPatch) -> None:
  settings = _read.system_defaults()
  pdata = settings.defaults.providers.clab
  probe = [ p for p in pdata.probe if isinstance(p,Box) and 'version' in p ]
  assert len(probe) == 1 and probe[0].minimum == 'version'
  banner = '  ____ ___  _   _ _____  _    ___ _   _ _____ ____  _       _\n'
  for delta,result in [(0,True),(-1,False)]:
    major,minor,patch = [ int(x) for x in str(pdata.version).split('.') ]
    printout = f'{banner}    version: {major}.{minor+delta}.{patch}\n     commit: 1a2b3c4d\n       date: 2026-01-02T03:04:05Z\n'
    mock_output(monkeypatch,printout)
    assert external_commands.test_probe(probe[0],True,pdata) == result

def test_show_version_probe(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
  mock_output(monkeypatch,'0.83.0')
  settings = Box({ 'providers': { 'clab': { 'probe': [ PROBE ] }}},default_box=True,box_dots=True)
  assert providers.get_provider_status(settings,'clab',quiet=False) == 'OK'
  assert 'Executing: tool version' in capsys.readouterr().out
