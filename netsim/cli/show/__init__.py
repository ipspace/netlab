#
# netlab show command
#
# Show numerous netlab system parameters
#
import argparse
import sys
import typing

from ... import data
from ...augment import config, main
from ...utils import log
from ...utils import read as _read
from ..help import print_usage
from . import attributes as _attributes
from . import defaults as _defaults
from . import devices as _devices
from . import images as _images
from . import module_support as _mod_support
from . import modules as _modules
from . import outputs as _outputs
from . import plugins as _plugins
from . import providers as _providers
from . import reports as _reports
from . import schema as _schema
from . import tools as _tools
from .utils import DEVICES_TO_SKIP, show_common_parser

show_dispatch: dict = {
  'images': {
    'exec':  _images.show,
    'parse': _images.parse
  },
  'devices': {
    'exec':  _devices.show,
    'parse': _devices.parse
  },
  'module-support': {
    'exec':  _mod_support.show,
    'parse': _mod_support.parse
  },
  'module': {
    'exec':  _modules.show,
    'parse': _modules.parse
  },
  'modules': {
    'exec':  _modules.show,
    'parse': _modules.parse
  },
  'outputs': {
    'exec':  _outputs.show,
    'parse': _outputs.parse
  },
  'plugins': {
    'exec':  _plugins.show,
    'parse': _plugins.parse
  },
  'reports': {
    'exec':  _reports.show,
    'parse': _reports.parse
  },
  'providers': {
    'exec':  _providers.show,
    'parse': _providers.parse
  },
  'schema': {
    'exec':  _schema.show,
    'parse': _schema.parse
  },
  'attributes': {
    'exec':  _attributes.show,
    'parse': _attributes.parse
  },
  'defaults': {
    'exec':  _defaults.show,
    'parse': _defaults.parse
  },
  'tools': {
    'exec':  _tools.show,
    'parse': _tools.parse
  }
}

def show_usage(err: bool = False) -> typing.NoReturn:
  print_usage('show-usage.txt')
  sys.exit(1 if err else 0)

def parse_show_args(cli_args: typing.List[str]) -> argparse.Namespace:
  if not len(cli_args):
    show_usage()

  if len(cli_args) == 1 and cli_args[0] in ('help','-h'):
    show_usage()

  action = cli_args.pop(0)
  if not action in show_dispatch:
    log.fatal("Unknown request, use 'netlab show' to display valid options",doc_url='netlab/show/#netlab-show')

  if 'parse' in show_dispatch[action]:
    parser = show_dispatch[action]['parse']()
  else:
    parser = show_common_parser(action,'system parameters')

  args = parser.parse_args(cli_args)
  args.action = action
  return args

def run(cli_args: typing.List[str]) -> None:
  global show_dispatch

  args = parse_show_args(cli_args)

  user_defaults = not ('system' in args and args.system)
  try:
    topology = _read.system_defaults(include_user=user_defaults)
  except Exception as ex:
    log.fatal("Cannot read system settings",more_data=str(ex))

  # Skip meta devices when displaying device/module support
  DEVICES_TO_SKIP.extend(
    [dname for dname in topology.defaults.devices if '_meta_device' in topology.defaults.devices[dname]])

  log.init_log_system(False)
  topology.name = 'empty'
  topology.nodes.dummy.device = 'none'                  # Add a dummy node
  topology.nodes.dummy.module = []                      # ... and disable all modules on that node
  if 'plugin' in args and args.plugin:
    topology.plugin = args.plugin

  if args.action in ['defaults']:                       # Save original paths for the "show defaults" command
    config.adjust_paths(topology.defaults.paths)
    topology.defaults._original_paths = data.get_box(topology.defaults.paths)

  main.transform_setup(topology)
  settings = topology.defaults

  show_dispatch[args.action]['exec'](settings,args)
