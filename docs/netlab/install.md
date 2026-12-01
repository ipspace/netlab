(netlab-install)=
# Install System Software

**netlab install** uses internal installation scripts to install nice-to-have Ubuntu software, Ansible and related networking libraries, or libvirt+vagrant.

The *ubuntu*, *libvirt*, and *containerlab* installation scripts run only on Ubuntu[^UT] and Debian[^DT]; the *ansible*, *netmiko*, and *grpc* installation scripts should run in any environment with **bash** and **pip3**.

## Usage

```text
netlab install -h
usage: netlab install [-h] [-v] [-q] [-y] [-u] [--all] [--dry-run]
                      [script ...]

Install additional software

positional arguments:
  script         Run the specified installation script

options:
  -h, --help     show this help message and exit
  -v, --verbose  Verbose logging
  -q, --quiet    Be as quiet as possible
  -y, --yes      Run the script without prompting for a confirmation
  -u, --user     Install Python libraries into user .local directory
  --all          Run all installation scripts
  --dry-run      Print the commands that need root privileges or install
                 software instead of executing them

Run "netlab install" with no arguments to get install script descriptions
```

```{tip}
* The installation scripts are tested on a fresh copy of Ubuntu/Debian VM. Don't expect miracles if you run them on a system with numerous custom-installed packages.
* Use **netlab install --dry-run** to display the commands an installation script would execute with **sudo**, the **pip** commands, and other commands that would change your system. The installation scripts still execute read-only commands (for example, **curl** to download repository keys or installation scripts).
* Running multiple installation scripts with **‌netlab install** or **netlab install --all** might fail on some Ubuntu distributions due to background processes locking the APT repository directory. If you experience that problem, execute multiple **‌netlab install** commands (one per installation script).
```

## Installation Scripts

* The *ubuntu* script installs Python3 development components that might be needed for Ansible installation, common tools like **git** and **sshpass**, and XML libraries.
* The *libvirt* script installs *libvirt* and supporting libraries/packages, *vagrant*, *vagrant-libvirt* plugin, and creates the *vagrant-libvirt* virtual network.

```{warning}
Ubuntu 26.04 introduced the Hardware Enablement (`-hwe`) version of `qemu-system-x86`. The installation script will try to detect that package and install the corresponding _libvirt_ packages if the `-hwe` package is present on your system.
```

* The *containerlab* script installs Docker Engine and *containerlab*.
* The *netmiko* script installs *paramiko* and *netmiko* libraries. While the same libraries are installed with the *ansible* script, this script helps you enable [netmiko-based configuration](platform-config-mode) on supported devices
* The *ansible* script uses **pip3** to install the latest version of Ansible, networking libraries (*netaddr, paramiko, netmiko*), text parsing libraries (*testfsm, ttp, ntc-templates*), and a few other utility libraries (*jmespath, yamllint, yq*)
* The *graph* script installs GraphViz and D2 software needed to generate graphs from _netlab_ topologies
* The *grpc* script installs gRPC Python libraries and Nokia Ansible collections (`nokia.srlinux` and `nokia.openconfig`) needed to configure Nokia SR Linux and Nokia SR OS.
* The *podman* script installs *podman*, its Docker-compatible CLI, and *containerlab*.
* The *upgrade* script upgrades the _netlab_ Python package (`networklab`) to the latest release. See [](netlab-install-upgrade) for details.

[^UT]: Tested on Ubuntu 24.04 and 26.04

[^DT]: Tested on Debian 12 (bookworm) and 13 (trixie)

You can display an up-to-date list of installation scripts with **netlab install** command:

```text
$ netlab install
┏━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Script       ┃ Installs                                          ┃
┡━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ ubuntu       │ Mandatory and nice-to-have Debian/Ubuntu packages │
│ libvirt      │ QEMU, KVM, libvirt, and Vagrant                   │
│ containerlab │ Docker and containerlab                           │
│ netmiko      │ Netmiko and Paramiko Python libraries             │
│ ansible      │ Ansible and prerequisite Python libraries         │
│ grpc         │ GRPC libraries and Nokia Ansible collections      │
│ graph        │ GraphViz and D2 software                          │
│ podman       │ Podman and containerlab                           │
│ upgrade      │ Latest netlab release (upgrade)                   │
└──────────────┴───────────────────────────────────────────────────┘
```

(netlab-install-python)=
## Python Package Installation

The installation scripts that install Python packages need the **pip3** command. Install it (for example, with `sudo apt-get install python3-pip`) before running them.

Unless you started the **netlab install** command in a Python virtual environment, it runs **pip3** as root. You can change that default with the `-u` option, asking **netlab install** to install Python packages into the `~/.local` directory.

Newer Python installations (including Ubuntu 22.04 and later) refuse to install Python packages outside a virtual environment. In these cases, **netlab install** asks the user for a confirmation and uses `--break-system-packages` **pip3** option to force user-wide or system-wide package installation:

![](install-warnings.png)

(netlab-install-upgrade)=
## Upgrading netlab

**netlab install upgrade** upgrades the `networklab` Python package in the same Python environment and directory it was installed into:

* It uses the Python interpreter running _netlab_, even when you start _netlab_ from a virtual environment that is not activated.
* It upgrades the package in the virtual environment, the `~/.local` directory, or the system directories, ignoring the `-u` option.
* It refuses to upgrade _netlab_ installed in development (editable) mode or running from a Git repository. Use **git pull** to upgrade those installations.

The *upgrade* script is not executed with **netlab install --all**, and it does not upgrade Ansible, *containerlab*, or other software installed with **netlab install**. Rerun the relevant installation scripts if the new _netlab_ release needs newer versions of that software.
