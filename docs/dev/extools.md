(dev-extools)=
# Adding Custom External Tools to _netlab_

Some users might want to use _netlab_ with external management tools (example: Graphite, SuzieQ, Prometheus...). _netlab_ distribution includes a [small selection of tools](extools-list); this document describes how you can define additional tools.

External tools are defined in the **defaults.tools** dictionary. Tool names are dictionary keys; dictionary values are tool definitions.

:::{admonition} AI-Generated Content
:class: note

This documentation was partly written by AI and reviewed/edited by Ivan.
:::

You can set **defaults.tools._name_** parameter in a lab topology to define a custom tool you can use with your lab, or set **tools._name_** parameter in [user defaults file](defaults-user-file) to use a tool across multiple labs.

Each tool definition must contain the following parameters:

* **runtime**: default [runtime environment](dev-extools-runtime) (example: *docker*) 
* **config**: a list of actions needed to create configuration files
* **description**: a short description that is displayed by the **[netlab show tools](netlab-show-tools)** command.
* For every runtime environment, [commands](dev-extools-commands) used to start and stop the tool.

A tool definition can also contain:

* **plugin**: a plugin name or a list of plugins that have to be loaded whenever the tool is active ([more details](extools-plugin)).

A tool definition could contain any number of extra parameters used in the tool configuration templates or tool management commands ([more details](dev-extools-settings)).

## Configuration files

Tool configuration files are created in a tool-specific subdirectory of the current lab directory. For example, the *suzieq* configuration files are created in the *suzieq* directory.

```{warning}
_netlab_ does not map configuration files to container mount points; you have to use the `-v` parameter of the **‌docker run** command (or equivalent if you're using a different container orchestration tool) to map them into the tool container.
```

Tool-specific configuration files are created during the **netlab create** process using the **tools** output module (which becomes another default output module to use with **netlab create** or **netlab up**).

The **tools** output module iterates over the list of tools used by the current topology and executes actions specified in the tool-specific **config** list. Every entry in that list must contain the **dest** parameter (destination file name) and one of the following parameters:

* **template** -- filename of the source Jinja2 template.
* **render** -- the name of the custom format recognized by the [tool-specific Python module](dev-extools-module) (example in `netsim/tools/graphite.py`)

```{tip}
* The template file for a tool included with _netlab_ must be in the `netsim/tools/_toolname_` directory. Template files for user-defined tools can be in the `tools/_toolname_` directory within the lab directory or the user's home directory
* The value of the **render** parameter is passed to the tool-specific module and can be used to create different configuration files.
```

The following definition[^SQPV] creates the SuzieQ inventory file `suzieq/suzieq-inventory.yml` using the `netsim/tools/suzieq/suzieq.inventory.j2` template from the `networklab` Python package:

```
runtime: docker     # Default: start SuzieQ in a Docker container
config:
- dest: suzieq-inventory.yml
  template: suzieq.inventory.j2
```

[^SQPV]: The value of **defaults.tools.suzieq** parameter read from `netsim/tools/suzieq.yml` file

Similarly, the following definition[^GFPV] creates a Graphite configuration file using the `netsim.tools.graphite` module:

```
runtime: docker     # Default: start in a Docker container
config:
- dest: graphite-default.json
  render: graphite
```

[^GFPV]: The value of **defaults.tools.graphite**  parameter read from `netsim/tools/graphite.yml` file

(dev-extools-module)=
### Tool-Specific Python Modules

A configuration file with the **render** parameter is created by a tool-specific Python module. _netlab_ loads the `netsim.tools._toolname_` module (for example, `netsim/tools/graphite.py`) and uses the first class in it that is derived from the `_ToolOutput` class (defined in `netsim/tools/__init__.py`). The class must have a **write** method that returns the contents of the configuration file:

```python
from box import Box

from . import _ToolOutput

class MyTool(_ToolOutput):

  def write(self, topology: Box, fmt: str) -> str:
    ...
```

* The **fmt** parameter is the value of the **render** parameter, allowing a single module to create several configuration files.
* The **topology** parameter is the transformed lab topology. The tool parameters are not merged into it; use **topology.defaults.tools._toolname_** and **topology.tools._toolname_** to get them.
* _netlab_ looks for the tool-specific modules only in the `netsim/tools` directory of the _netlab_ Python package. User-defined tools have to use Jinja2 templates.

