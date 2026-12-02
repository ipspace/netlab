"""
Generic dynamic loadable module framework

The Callback class defines two methods:

* load: tries to load a more specific module
* call: tries to call named method with specified parameters
"""

import importlib
import inspect
import typing

from . import log


class Callback():

  @classmethod
  def find_class(self, module_name: str, abort: bool = False) -> typing.Optional[typing.Any]:
    if log.debug_active('loadable'):
      print("loading %s..." % module_name)
    try:
      module = importlib.import_module(module_name)
      members = sorted(inspect.getmembers(module),key=lambda m: getattr(m[1],'__module__',None) != module.__name__)
      for name,obj in members:                    # Prefer a class defined in the module over the imported classes
        if inspect.isclass(obj) and issubclass(obj,Callback):
          if log.debug_active('loadable'):
            print("... found %s " % obj)
          return obj
      return None

    except (ImportError, AttributeError) as ex:
      if abort:
        log.fatal("Failed to load specific module",more_data=str(ex))
      else:
        print(f"Failed to load specific module: {str(ex)}")
      return None

  def call(self, name: str, *args: typing.Any, **kwargs: typing.Any) -> typing.Any:
    method = getattr(self,name,None)
    if method:
      return method(*args, **kwargs)
    else:
      return None
