import typing

import pytest

from netsim.data import get_empty_box, global_vars
from netsim.outputs._graph import parse_topology_params
from netsim.utils import log


@pytest.fixture
def isolated_log(monkeypatch: pytest.MonkeyPatch) -> typing.Iterator[None]:
  monkeypatch.setattr(log, 'QUIET', True)
  monkeypatch.setattr(log, 'RAISE_ON_ERROR', True)
  monkeypatch.setattr(global_vars, 'get_topology', lambda: None)
  log.init_log_system(header=False)
  yield
  log.init_log_system(header=False)


def test_parse_topology_params_accepts_vlan(isolated_log: None) -> None:
  settings = get_empty_box()
  parse_topology_params(settings, ['topology', 'vlan'])
  assert settings.topology.vlan is True
  assert not log.pending_errors()


@pytest.mark.parametrize('param', ['lan', 'v', 'an', '', 'unknown'])
def test_parse_topology_params_rejects_invalid_and_substrings(
  param: str,
  isolated_log: None,
) -> None:
  settings = get_empty_box()
  with pytest.raises(log.ErrorAbort):
    parse_topology_params(settings, ['topology', param])
  assert param not in settings.get('topology', {})
  assert any(f'Invalid topology graph formatting parameter {param}' in err for err in log.get_error_log())


@pytest.mark.parametrize('fmt', [None, [], ['topology']])
def test_parse_topology_params_handles_empty_format(
  fmt: typing.Optional[list],
  isolated_log: None,
) -> None:
  settings = get_empty_box()
  parse_topology_params(settings, fmt)
  assert 'topology' not in settings
  assert not log.pending_errors()