(dev-extools-templates)=
### Using Topology Values in Configuration File Templates

* The Jinja2 configuration file templates can use any lab topology parameter (example: use `{{ name }}` to get the lab topology name); use **netlab create -o yaml** to display the transformed topology data structure.
* Device group variables (example: **ansible_connection** or **ansible_ssh_user**) are copied into the node data for easier access. You can use these variables to generate access credentials, for example:

```
---
sources:
- name: netlab_ssh
  hosts:
{% for nn,nd in nodes.items() if nd.get('ansible_connection','ssh') == 'network_cli' %}
  - url: ssh://{{ nd.ansible_user }}:{{ nd.ansible_ssh_pass }}@{{ 
            nd.mgmt.ipv4|default(nd.mgmt.ipv6) }}:{{ nd.ansible_ssh_port or '22' }}/
{% endfor %}
```

* [Tool parameters](dev-extools-settings) are available as _toolname_._parametername_. For example, to access SuzieQ parameter X, use `{{ suzieq.X }}`.
* Jinja2 templates get the topology data as dictionaries and use the same [undefined variable handling](dev-templates-undefined) as the configuration templates. For example, you can use `nd.ansible_ssh_port|default('22')` or `nd.ansible_ssh_port or '22'`.

(dev-extools-settings)=
## Tool-Specific Settings

A tool definition can include any number of extra parameters that users can use to change the tool configuration files or tool management commands without changing the tool definition. For example, the SuzieQ tool definition (`netsim/tools/suzieq.yml`) contains the **namespace** parameter with its default value:

```
description: Multi-vendor network observability platform
runtime: docker     # Default: start in a Docker container
namespace: netlab_ssh   # SuzieQ namespace
```

The users can change the parameter value in the **tools._toolname_** dictionary in the lab topology, or in the **defaults.tools._toolname_** dictionary in the lab topology or the [user defaults](defaults-user-file):

```
tools:
  suzieq:
    namespace: mylab
```

_netlab_ merges the tool definition (**defaults.tools._toolname_**) with the **tools._toolname_** dictionary (the values in the lab topology take precedence) and makes the merged parameters available as **_toolname_._parameter_**:

* In the [configuration file templates](dev-extools-templates), for example, `{{ suzieq.namespace }}`
* In the [tool management commands](dev-extools-commands), for example, `{suzieq.namespace}`. You can also use the parameters defined in the runtime-specific dictionary (for example, **defaults.tools.suzieq.docker**), but the tool parameters take precedence over them.

**Notes:**

* _netlab_ does not validate the tool parameters. Define a default value for every parameter in the tool definition; a missing parameter is an undefined variable in the configuration templates, and is replaced with `{}` in the tool management commands.
* Use the **[q() function](dev-extools-quoting)** to insert parameters that could contain special characters (for example, passwords) into the tool management commands.
* Document the tool parameters in the tool documentation (`docs/extool/_toolname_.md` for the tools included with _netlab_) and add a short comment to the parameter in the tool definition.

(dev-extools-commands)=
## Tool Management Commands

The commands that have to be executed to start, stop, or connect to the tool are defined in a runtime-specific dictionary that can have the following keys:

* **up** -- command(s) executed as the last step of **netlab up** process to start the tool
* **message** -- text message to display after the **up** commands have been executed, or if **netlab connect** is used on a tool that has no **connect** command.
* **down** -- command(s) executed as the first step of **netlab down** process to stop the tool
* **connect** -- command(s) executed by **netlab connect** command to connect to the tool.
* **cleanup** -- command(s) executed during **netlab down --cleanup** to clean up tool-specific data (example: delete Docker volumes).

Each one of these parameters can be a string (execute a single command) or a list of one or more commands.

(dev-extools-runtime)=
### Runtime Environments

The runtime-specific dictionaries can have any name; the **runtime** parameter of the tool definition selects the default one. A runtime is valid when its dictionary contains the **up** command. The tools included with _netlab_ define only the *docker* runtime, but users can add other runtimes (for example, *local*, starting the tool on the Linux host) and select them with the **runtime** parameter:

```
tools:
  suzieq:
    runtime: local
    local:
      up: sq-poller -I suzieq/suzieq-inventory.yml >/dev/null 2>&1 &
      down: pkill -f sq-poller
```

### Using Topology Variables in Tool Commands

