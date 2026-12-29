#
# Common routines for create-topology script
#
import argparse
import inspect
import os
import sys
import typing

import rich.table
from box import Box

from ..data import global_vars
from ..data import types as _types
from . import strings

LOGGING : bool = False
VERBOSE : int = 0
DEBUG : typing.Optional[typing.List[str]] = None
QUIET : bool = False
NO_WARNING: bool = False                # Do not display warnings (used in CI tests)

RAISE_ON_ERROR : bool = False

AF_LIST = ('ipv4','ipv6')
BGP_AF  = ('ipv4','ipv6','vpnv4','vpnv6','6pe','evpn')
BGP_SESSIONS = ('ibgp','ebgp')

_ERROR_LOG: list = []
_WARNING_LOG: list = []
_HINTS_CACHE: list = []
_WARNING_CACHE: list = []

err_class_map = {                       # Map error classes into short error codes
  'MissingDependency':  'DEPEND',
  'MissingValue':       'MISSING',
  'IncorrectValue':     'VALUE',
  'IncorrectAttr':      'ATTR',
  'IncorrectType':      'TYPE',
  'FatalError':         'FATAL',
  'UserWarning':        'WRONG',
  'ErrorAbort':         'ERROR',
  'Warning':            'WARNING'
}

err_color_map = {
  'FATAL':   'red',
  'ERROR':   'red',
  'WARNING': 'yellow',
  'INFO':    'bright_cyan'
}

class MissingDependency(Warning):
  pass

class MissingValue(Warning):
  pass

class IncorrectValue(Warning):
  pass

class IncorrectAttr(Warning):
  pass

class IncorrectType(Warning):
  pass

class FatalError(Warning):
  pass

class ErrorAbort(Exception):
  pass

class Result(Exception):            # Used to pass validation result far up the chain
  pass

class Skipped(Exception):           # Used to pass "can't do that" validation message up the chain
  pass

# Try to print 'Errors encountered while processing _filename_' header
#

_error_header_printed: bool = False

"""
Print "errors found in _topologyname_" error header
"""
def print_error_header(indent: int = 10) -> None:
  global _error_header_printed
  if _error_header_printed:                     # Header already printed, get out
    return
  
  try:
    from ..data import global_vars
    topology = global_vars.get_topology()       # Get a pointer to topology
    if not topology:
      return

    if topology.input:                          # If we know where we got the topology from, print the error message
      toponame = os.path.basename(topology.input[0])
      if strings.rich_err_color:                # Error is going to terminal with color capabilities
        strings.print_colored_text(strings.pad_err_code('ERRORS',indent),'red',stderr=True)
        print(f'Errors found in {toponame}',file=sys.stderr,flush=True)
      else:                                     # Plain old teletype (or file), print error message
        print(f'Errors encountered while processing {toponame}',file=sys.stderr,flush=True)
      _error_header_printed = True
  except:
    pass

"""
Generic hint-processing function:

* Calculate terminal width
* If needed, wrap hint string into lines
* Cleanup hint list (some callers might be lazy and pass empty hints)
* Append hints to error log (needed for CI test cases), then print them to
  terminal or file
"""
def print_more_hints(
      h_list: typing.Union[list,str],   # Hint split into lines
      h_name: str='HINT',               # Hint header
      h_color: str='green',             # Color of hint header
      h_warning: bool=False,            # is this a warning hint?
      cleanup: bool=True,               # Remove empty lines from hint lines?
      indent: int = 10) -> None:

  if isinstance(h_list,str):
    h_width = min(strings.rich_err_width,100)
    if strings.rich_err_color:
      h_width = h_width - indent

    h_list = strings.wrap_text_into_lines(h_list,width=h_width)

  if cleanup:
    h_list = [ line for line in h_list if line ]
  if not h_list:
    return

  global _ERROR_LOG
  h_first = True
  for line in h_list:
    if not h_warning:
      _ERROR_LOG.append(f"... {line}")                      # Convention: hints in traditional output are prefaced with ...
    if strings.rich_err_color:
      if h_first:                                           # First hint line on color-capable TTY: print hint header
        strings.print_colored_text(strings.pad_err_code(h_name,indent),h_color,stderr=True)
        print(strings.wrap_error_message(line,indent),file=sys.stderr,flush=True)
        h_first = False
      else:
        print(
          " "*indent+strings.wrap_error_message(line,indent),
          file=sys.stderr,flush=True)                       # Otherwise print another line indented to align with the previous one
    else:
      print(f"... {line}",file=sys.stderr,flush=True)       # Teletype/file, just print the line

