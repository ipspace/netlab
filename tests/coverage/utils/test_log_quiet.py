import typing

import pytest

from netsim.data import global_vars
from netsim.utils import log


@pytest.fixture
def quiet_log(monkeypatch: pytest.MonkeyPatch) -> typing.Iterator[None]:
  monkeypatch.setattr(log, 'QUIET', True)
  monkeypatch.setattr(global_vars, 'get_topology', lambda: None)
  log.init_log_system(header=False)
  yield
  log.init_log_system(header=False)


def test_quiet_suppresses_warning(quiet_log: None, capsys: pytest.CaptureFixture[str]) -> None:
  log.warning(text='quiet warning', module='vlan', flag='test_flag')
  assert not log.pending_errors()
  assert capsys.readouterr().err == ''


def test_quiet_keeps_warning_with_error_category(quiet_log: None) -> None:
  log.warning(text='quiet error', module='vlan', flag='test_flag', category=log.IncorrectValue)
  assert log.pending_errors()
