"""
Execute the steps of a CLI command (netlab up, netlab down) in phases

A command describes its process with a table of steps. Every step has a name, the phases
in which it's executed, and the function that executes it. The command executes the steps
of the selected phases in table order.

Without the (hidden) --phase parameter, the command selects its default phases, and its CLI
flags add or remove phases. With the --phase parameter, it executes the listed phases. Tools
that start or stop the lab workload themselves use that to execute the steps before and after
the provider start or stop command.
"""
import argparse
import typing

from box import Box

from ..utils import log


class Step(typing.NamedTuple):
  name: str                                                   # Step name
  phases: typing.List[str]                                    # Phases in which the step is executed
  action: typing.Callable[..., typing.Optional[bool]]         # Returns False to skip the remaining steps
  skipped: typing.Optional[typing.Callable[..., None]] = None # Called instead of the action when not selected

def add_phase_argument(parser: argparse.ArgumentParser) -> None:
  parser.add_argument(
    '--phase',
    dest='phase',
    action='store',
    help=argparse.SUPPRESS)

"""
Get the comma-separated list of phases specified with the --phase parameter
"""
def parse_phases(phase: str, valid: typing.List[str], command: str) -> typing.List[str]:
  phases = [ p.strip() for p in phase.split(',') if p.strip() ]
  if not phases:
    log.fatal(
      f'The --phase parameter of {command} needs at least one phase',
      module=command,
      more_hints=f'Valid phases are: {",".join(valid)}',
      doc_url='dev/phases/#dev-phases-select')

  invalid = [ p for p in phases if p not in valid ]
  if invalid:
    log.fatal(
      f'Invalid {command} phase(s): {",".join(invalid)}',
      module=command,
      more_hints=f'Valid phases are: {",".join(valid)}',
      doc_url='dev/phases/#dev-phases-select')

  return phases

"""
The provider steps of a lab with more than one provider must be executed together. The
secondary providers are started after the primary one (and stopped before it), so there's
more than one provider start (or stop) command to split around.
"""
def check_provider_phases(topology: Box, phases: typing.List[str], p_phases: typing.List[str], command: str) -> None:
  if not topology[topology.provider].providers:
    return

  selected = [ p for p in p_phases if p in phases ]
  if selected and selected != p_phases:
    log.fatal(
      f'{command} cannot execute only some of the {",".join(p_phases)} phases in a lab with more than one provider',
      module=command,
      doc_url='dev/phases/#dev-phases-select')

"""
Execute the steps of the selected phases. Returns False when a step skipped the remaining steps
"""
def run_steps(steps: typing.List[Step], phases: typing.List[str], *params: typing.Any) -> bool:
  for step in steps:
    if not any(p in phases for p in step.phases):
      if step.skipped:
        step.skipped(*params)
      continue

    if log.VERBOSE >= 2:
      print(f"Executing step {step.name}")
    if step.action(*params) is False:
      return False

  return True
