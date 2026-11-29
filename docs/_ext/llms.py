"""
Sphinx extension that writes two files into the root of the HTML documentation:

* llms.txt (https://llmstxt.org/) -- an index of all documentation pages in the
  table-of-contents order, pointing to the Markdown sources Sphinx copies into _sources
* 404.html -- a copy of the rendered 404.md page. Without it, Cloudflare Pages (hosting
  netlab.tools) assumes a single-page application and returns the home page with
  HTTP status 200 for every unknown URL
"""

import os
import typing
import urllib.parse

from sphinx import addnodes

LLMS_FILE = 'llms.txt'
NOT_FOUND_DOC = '404'
NOT_FOUND_FILE = '404.html'

LLMS_HEADER = """# netlab

> netlab is a CLI tool that uses a high-level YAML lab topology to create, configure, and run virtual
> networking labs using virtual machines (libvirt/Vagrant) or containers (containerlab).

The links point to the MyST Markdown sources of the documentation pages. The rendered HTML
documentation is available at {base_url}

Start with the installation guide ({base_url}install/) or the Ubuntu installation
instructions ({base_url}install/ubuntu/)
"""

def source_url(app: typing.Any, docname: str) -> str:
  source = os.path.relpath(app.env.doc2path(docname),app.srcdir).replace(os.sep,'/')
  return f'{app.config.llms_base_url}_sources/{source}{app.config.html_sourcelink_suffix}'

"""
Recursively list a document and all documents included in its toctree(s)
"""
def list_docs(app: typing.Any, docname: str, depth: int, seen: set) -> list:
  if docname in seen or docname not in app.env.titles:
    return []

  seen.add(docname)
  title = app.env.titles[docname].astext()
  lines = [ f'{"  " * depth}- [{title}]({source_url(app,docname)})' ]
  for child in app.env.toctree_includes.get(docname,[]):
    lines.extend(list_docs(app,child,depth+1,seen))

  return lines

"""
Create llms.txt sections from the captioned toctrees of the root document
"""
def write_llms(app: typing.Any) -> None:
  env = app.env
  seen = { env.config.root_doc }
  text = LLMS_HEADER.format(base_url=app.config.llms_base_url)

  for toctree in env.get_doctree(env.config.root_doc).findall(addnodes.toctree):
    lines = []
    for _, ref in toctree['entries']:
      lines.extend(list_docs(app,ref,0,seen))
    if lines:
      text += f'\n## {toctree.get("caption") or "Documentation"}\n\n' + '\n'.join(lines) + '\n'

  with open(os.path.join(app.outdir,LLMS_FILE),'w') as output:
    output.write(text)

"""
Copy the rendered 404 page into the root of the HTML build. The web server returns it for
URLs at any depth, so we add a <base> element to make its relative links work
"""
def write_not_found(app: typing.Any) -> None:
  if NOT_FOUND_DOC not in app.env.found_docs:
    return

  page_file = app.builder.get_outfilename(NOT_FOUND_DOC)
  page_dir = os.path.relpath(os.path.dirname(page_file),app.outdir).replace(os.sep,'/')
  base_path = urllib.parse.urlparse(app.config.llms_base_url).path
  base_href = base_path if page_dir == '.' else f'{base_path}{page_dir}/'

  with open(page_file) as page:
    html = page.read()
  html = html.replace('<head>',f'<head>\n  <base href="{base_href}" />',1)
  with open(os.path.join(app.outdir,NOT_FOUND_FILE),'w') as output:
    output.write(html)

def write_files(app: typing.Any, exception: typing.Optional[Exception]) -> None:
  if exception is not None or app.builder.format != 'html':
    return

  write_llms(app)
  write_not_found(app)

def setup(app: typing.Any) -> dict[str, object]:
  app.add_config_value('llms_base_url','https://netlab.tools/','html')
  app.connect('build-finished',write_files)
  return {
    "version": "0.1",
    "parallel_read_safe": True,
    "parallel_write_safe": True,
  }
