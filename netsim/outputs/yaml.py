#
# Create YAML or JSON output
#
import json
import typing

from box import Box, BoxList

from .. import __version__
from ..augment import topology
from ..utils import files as _files
from ..utils import log, strings
from . import _TopologyOutput, check_writeable

"""
We have to remove sets from the topology when rendering into JSON. YAML
can take them, JSON can't.
"""
def transform_sets(d: typing.Any) -> typing.Any:
  if isinstance(d,set):
    return BoxList([transform_sets(v) for v in list(d)])
  if isinstance(d,dict):
    return Box({ k:transform_sets(v) for k,v in d.items()})
  elif isinstance(d,list):
    return BoxList([transform_sets(v) for v in d])
  else:
    return d

class YAML(_TopologyOutput):

  DESCRIPTION :str = 'Inspect transformed data in YAML format'

  def write(self, topo: Box) -> None:
    outfile = self.select_output_file('-')
    if outfile is None:
      return

    modname = type(self).__name__
    cleantopo: typing.Any = topology.cleanup_topology(topo)
    cleantopo._netlab_version = __version__
    if outfile == 'netlab.snapshot.yml':
      check_writeable('netlab.snapshot.yml')

    output = _files.open_output_file(outfile)

    for fmt in self.format:
      if fmt == 'nodefault':
        cleantopo.pop('defaults')
      elif fmt == 'noaddr':
        cleantopo.pop('addressing')
      else:
        try:
          result = eval(fmt,cleantopo) if fmt != '.' else cleantopo
        except Exception as ex:
          log.fatal(f'Error trying to evaluate {fmt}',more_data=str(ex))
          return
        cleantopo = result
        break

    is_structured = isinstance(cleantopo,Box) or isinstance(cleantopo,BoxList)
    if not is_structured and isinstance(cleantopo,(dict,list,set)):   # Expressions can return plain Python containers
      cleantopo = transform_sets(cleantopo)
      is_structured = True
    if not is_structured:
      r_fmt = 'str'
      r_txt = json.dumps(cleantopo,default=str) if modname == 'JSON' else f"{str(cleantopo)}\n"
    elif modname == 'YAML':
      r_fmt = 'yaml'
      r_txt = strings.get_yaml_string(cleantopo)
    else:
      r_fmt = 'json'
      r_txt = transform_sets(cleantopo).to_json(indent=2,sort_keys=True)

    if outfile != '-':
      output.write(r_txt)
      _files.close_output_file(output)
      log.status_created()
      print(f"transformed topology dump in {modname} format in {outfile}")
    else:
      if is_structured:
        strings.pretty_print(r_txt,r_fmt)
      else:
        print(r_txt)