def print_related_doc_url(
      doc_url: str,
      doc_url_text: str,
      h_warning: bool,                                      # The last two arguments are passed through to print_more_hints
      indent: int) -> None:
  """
  Print a link to the documentation as supplied by the error/warning caller.
  Do not print a single link more than once.
  """
  global _HINTS_CACHE

  if '://' not in doc_url:                                  # Did we get a full URL?
    doc_url_pfx = global_vars.get_const(                    # Nope, let's try to get documentation prefix
                    'doc_url_prefix',
                    'https://netlab.tools/')                # ... with a fallback for errors before topology is loaded
    if doc_url_pfx:                                         # Did we get something useful?
      doc_url = doc_url_pfx + doc_url                       # ... so use it

  doc_txt = strings.eval_format(doc_url_text,{'url': doc_url})
  if doc_txt not in _HINTS_CACHE:                           # Did we already display the URL-based hint?
    print_more_hints([ doc_txt ],h_name='DOCS',h_warning=h_warning,indent=indent)
    _HINTS_CACHE.append(doc_txt)                            # ... well, now we did. Remember that.

def get_calling_module(module: typing.Optional[str]) -> str:
  """
  If needed, get the module name that called an error function. Return whatever the caller
  supplied if it's not none, otherwise inspect the stack.
  """
  if module is not None:
    return module or 'topology'

  try:
    err_caller = inspect.stack()[2].filename
    filename = os.path.splitext(os.path.basename(err_caller))[0]
    if filename != '__init__':
      return filename
    return os.path.basename(os.path.dirname(err_caller))

  except:
    return 'unknown'

def error(
      text: str,                                                    # Error text
      category: typing.Union[typing.Type[Warning],typing.Type[Exception]] = UserWarning,
      module: typing.Optional[str] = None,                          # Module generating the error
      hint: typing.Optional[str] = None,                            # Pointer to a static hint
      more_hints: typing.Optional[typing.Union[str,list]] = None,   # More hints or extra data
      more_data: typing.Optional[typing.Union[str,list]] = None,
      indent: int = 10,
      skip_header: typing.Optional[bool] = None,
      doc_url: typing.Optional[str] = None,
      doc_url_text: str = "See also: {url}",
      exit_on_error: bool = False) -> None:
  """
  Display an error message, including error category, calling module and optional hints

  When called with calling module set to None, the function uses stack trace to find out
  which module called it. The display of the calling module is skipped if the module is
  set to '-' and the category is Warning (used to repeat warnings)
  """

  global _ERROR_LOG,_WARNING_LOG,_HINTS_CACHE,QUIET,NO_WARNING
  global err_class_map,err_color_map,_error_header_printed

  module = '' if module == '-' else get_calling_module(module)
  err_name = category.__name__
  if category is FatalError:                                        # Fatal errors use a different log format
    err_line = f'Fatal error in {module}: {text}'
  else:
    err_line = f'{err_name} in {module}: {text}' if module else f'{err_name}: {text}'

  if skip_header is not None:
    _error_header_printed = skip_header

  if category is Warning:
    if QUIET or NO_WARNING:
      return
    _WARNING_LOG.extend(f'{module}: {text}'.split("\n"))            # Warnings are collected in a separate list
  else:
    _ERROR_LOG.extend(err_line.split("\n"))                         # Append traditional error line to the CI error log

  if category is not Warning:
    print_error_header(indent)
  if strings.rich_err_color and err_name in err_class_map:
    err_code = err_class_map[err_name]
    strings.print_colored_text(
      strings.pad_err_code(err_code,indent),
      err_color_map.get(err_code,'yellow'),
      stderr=True)
    mod_txt = f'{module}: ' if module else ''                       # Skip module header if it's explicitly set to empty
    if category is FatalError and module == 'netlab':               # ... or if it's a generic fatal error
      mod_txt = ''
    print(strings.wrap_error_message(f'{mod_txt}{text}',indent),file=sys.stderr,flush=True)
  else:
    print(err_line,file=sys.stderr,flush=True)

  if more_data is not None:                                         # Caller supplied data, print it with DATA label
    print_more_hints(more_data,'DATA','bright_black',h_warning=category is Warning,indent=indent)

  if more_hints is not None:                                        # Caller supplied hints, print them with HINT label
    if more_hints not in _HINTS_CACHE:
      print_more_hints(more_hints,h_warning=category is Warning,indent=indent)
    _HINTS_CACHE.append(more_hints)

  if doc_url:
    print_related_doc_url(doc_url,doc_url_text,h_warning=category is Warning,indent=indent)

  if hint is None:                                                  # No pointers to static hints
    if exit_on_error and category is not Warning:
      abort_on_error(text)
    return

  from ..data.global_vars import get_topology
  from .strings import extra_data_printout

  topology = get_topology()
  if topology is None:                                              # No valid topology ==> no static hints
    if exit_on_error and category is not Warning:
      abort_on_error(text)
    return

  mod_hints = topology.defaults.hints[module]                       # Get static hints for current module
  if mod_hints[hint]:                                               # Do we know what to do?
    hint_printout = extra_data_printout(mod_hints[hint],width=90)   # Format the hint for traditional printout
    if category is not Warning:
      _ERROR_LOG.extend(hint_printout.split("\n"))
    if strings.rich_err_color:
      l_width = min(strings.rich_err_width-indent,100)
      hint_lines = strings.wrap_text_into_lines(mod_hints[hint],width=l_width)
      print_more_hints(hint_lines,'HINT','green',h_warning=category is Warning)
    else:
      print(hint_printout,file=sys.stderr,flush=True)

    mod_hints[hint] = ''

  if exit_on_error and category is not Warning:
    abort_on_error(text)

