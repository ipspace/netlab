(netlab-up)=
# Start a Virtual Lab

**netlab up** is a high-level command that:

* Uses **[netlab create](create.md)** to create virtualization provider configuration file, transformed topology snapshot, and network automation configuration files (Ansible inventory).

```{tip}
You can skip this step and reuse existing configuration files with the `--snapshot` flag ([more details](netlab-up-restart));
```

* Checks the [virtualization provider](../providers.md) installation;
* Creates the lab management network ([more details](libvirt-mgmt))
* Starts the virtual lab using the [selected virtualization provider](topology-reference-top-elements);
* Performs provider-specific initialization ([more details](netlab-up-provider))
* Deploys device configurations with **[netlab initial](initial.md)** command unless it was started with the `--no-config` flag, or [reloads saved configurations](netlab-config-reload) if it was started with the `--reload-config` flag.

![netlab up functional diagram](up.png)

After configuring the lab with **netlab initial**, **netlab up** displays the [help **message** defined in the lab topology](topology-reference-top-elements).

You can also use the [CLI hooks](dev-cli-hooks) to [execute additional commands](dev-cli-hooks-up) during **netlab up** processing.

```eval_rst
.. contents:: Table of Contents
   :depth: 2
   :local:
   :backlinks: none
```

## Usage

You can use `netlab up` to create configuration files and start the lab, or use `netlab up --snapshot` to start a previously created lab or restart a lab after a server reboot ([more details](netlab-up-restart)) using the transformed lab topology stored in the `netlab.snapshot.pickle` snapshot file.

```text
usage: netlab up [-h] [--log] [-v] [-q] [--defaults [DEFAULTS ...]] [-d DEVICE]
                 [-p PROVIDER] [--plugin PLUGIN] [-s SETTINGS] [--no-config] [-r RELOAD]
                 [--no-tools] [--dry-run] [--fast-config] [--snapshot [SNAPSHOT]]
                 [--phase {pre-start,post-start}] [topology]

Create configuration files, start a virtual lab, and configure it

positional arguments:
  topology              Topology file or URL (default: topology.yml)

options:
  -h, --help            show this help message and exit
  --log                 Enable basic logging
  -v, --verbose         Verbose logging (add multiple flags for increased verbosity)
  -q, --quiet           Report only major errors
  --defaults [DEFAULTS ...]
                        Local topology defaults file
  -d DEVICE, --device DEVICE
                        Default device type
  -p PROVIDER, --provider PROVIDER
                        Override virtualization provider
  --plugin PLUGIN       Additional plugin(s)
  -s SETTINGS, --set SETTINGS
                        Additional parameters added to topology file
  --no-config           Do not configure lab devices
  -r RELOAD, --reload-config RELOAD
                        Reload saved configurations from specified directory
  --no-tools            Do not start the external tools
  --dry-run             Print the commands that would be executed, but do not execute
                        them
  --fast-config         Use fast device configuration (Ansible strategy = free)
  --snapshot [SNAPSHOT]
                        Use netlab snapshot file created by a previous lab run
  --phase {pre-start,post-start}
                        Execute only the steps before or after the provider start
                        command
```

```{tip}
* You can specify the lab topology with a URL. The contents from the specified URL will be downloaded, saved into `downloaded.yml`, and used as the lab topology ([more details](netlab-create-url)).
* The **netlab up** command supports comprehensive debugging implemented within the **[‌netlab create](netlab-create)** command. See **[‌netlab create](netlab-create)** documentation for more details.
* Do not use the `--fast-config` option with custom configuration templates that must be executed in a specific order. See **‌[netlab initial](netlab-initial-custom)** documentation for more details.
```

(netlab-up-conflict)=
## Conflict Resolution

**netlab up** command checks the netlab status file (default: `~/.netlab/status.yaml`) to verify that the current lab instance (default: `default`) is not running in another directory. You cannot start two copies of the same lab instance (even if they use different directories) due to potential management MAC/IP address overlap. If you want to run multiple lab instances on the same server, use the **‌[multilab](../plugins/multilab.md)** plugin.