Each command is evaluated as a Python f-string using transformed topology data as the variables used in the f-string, allowing you to use (for example) `{name}_tool` as the name of a lab-specific Docker container. _netlab_ does no further processing of the commands; they have to include all the necessary parameters to map configuration files to containers or expose container ports.

For example, the following dictionary[^SQPV] defines commands needed to start or stop SuzieQ:

```
runtime: docker     # Default: start in a Docker container
docker:
  up:
    docker run --rm -itd --name '{name}_suzieq'
      {sys.docker_net}
      -v '{name}_suzieq':/parquet
      -v './suzieq':/suzieq
      netenglabs/suzieq-demo -c 'sq-poller -I /suzieq/suzieq-inventory.yml'
  connect:
    docker exec -it '{name}_suzieq' /usr/local/bin/suzieq-cli
  down:
    docker kill '{name}_suzieq'
  cleanup:
    docker volume rm '{name}_suzieq'
```

**Notes:**
* The **up** command uses **docker run** to start the container and maps the SuzieQ configuration directory and a lab-specific volume into container mount points. The `sys.docker_net` parameter is explained in the next section.
* SuzieQ container executes **bash** as the default command. Parameters of the **docker run** command are therefore Bash parameters.
* The **connect** command uses **docker exec** to execute another command in the same container (start SuzieQ CLI).
* The **docker exec** command specifies the full path to the **suzieq-cli** command because the default path in the SuzieQ container does not include `/usr/local/bin`.
* **cleanup** command deletes the volume created with the **docker run** command.

(dev-extools-quoting)=
### Quoting Values in Tool Commands

The tool commands are executed with **bash -c**, and _netlab_ does not escape the values inserted into the f-strings. Single quotes around a value (`'{name}_suzieq'`) are good enough for values that cannot contain special characters (for example, the lab name is always an identifier), but a value containing a single quote breaks the command or injects additional shell commands into it.

Use the **q()** function to shell-quote values that could contain any character, for example, user-supplied tool parameters like passwords. **q()** adds the quotes, so do not wrap its result in another pair of quotes:

```
docker run -d
  -e NETLAB_UI_AUTH={q(tools.netlab_ui.auth or defaults.tools.netlab_ui.auth)}
  ...
```

### Running External Tools with Lab Containers

External tools have to be connected to the same Docker network as the management interface of the lab containers. The default name of that network is `netlab_mgmt`, but it can change if you use the [multilab plugin](plugin-multilab).

_netlab_ prepares the `--network=_name_` parameter that you have to include with the **docker run** in the `sys.docker_net` topology variable. Include the `{sys.docker_net}` parameter in any **docker run** command if you want your containers to communicate with the lab devices over the management network.

### Removing Tool Configuration Directory

**netlab down --cleanup** removes the tool configuration directories, but fails to do so if the container creates additional files in that directory -- containers are often run as user **root**, and a regular user cannot remove files created by another user.

If your tool creates additional files in the tool configuration directory, add **sudo rm -fr *toolname*** as one of the **cleanup** commands.

(extools-plugin)=
## Tool Plugins

A tool definition can specify one or more [plugins](topo-plugins) in its **plugin** attribute (a string or a list of strings). _netlab_ adds these plugins to the list of lab plugins whenever the tool is active (specified in the **tools** dictionary of the lab topology or enabled with the **enabled** attribute). The plugins are found through the usual plugin search path and can modify any part of the lab topology, including the tool parameters and the tool management commands.

For example, the following tool definition loads the `my_tool` plugin:

```
plugin: my_tool
runtime: docker
docker:
  up: docker run ...
```

**Notes:**

* The tool management commands are built from the **defaults.tools._toolname_** dictionary merged with the **tools._toolname_** dictionary. A plugin should modify the tool parameters (for example, **tools._toolname_.docker.up**) in the **tools._toolname_** dictionary.
* The tools enabled by default are copied into the **tools** dictionary after the plugin **init** hook has been executed. Use the **pre_transform** or later hooks to modify tool parameters.
* The **plugin** attribute is evaluated before the plugins are loaded. A tool added to the lab topology by a plugin cannot load additional plugins.
* The users can disable the tool plugins with **tools._toolname_.plugin: []**.
* The tool plugins are executed during the lab topology transformation, even when the tools are not started (for example, with **netlab up --no-tools**).
