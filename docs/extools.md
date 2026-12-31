(tools-intro)=
# Integrating External Tools

Some user might want to use _netlab_ with external management tools (example: Graphite, SuzieQ, Prometheus...). _netlab_ can automatically generate the configuration files for these tools and start them as the last step in the **netlab up** process (after the lab has been configured).

The external tools started with _netlab_ can access the management network and the management interfaces of lab devices. If you need access to lab links start your tool as a [Linux container with a custom image](clab-linux).

```{warning}
* Tools are started as Docker containers. You have to run your labs on a Linux server with Docker to use external tools with _netlab_.[^DI]
* When using containers as lab devices _netlab_ connects tool containers to the lab management network and they get IPv4 addresses from the beginning of the management IPv4 prefix. Do not change [**addressing.mgmt.start** parameter](addressing.md) to a very low value when using external tools.
```

[^DI]: You can use **netlab install containerlab** to install Docker on a Ubuntu server.

## Using the External Tools

Adding a tool to the lab is as easy as adding an entry to the **tools** dictionary. For example, to start SuzieQ together with the lab, simple add the following two lines to the lab topology file:

```
tools:
  suzieq:
```

You can configure individual tools using parameters in the tool-specific dictionary ([details](dev-extools-settings)). Some of these parameters are system-defined, others are defined by the tool creator. System-defined parameters include:

* **runtime** -- execution environment. The tools included with _netlab_ support only the *docker* runtime (Docker container dynamically pulled from a container repository). If you want to start the tools on the Linux host, define *local* execution environment ([details](dev-extools-runtime)).
* **plugin** -- plugin(s) loaded whenever the tool is active ([details](extools-plugin)). Set it to an empty list to disable the plugins specified in the tool definition.

For the list of tool-specific parameters see the individual tool description.

(tools-enable-default)=
## Enabling Tools in User Defaults

You can change [user defaults](defaults-user-file) to start an external tool with every lab topology -- all you have to do is to set the **defaults.tools._toolname_.enabled** attribute to `True`.

For example, to use Graphite GUI with every lab you start, add the following line to `~/.netlab.yml` file:

```
tools.graphite.enabled: True
```

:::{tip}
As you can set a default parameter with an [environment variable](defaults-env), it's trivial to [start additional tools](https://blog.ipspace.net/2025/06/netlab-start-tools/) without changing the lab topology file: set the `NETLAB_TOOLS_toolname_ENABLED` to True, for example:

```
$ export NETLAB_TOOLS_GRAPHITE_ENABLED=True
```
:::

(extools-list)=
## Supported Tools

_netlab_ includes definitions for the following tools:

```eval_rst
.. toctree::
   :maxdepth: 1

   extool/graphite.md
   extool/suzieq.md
   extool/edgeshark.md
   extool/nso.md
   extool/nuts.md
   extool/network_xray.md
   extool/netlab-ui.md
```

It's relatively easy to add your own tools to the **defaults.tools** dictionary. Read [](dev-extools) for more details.