def abort_on_error(text: str) -> typing.NoReturn:
  """
  Abort after an error, or raise ErrorAbort when the caller (usually CI) wants to catch it
  """
  if RAISE_ON_ERROR:
    raise ErrorAbort(text)
  sys.exit(1)

def fatal(
      text: str,
      module: str = 'netlab',
      header: bool = False,
      indent: int = 10,
      **kwargs: typing.Any) -> typing.NoReturn:
  """
  Report a fatal error and abort (or raise ErrorAbort in CI mode). Accepts the same
  optional parameters (hints, extra data, documentation URL) as the 'error' function
  """
  error(
    text,
    category=FatalError,
    module=module,
    indent=indent,
    skip_header=None if header else True,
    exit_on_error=True,
    **kwargs)
  abort_on_error(text)                            # Not reached unless 'error' returns early, keeps mypy happy

def warning(*,
      text: str,
      module: typing.Optional[str] = None,
      flag: typing.Optional[str] = None,
      once: bool = False,
      **kwargs: typing.Any) -> None:
  """
  Print a warning. The arguments are similar to the 'error' function apart from:

  * Category is assumed to be 'Warning'
  * The 'flag' argument specifies a defaults setting to check. If it includes a dot, it's
    assumed to be a global warning (under defaults.warnings), otherwise it's a module-level
    warning (under defaults._module_.warnings).
  """

  global _HINTS_CACHE,_WARNING_CACHE,QUIET
  if text in _WARNING_CACHE:                      # Have we seen the exact same warning already?
    if once:                                      # Do we want to generate it more than once?
      return                                      # Nope? OK, we're done
  else:
    _WARNING_CACHE.append(text)                   # ...but remember it just in case...

  module = get_calling_module(module)
  if flag is None:
    error(text,category=Warning,module=module,**kwargs)
    return

  if flag.startswith('defaults.'):
    pass
  elif '.' in flag:
    flag = f'defaults.warnings.{flag}'
  else:
    flag = f'defaults.{module}.warnings.{flag}'

  from ..data import global_vars
  topology = global_vars.get_topology()
  flag_value = topology.get(flag,True) if topology is not None else True
  if flag_value is False:
    return

  if flag_value == 'error':
    kwargs['category'] = ErrorAbort
  if 'category' not in kwargs:
    kwargs['category'] = Warning
  if QUIET and kwargs['category'] is Warning:     # Quiet mode suppresses warnings, but not errors
    return

  # Add the 'this is how you disable this warning' hint
  #
  q_disable = 'hide this warning' if kwargs['category'] is Warning else 'disable this check'
  q_hint = f'Set {flag} to False to {q_disable}'                          # The 'disable me' hint
  c_hint = kwargs.get('more_hints',None)                                  # The caller hint
  if c_hint in _HINTS_CACHE:                                              # Was the caller hint already displayed?
    c_hint = None

  if q_hint not in _HINTS_CACHE:                                          # Did we already tell the user how to do it?
    if c_hint is None:                                                    # Did the caller supply a unique hint?
      kwargs['more_hints'] = [ q_hint ]
    elif isinstance(c_hint,list):                                         # Append to existing hint list?
      kwargs['more_hints'] = c_hint + [ q_hint ]
    elif isinstance(c_hint,str):                                          # Add second line to the existing hint?
      kwargs['more_hints'] = [ c_hint, q_hint ]
    else:                                                                 # Otherwise we can't hint
      q_hint = ''

    if q_hint:                                                            # If we managed to squeeze in our hint...
      _HINTS_CACHE.append(q_hint)                                         # ... make sure we don't do it twice

  error(text,module=module,**kwargs)                                      # And finally, generate the warning
  if c_hint:                                                              # ... and add the caller hint (if any)
    _HINTS_CACHE.append(c_hint)                                           # ... to the displayed hints

