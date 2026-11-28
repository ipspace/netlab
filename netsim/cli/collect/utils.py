#
# Configuration collection utility functions
#

import argparse
import os
import pathlib
import re
import subprocess
import typing

from box import Box

from ...augment import devices as a_devices
from ...utils import log
from .. import error_and_exit, fs_cleanup


def collectable(nodeset: list, topology: Box) -> typing.Tuple[list,list]:
  """
  Return a list of devices from which the configuration can be collected. Generate
  warning for unsupported devices and exit if no feasible nodes are found.
  """
  n_miss: list = []
  n_list: list = []
  d_miss: set = set()
  defaults = topology.defaults

  for n in nodeset:
    ndata = topology.nodes[n]
    features = a_devices.get_device_features(ndata,defaults)
    if not features.get('initial.collect',False):
      d_miss.add(ndata.device)
      n_miss.append(n)
    else:
      n_list.append(n)

  if n_miss:
    log.warning(
      text='Cannot collect information from device(s) '+','.join(sorted(d_miss)),
      module='collect',
      more_data='Node(s): '+','.join(n_miss),
      doc_url='netlab/collect/#netlab-collect')

  if not n_list:
    error_and_exit(
      'Cannot collect information from any of the specified node(s), exiting',
      doc_url='netlab/collect/#netlab-collect')

  return (n_list,n_miss)

def create_output(path: str) -> None:
  """
  Cleans up and recreates the configuration collection directory
  """

  fs_cleanup([ path ])
  try:
    os.mkdir(path)
  except Exception as ex:
    log.fatal(f"Cannot create output directory {path}",more_data=str(ex))

  if not log.QUIET:
    log.info(f"Collecting configs into {path}")

def get_tarball_file(tarball: str) -> str:
  """
  Get the tarball name
  """
  if not '.tar' in tarball:
    tarball = tarball + '.tar.gz'
  return tarball

def create_tar(args: argparse.Namespace, run_dir: str) -> None:
  """
  Create tarball from the collected configurations
  """
  tarball = get_tarball_file(args.tar)
  if not args.quiet:
    log.section_header('Create',f'Creating tar archive {tarball}')

  if os.getcwd() != run_dir:
    if not args.quiet:
      log.status_green('CHANGED','')
      print(f'Changing current directory back to {run_dir}')
    os.chdir(run_dir)

  tar_flags = 'cf'
  if '.gz' in tarball:
    tar_flags += 'z'

  if log.VERBOSE:
    tar_flags += 'v'
  try:
    subprocess.check_call(['tar',tar_flags,tarball,args.output])
    if log.VERBOSE:
      print()
    log.info(f'Tarball {tarball} created from {args.output} config directory')
  except Exception as ex:
    log.fatal("Cannot start tar",more_data=str(ex))

  if args.cleanup:
    if not args.quiet:
      log.section_header('Cleanup','Removing temporary configuration directory')
    fs_cleanup([ args.output ],args.verbose)
    log.info(f'Config directory {args.output} removed')

def cleanup(contents: str, action: str, collect: Box) -> str:
  """
  Clean the contents gathered with 'action' command
  """
  lines = contents.split('\n')
  skip = collect.get(f'_{action}_skip',None)      # Do we have to skip a few lines?
  if skip:
    lines = lines[skip:]

  clean = collect.get(f'_{action}_clean',None)    # RE-based cleanup?
  if clean:
    cl_re = re.compile(clean)                     # Filter config lines with the specified RE
    lines = [ line for line in lines if not cl_re.search(line) ]

  return '\n'.join(lines)                         # Finally, convert lines back to config string

def save_config(filename: str, directory: str, contents: str) -> None:
  """
  Save the gathered configuration into specified directory/filename
  """
  if not contents.endswith('\n'):
    contents += '\n'
  try:
    o_file = pathlib.Path(directory) / filename
    o_file.write_text(contents)
    log.info(f'Collected {filename}: {len(contents)} bytes')
  except KeyboardInterrupt as ex:
    raise KeyboardInterrupt from ex
  except Exception as ex:
    log.error(f'Cannot create {filename}',module='collect',more_data=str(ex))
