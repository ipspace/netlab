(dev-phases)=
# netlab up and netlab down Phases

**netlab up** and **netlab down** execute a sequence of steps, and every step belongs to one or more *phases*. The phases allow a tool that starts or stops the lab workload itself (for example, a lab management system that uses the containerlab Go library) to use **netlab** for everything else, including the [CLI and plugin hooks](dev-cli-hooks).

:::{admonition} AI-Generated Content
:class: note

The draft of this documentation was written by AI.
:::

```eval_rst
.. contents:: Table of Contents
   :depth: 1
   :local:
   :backlinks: none
```

(dev-phases-up)=
## netlab up Steps

**netlab up** executes these steps:

{.table-wrap}
| Step | Executes | Phase |
|------|----------|-------|
| **probe** | `pre_probe` hooks, provider probes | probe |
| **config-check** | Configuration software check | config |
| **prepare** | Prepare the virtualization providers | all |
| **pre-start** | Image check, lab status and conflict check, `netlab.lock` file, `pre_start_lab` hooks | pre-start |
| **provider-pre-start** | Provider status, `pre_start_`*provider* hooks, provider **pre_start_lab** call | pre-start |
| **provider-start** | Provider start commands | start |
| **provider-post-start** | Provider **post_start_lab** call, `post_start_`*provider* hooks, provider status | post-start |
| **post-start** | Traffic control, `post_start_lab` hooks | post-start |
| **initial** | Initial device configuration or [saved configuration reload](netlab-up-reload) | config |
| **tools** | External tools | tools |
| **done** | Lab status, `netlab.lock` timestamp, warnings, usage statistics | post-start |
| **validate** | **netlab validate** | validate |

The provider steps are executed for every virtualization provider, starting with the primary one. Before the provider steps of a secondary provider, **netlab up** recreates its configuration file (when needed).

Without the `--phase` parameter, **netlab up** executes all phases apart from **validate**. The `--no-config` flag removes the **config** phase, the `--no-tools` flag removes the **tools** phase, and the `--validate` flag adds the **validate** phase.

(dev-phases-down)=
## netlab down Steps

**netlab down** executes these steps:

{.table-wrap}
| Step | Executes | Phase |
|------|----------|-------|
| **request** | Lab status | pre-stop |
| **probe** | Provider probes | probe |
| **tools** | Stop external tools | tools |
| **prepare** | Prepare the virtualization providers | all |
| **pre-stop** | `pre_stop_lab` hooks | pre-stop |
| **provider-pre-stop** | Provider status, `pre_stop_`*provider* hooks, provider **pre_stop_lab** call | pre-stop |
| **provider-stop** | Provider stop command | stop |
| **provider-post-stop** | Provider **post_stop_lab** call, `post_stop_`*provider* hooks | post-stop |
| **post-stop** | `post_stop_lab` hooks | post-stop |
| **cleanup** | `pre_cleanup` hooks, tool configuration cleanup, configuration file cleanup, `post_cleanup` hooks | cleanup |
| **done** | Remove the lab status (unless the lab instance is running in another directory) and the `netlab.lock` file | post-stop |

The provider steps are executed for every virtualization provider, starting with the secondary ones. When the provider probes fail, **netlab down --force** skips the steps up to **cleanup**. **netlab down** stops at the first failing provider unless you use the `--force` flag.

Without the `--phase` parameter, **netlab down** executes all phases apart from **cleanup**. The `--cleanup` flag adds the **cleanup** phase.

(dev-phases-select)=
## Selecting the Phases

The hidden `--phase` parameter of **netlab up** and **netlab down** takes a comma-separated list of phases. The command executes the steps of those phases (in the order of the above tables) and nothing else. You cannot combine the `--phase` parameter with the flags that change the default phases (`--no-config`, `--no-tools`, `--validate`, `--cleanup`); the other flags (for example, `--reload-config` or `--force`) work as usual.

Notes:

* **netlab up** and **netlab down** always load the lab topology (or the snapshot file) and check the lab instance. The **prepare** step is executed in every phase.
* You can split the provider steps only in a lab with a single provider. With more than one provider, the provider phases (**pre-start**, **start**, and **post-start**, or **pre-stop**, **stop**, and **post-stop**) must be executed together.

(dev-phases-external)=
## Starting the Lab Workload with an External Tool

A tool that starts the lab workload itself executes the steps before and after the provider start command with **netlab up**:

```
netlab create
netlab up --snapshot --phase pre-start
# The tool starts the lab workload from clab.yml
netlab up --snapshot --phase post-start,config,tools
```

With *containerlab*, the **pre-start** phase creates the bridges needed for multi-access links and loads the kernel modules needed by the lab devices. The second **netlab up** command checks the configuration software, executes the steps after the provider start command, configures the lab devices, and starts the external tools. It needs the `--snapshot` flag; without it, **netlab up** would find a lab that is already running in the current directory.

The tool uses **netlab down** to execute the steps before and after the provider stop command:

```
netlab down --phase tools,pre-stop
# The tool stops the lab workload
netlab down --phase post-stop
```

The **post-stop** phase removes the bridges (with *containerlab*), the lab status, and the `netlab.lock` file. Add the **cleanup** phase to remove the configuration files.

The `tests/platform-integration/cli/14-phases.yml` integration test starts and stops a lab in this way.