def deprecate(*,
      text: str,
      version: str,
      **kwargs: typing.Any) -> None:
  """
  Warn the user that a functionality is deprecated. The 'text' argument describes the
  deprecated functionality, the 'version' argument specifies the netlab release in which
  it will be removed. The other arguments are passed to the 'warning' function.

  Generate an error (ignoring the 'flag' argument) if the current netlab release is not older
  than the removal release -- the deprecated functionality should have been removed by now.
  """
  from . import versioning  # Imported here to avoid circular import

  kwargs.pop('once',None)
  v_removed = versioning.get_version_specifier(version)
  if v_removed is not None and versioning.get_netlab_version() in v_removed:
    kwargs.pop('flag',None)
    error(f'{text} stopped working in netlab release {version}',**kwargs)
    return

  warning(
    text=f'{text} is deprecated and will be removed in netlab release {version}',
    once=True,
    **kwargs)

"""
Print informational message. The arguments are similar to the ones used in 'error' function
"""
def info(
      text: str,                                                    # Information text
      module: str = '',                                             # Module generating the information text
      more_hints: typing.Optional[typing.Union[str,list]] = None,   # More hints or extra data
      more_data: typing.Optional[typing.Union[str,list]] = None,
      indent: int = 10) -> None:

  global err_color_map,QUIET
  if QUIET:
    return

  mod_txt = f'{module}: ' if module else ''                     # Skip module header if it's explicitly set to empty
  if strings.rich_err_color:
    r_color = err_color_map['INFO']
    strings.print_colored_text(strings.pad_err_code('INFO',indent),r_color)
  else:
    mod_txt += ' [INFO] '

  print(strings.wrap_error_message(f'{mod_txt}{text}',indent),flush=True)
  if more_hints is not None:                                        # Caller supplied hints, print them with HINT label
    print_more_hints(more_hints,h_warning=True,indent=indent)

  if more_data is not None:                                         # Caller supplied data, print it with DATA label
    print_more_hints(more_data,'DATA','bright_black',h_warning=True,indent=indent)

def get_error_count() -> int:
  global _ERROR_LOG
  return len(_ERROR_LOG)

def exit_on_error(max_err: int = 0) -> None:
  global _ERROR_LOG
  if len(_ERROR_LOG) > max_err:
    fatal('Cannot proceed beyond this point due to errors, exiting')

def pending_errors() -> bool:
  global _ERROR_LOG
  return True if _ERROR_LOG else False

def repeat_warnings(cmd: str) -> None:
  global _WARNING_LOG
  if _WARNING_LOG:
    wlist = list(_WARNING_LOG)
    print("",file=sys.stderr)
    error(
      text=f"The following warnings were generated during the '{cmd}' processing",
      category=Warning,
      module='-',
    )
    for wline in wlist:
      error(wline,category=Warning,module='-')

"""
Print colored status headers
"""
def status_green(stat: str, txt: str) -> None:
  stat = f'[{stat}]'
  strings.print_colored_text(f'{stat:10s}','green',txt)

def status_created() -> None:
  status_green('CREATED','Created ')

def status_success() -> None:
  status_green('SUCCESS','OK: ')

"""
Partial success status
"""
def partial_success(s_cnt: int, t_cnt: int) -> None:
  if s_cnt == t_cnt:
    status_success()
  elif s_cnt == 0:
    strings.print_colored_text(strings.pad_err_code('ERROR'),'red')
  else:
    strings.print_colored_text(strings.pad_err_code('PARTIAL'),'yellow')

