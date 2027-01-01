import math

import pytest

from netsim.data.types import must_be_time


def check_time(value):
  return must_be_time(None, value, 'test', _raw_status=True, _silent=True)


@pytest.mark.parametrize('value', [-5, -0.5, math.nan, math.inf, -math.inf])
def test_time_rejects_negative_and_non_finite_numbers(value):
  assert not check_time(value).get('_valid', False)


@pytest.mark.parametrize(
  'value,expected',
  [(0, 0), (5, 5), ('200ms', 200), ('1.5ms', 1), ('0.5s', 500), ('1s', 1000)],
)
def test_time_accepts_non_negative_intervals(value, expected):
  status = check_time(value)
  assert status.get('_valid', False)
  assert status['value'] == expected