**netlab up** command also uses the `netlab.lock` file in the current directory before invoking the **netlab create** process to ensure you cannot accidentally overwrite provider configuration files. If you want to resume a failed lab startup process (usually caused by VM timeouts), use the **netlab up --snapshot** command, which skips the **netlab create** process.

```{tip}
**netlab up --dry-run** command recreates the configuration files and cannot be used in a directory with a running lab. Use **netlab up --snapshot --dry-run** to display the commands used to start the lab.
```

(netlab-up-reload)=
## Reloading Saved Configurations

When started with the `--reload-config` flag, **netlab up** tries to load device configurations saved with a previous **netlab collect** command to the newly-started lab devices.

The process should work (relatively) flawlessly on traditional network devices that use a single configuration file. However, do keep in mind these caveats:

* Depending on the device's reload method, a saved device configuration either replaces the configuration the device had after the lab start (for example, Cisco IOS **configure replace**) or is merged with it.
* IP addresses (including management IP addresses) are hardcoded in the saved device configurations. Any change to the topology file, user defaults, system defaults, or **netlab up** CLI parameters can change device configurations. Restoring saved configurations after such a change will probably break the lab.

There are also numerous device-specific caveats:

* Only the FRRouting configuration is restored on Cumulus Linux and FRR. **netlab** executes initial device configuration on these devices to set up interfaces and enable FRRouting daemons.

(netlab-up-restart)=
## Restarting a Lab after a Server Reboot

You can use the `netlab up --snapshot` command to restart a lab after a server crash, power failure, or reboot. 

The command will power up the existing Vagrant virtual machines, recreate networking components, and restart the containers (including the [VM-in-container *vrnetlab* containers](clab-vrnetlab)).

The restarted virtual machines will start with the saved startup configuration (assuming you saved the configuration before the crash), allowing you to skip the initial configuration process with the `netlab up --snapshot --no-config` command.

_netlab_ cannot recreate the container configurations. While starting the lab, you can reload the configuration with the `netlab up --snapshot --reload` command if you previously collected it with the **[netlab collect](netlab-collect)** command.

(netlab-up-provider)=
## Provider-Specific Initialization

**netlab up** can execute provider-specific tasks before invoking the orchestration tool (*Vagrant* or *containerlab*) or after the virtual lab has been created

### Tasks executed before the lab is started

* When used with *clab* provider, **netlab up** creates Open vSwitch bridges or standard Linux bridges needed to implement multi-access networks.
* When used with *libvirt* provider, **netlab up** creates the *vagrant-libvirt* management network

### Tasks executed after the lab creation is completed

* When used with *libvirt* provider, **netlab up** sets the `group_fwd_mask` for all Vagrant-created Linux bridges to [enable LLDP passthrough](https://blog.ipspace.net/2020/12/linux-bridge-lldp.html).

(netlab-up-phase)=
## Starting the Lab Workload with an External Tool

**netlab up** starts the lab workload with the provider start command (for example, `containerlab deploy`) and executes the provider-specific tasks, [CLI hooks](dev-cli-hooks), and plugin hooks before and after it. If another tool starts the lab workload (for example, a lab management system that uses the containerlab Go library), use the `--phase` parameter to execute only the steps before or after the provider start command:

1. **netlab create** creates the provider configuration file (for example, `clab.yml`) and the snapshot file.
2. **netlab up --snapshot --phase pre-start** executes the steps before the provider start command. For example, it creates the bridges needed to implement multi-access networks and loads the kernel modules needed by the lab devices.
3. The external tool starts the lab workload from the provider configuration file.
4. **netlab up --phase post-start** executes the steps after the provider start command, including the traffic control settings, the [initial device configuration](netlab-initial), and the external tools.

Notes:

* **netlab up --phase post-start** always uses the transformed lab topology from the snapshot file, and fails if the pre-start phase did not start the lab in the current directory.
* **netlab up --phase** does not check the virtualization provider installation (the provider probes); the external tool starts the lab workload.
* The `--no-config`, `--reload-config`, `--fast-config`, and `--no-tools` flags change what the post-start phase does. Use the `--no-config` flag in the pre-start phase, too, to skip the checks of the software needed to configure the lab devices.
* You cannot use the `--phase` parameter with lab topologies that use more than one virtualization provider.
* Use **[netlab down --phase](netlab-down-phase)** to stop the lab.