def section_header(label: str, text: str, color: str = 'green') -> None:
  if not strings.rich_color:
    print(f'{label} {text}',flush=True)
  else:
    print()
    table = rich.table.Table(show_header=False)
    l_width = min(strings.rich_width-2,80)
    table.add_column(width=l_width)
    table.add_row(f'[{color}]{label.upper()}[/{color}] {text}')
    strings.rich_console.print(table)

#
# Logging and debugging functions
#

def set_verbose(value: typing.Optional[int] = 1) -> None:
  global VERBOSE
  VERBOSE = 0 if value is None else value

def print_verbose(t: typing.Any) -> None:
  if VERBOSE:
    print(t)

#
# Sets common flags based on parsed arguments.
#
def set_logging_flags(args: typing.Union[argparse.Namespace,Box]) -> None:
  global VERBOSE, LOGGING, DEBUG, QUIET, RAISE_ON_ERROR, NO_WARNING
  global _error_header_printed

  if 'verbose' in args and args.verbose:
    VERBOSE = args.verbose

  if 'logging' in args and args.logging:
    LOGGING = True

  if 'debug' in args:
    if args.debug is None:
      DEBUG = []
    else:
      DEBUG = args.debug if args.debug else ['all']

  # Try to get debugging flags from the environment variable. To be on the safe side,
  # leading/trailing spaces are removed from the specified values, and the empty values
  # are removed
  #
  if not DEBUG and 'NETLAB_DEBUG' in os.environ:
    DEBUG = [ flag.strip() for flag in os.environ['NETLAB_DEBUG'].split(',') if flag.strip() ]

  if DEBUG:
    print(f'Debugging flags set: {DEBUG}')

  if 'test' in args and args.test and 'errors' in args.test:
    _error_header_printed = True
    NO_WARNING = True

  if 'quiet' in args and args.quiet:
    QUIET = True

  if 'raise_on_error' in args and args.raise_on_error:
    RAISE_ON_ERROR = True

#
# Sets zero or more common flags and returns current settings.
#
# There must be a better way of doing it, but this is simple and it works
#
def set_flag(
      debug: typing.Optional[typing.List[str]] = None,
      quiet: typing.Optional[bool] = None,
      verbose: typing.Optional[int] = None,
      logging: typing.Optional[bool] = None,
      raise_error: typing.Optional[bool] = None,
      no_warning: typing.Optional[bool] = None) -> dict:
  global DEBUG, VERBOSE, LOGGING, QUIET, RAISE_ON_ERROR, NO_WARNING

  DEBUG = debug if debug is not None else DEBUG
  QUIET = quiet if quiet is not None else QUIET
  VERBOSE = verbose if verbose is not None else VERBOSE
  LOGGING = logging if logging is not None else LOGGING
  RAISE_ON_ERROR = raise_error if raise_error is not None else RAISE_ON_ERROR
  NO_WARNING = no_warning if no_warning is not None else NO_WARNING

  return {
    'debug': DEBUG,
    'quiet': QUIET,
    'verbose': VERBOSE,
    'logging': LOGGING,
    'raise_on_error': RAISE_ON_ERROR,
    'no_warning': NO_WARNING
  }

def debug_active(flag: str) -> bool:
  if not DEBUG:
    return False

  return 'all' in DEBUG or flag in DEBUG

"""
skip_error_header: do not print the "Errors found in topology" header. Used once the
lab topology has been transformed (or read from a snapshot) to ensure the errors found
by operational commands are not reported as lab topology errors.
"""
def skip_error_header() -> None:
  global _error_header_printed
  _error_header_printed = True

"""
init_log_system: initialize the logging system (used to run test cases)
"""
def init_log_system(header: bool = True) -> None:
  global _ERROR_LOG,_HINTS_CACHE,_WARNING_CACHE,_error_header_printed

  _ERROR_LOG = []                                 # Clear the error log
  _HINTS_CACHE = []                               # ... and the hints
  _WARNING_CACHE = []                             # ... and the warning cache
  _error_header_printed = not header              # Mark header as printed if we don't want to have one

  _types.init_wrong_type()

def get_error_log() -> list:
  global _ERROR_LOG

  return _ERROR_LOG
