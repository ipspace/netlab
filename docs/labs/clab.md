(lab-clab)=
# Using Containerlab with *netlab*

[Containerlab](https://containerlab.dev/) is a Linux-based container orchestration system that creates virtual network topologies using containers as network devices. To use it:

* Use **[netlab install containerlab](../netlab/install.md)** on Ubuntu, or follow the [containerlab installation guide](https://containerlab.dev/install/) on other Linux distributions.
* Install network device container images or build vrnetlab containers from the device VM (VMware/qcow2/GNS3) images (see [](clab-images) for details).
* Create [lab topology file](topology-overview). Use `provider: clab` in the lab topology to select the *containerlab* virtualization provider.
* Start the lab with **[netlab up](netlab-up)**

```{warning}
You have to be a member of the `clab_admins` group to start a _containerlab_ lab, and a member of the `docker` group to use Docker containers. If you used **netlab install containerlab**, these group memberships are configured automatically; use the **sudo usermod -aG _group_ _user_** command to add additional users to these groups.
```

```eval_rst
.. contents:: Table of Contents
   :depth: 2
   :local:
   :backlinks: none
```

## Supported Versions

The latest _netlab_ release was tested with _containerlab_ version 0.83.0. That's also the version the **netlab install containerlab** command installs.

If needed, use ```sudo containerlab version upgrade``` to upgrade to the latest _containerlab_ version.

(clab-images)=
## Container Images

The lab topology file created by the **[netlab up](netlab-up)** or **[netlab create](netlab-create)** command uses these container images (use **netlab show images** to display the actual system settings). The images without a build recipe are automatically downloaded from a public registry.

```{features}
device:
  caveats: clab.get('docs_caveats')
features:
- title: Container image
  text: clab.image
- title: Build<br>recipe
  enabled: clab.get('build')
  link: clab.get('build_recipe') or clab.get('build')
  present: 🔗
  missing: ''
```

* Build the [BIRD](build-bird), [dnsmasq](build-dnsmasq), [VPP](build-vpp), and [Netscaler](build-netscaler) images with the **netlab clab build** command. BIRD and VPP FD.io build process supports configurable software releases.
* The Arista cEOS image has to be [downloaded and installed manually](ceos.md).
* Nokia SR OS and SR-SIM container images require a license; see also [vrnetlab instructions](https://containerlab.dev/manual/vrnetlab/).
* Follow Cisco's documentation to [install the IOS XRd container](build-iosxr-clab) (you have to change topology defaults to use Cisco IOS XRd vRouter), making sure the container image name matches the one _netlab_ uses (alternatively, [change the default image name](default-device-image) for the IOS XRd container).
* The Cisco 8000v containerlab image (once you manage to get it) has to be [installed](https://containerlab.dev/manual/kinds/c8000/#getting-cisco-8000-containerlab-docker-images) with the **docker image load** command.

Use [vrnetlab](https://github.com/srl-labs/vrnetlab) to [build VM-in-container images](clab-vrnetlab) for Catalyst 8000v, Cisco CSR 1000v, Cisco IOSv, Cisco IOS on Linux (including layer-2 image), Nexus 9300v, IOS XR, MikroTik RouterOS, Arista vEOS, IP Infusion OcNOS, Juniper vMX, vPTX, vQFX, and a few other devices.

```{tip}
[Labs as Code (Part 3)](https://routerjockey.com/labs-as-code-part-3/) by Tony Mattke is a step-by-step tutorial on building Cisco IOL and Juniper vJunos-router containers with _vrnetlab_.
```

```{warning}
* You might have to change the default loopback address pool when using _vrnetlab_ images. See [](clab-vrnetlab) for details.
* The _vrnetlab_ process generates container tags based on the underlying VM image name. You will probably have to [change the container image name](default-device-type) with the **‌defaults.devices._device_.clab.image** lab topology parameter ([more details](tutorial-release)).
```

(clab-kernel-modules)=
## Kernel Modules

Containers use the Linux kernel of your server. Network devices running as containers (for example, FRR, VyOS, or Linux hosts) thus need the host kernel modules to implement the data plane of some _netlab_ configuration modules[^SRLEOS]. Before starting the containers, **netlab up** uses **sudo modprobe** to load the kernel modules needed by the configuration modules used in your lab topology:

[^SRLEOS]: Nokia SR Linux and Arista EOS containers have their own dataplane implementations for MPLS, VXLAN, or SRv6.

{.table-wrap}
| Configuration module | Kernel modules |
|----------------------|----------------|
| [lag](module-lag) | bonding |
| [mpls](module-mpls), [sr](module-sr-mpls) | mpls_router, mpls_iptunnel |
| [vrf](module-vrf) | vrf |
| [vxlan](module-vxlan) | vxlan, udp_tunnel, ip6_udp_tunnel |
| [tunnel.gre](plugin-tunnel-gre) plugin | ip_gre, ip6_gre |

Some devices need additional kernel modules (for example, Cisco 8000v needs Open vSwitch); their [caveats](platform-caveats) describe the details. Devices that don't use the host kernel (containers with an independent dataplane implementation or virtual machines packaged in _vrnetlab_ containers) do not trigger the loading of kernel modules.

**netlab up** stops with the *Cannot load Linux kernel module* error when it cannot load a required kernel module. That usually happens when:

* Your Linux distribution does not include the kernel module. On Ubuntu, many networking kernel modules (including the MPLS ones) are in the `linux-modules-extra-$(uname -r)` package, which is installed by the **[netlab install ubuntu](netlab-install)** command. You could also try installing the `linux-generic` package and rebooting the server.
* You're running _netlab_ in an environment that cannot load kernel modules, for example, in GitHub Codespaces, in a container, or in an unprivileged LXC container. Load the kernel modules on the underlying host (if you can) or avoid the configuration modules that need them.
* You cannot use **sudo** to run commands as the root user.

You can load the missing kernel modules manually with **sudo modprobe _module_**; **netlab up** loads only the kernel modules that are not loaded yet. Use **lsmod** to display the loaded kernel modules.

## Containerlab Networking

(clab-bridges)=
### LAN Bridges

The **[netlab up](../netlab/up.md)** command automatically creates additional standard Linux bridges for multi-access network topologies.

You might want to use Open vSwitch bridges instead of standard Linux bridges (OVS interferes less with layer-2 protocols). After installing OVS, set **defaults.providers.clab.bridge_type** to **ovs-bridge**, for example:

```
defaults.device: cumulus

provider: clab
defaults.providers.clab.bridge_type: ovs-bridge

module: [ ospf ]
nodes: [ s1, s2, s3 ]
links: [ s1-s2, s2-s3 ]
```

### Interaction with iptables / netfilter

Linux bridges created by _netlab_ to support multi-access container networks are subject to the same security rules as all other Linux bridges on your server.

The `iptables` or [`nftables`](https://netfilter.org/projects/nftables/) policy rules do not apply to bridged traffic unless your server uses the **br_netfilter** module, which you can check with `lsmod|grep netfilter`. In a default setup of a typical Ubuntu server, the **br_netfilter** module would not impact IPv4 traffic but would block all IPv6 traffic. The default settings of other Linux distributions vary and may block all bridged traffic.

If your server uses the **br_netfilter** module, use `sudo sysctl net.bridge.bridge-nf-call-ip6tables=0` to turn off filtering of bridged IPv6 traffic (caution: this setting applies to the whole server). The `net.bridge.bridge-nf-call-iptables` parameter controls the filtering of bridged IPv4 traffic, and the `net.bridge.bridge-nf-call-arptables` parameter controls ARP. Alternatively, you could use `sudo nft add chain ip6 filter 'FORWARD { policy accept; }'` to change the default handling of IPv6 traffic from **drop all** to **permit all**.

```{warning}
Before changing the security settings of a server that is not a throwaway VM, please evaluate the broader impact of the changes you plan to make.
```

If you want to troubleshoot the setup of `nftables` on your system, use `sudo nft list table ip filter` or `sudo nft list table ip6 filter` (both Containerlab and Libvirt insert their own rules to handle various forwarding scenarios).

Finally, `sudo dropwatch -l kas` ([Ubuntu installation guide](https://snapcraft.io/install/dropwatch/ubuntu)) may help shed some light on where packets are being dropped.

(clab-network-external)=
### Connecting to the Outside World

Lab links are modeled as point-to-point *veth* links or as links to internal Linux bridges. If you want a lab link connected to the outside world, set **clab.uplink** to the name of the Ethernet interface on your server[^IFNAME]. The minimum *containerlab* release supporting this feature is release 0.43.0.

Example: Use the following topology to connect your lab to the outside world through `r1` on a Linux server that uses `enp86s0` as the name of the Ethernet interface:

```
defaults.device: cumulus
provider: clab
nodes: [ r1,r2 ]
links:
- r1-r2
- r1:
  clab:
    uplink: enp86s0
```

[^IFNAME]: Use **ip addr** or **ifconfig** find the interface name.

```{note}
In multi-provider topologies, set the **uplink** parameter only for the primary provider (specified in the topology-level **provider** attribute); netlab copies it to all secondary providers during the lab topology transformation.
```

### Containerlab Management Network

*containerlab* creates a dedicated Docker network to connect the container management interfaces to the host TCP/IP stack. You can change the management network parameters in the **addressing.mgmt** pool:

* **ipv4**: The IPv4 prefix used for the management network (default: `192.168.121.0/24`)
* **ipv6**: Optional IPv6 management network prefix (`fd00:df:1ab::/64` is configured on the management Docker network when this parameter is not set).
* **start**: The offset of the first management IP address in the management network (default: `100`). For example, with **start** set to 50, the device with **node.id** set to 1 will get the 51st IP address in the management IP prefix.
* **\_network**: The Docker network name (default: `netlab_mgmt`)
* **\_bridge**: The name of the underlying Linux bridge (default: unspecified, created by Docker)

(clab-mgmt-ip)=
### Container Management IP Addresses

*netlab* assigns an IPv4 (and optionally IPv6) address to the management interface of each container regardless of whether the container supports SSH access. That IPv4/IPv6 address is used by *containerlab* to configure the first container interface.

You can change a device management interface's IPv4/IPv6 address with the **mgmt.ipv4**/**mgmt.ipv6** node parameter *as long as the specified IPv4/IPv6 address is within the subnet specified in the **addressing.mgmt** pool*. However, it is recommended to use the **addressing.mgmt** pool **ipv4**/**ipv6**/**start** parameters to adjust the address range used for management IP addresses and rely on *netlab* to assign management IP addresses to containers based on [device node ID](node-augment).

```{warning}
* Every container must have an IPv4 or IPv6 management address.
* A management IPv4/IPv6 address must be within the corresponding **addressing.mgmt** prefix, and you cannot use an IPv4/IPv6 management address if the **addressing.mgmt** pool does not have an IPv4/IPv6 prefix.
```

(clab-network-mode)=
You can also set the **clab.network-mode** node parameter to *none* to disconnect a container from the management network. Use this setting in very large topologies (more than 1000 devices) to disconnect devices that don't run an SSH server from the management Linux bridge as a workaround for the *no more than 1024 interfaces per Linux bridge* limitation of the Linux kernel.

(clab-port-forwarding)=
### Port Forwarding

*netlab* supports container port forwarding -- mapping of TCP ports on the container management IP address to ports on the host. You can use port forwarding to access the lab devices via the host's external IP address without exposing the management network to the outside world.

```{warning}
Some containers do not run an SSH server and cannot be accessed via SSH, even if you set up SSH port forwarding.
```

Port forwarding is off by default and can be enabled by configuring the **defaults.providers.clab.forwarded** dictionary. Dictionary keys are TCP port names (ssh, http, https, netconf), and dictionary values are the starting forwarded port numbers for those protocols. *netlab* assigns a unique host port to every forwarded container port based on the start value and container node ID.

For example, when given the following topology...

```
defaults.providers.clab.forwarded:
  ssh: 2000

defaults.device: eos
nodes:
  r1:
  r2:
    id: 42
```

... *netlab* maps:
    
* SSH port on management interface of R1 to host port 2001 (R1 gets default node ID 1)
* SSH port on management interface of R2 to host port 2042 (R2 has static ID 42)

(clab-vrnetlab)=
## Using vrnetlab Containers

[_vrnetlab_](https://containerlab.dev/manual/vrnetlab/) is an open-source project that packages network device virtual machines into containers. The resulting containers have a launch process that starts **qemu** (KVM) to spin up a virtual machine. Running *vrnetlab* containers on a VM, therefore, requires nested virtualization.

Follow the [containerlab instructions](https://containerlab.dev/manual/vrnetlab/) to [build containers](https://containerlab.dev/manual/vrnetlab/#building-vrnetlab-images) from virtual machine images. You might also want to read the [step-by-step vrnetlab image-building tutorial](https://routerjockey.com/labs-as-code-part-3/) by Tony Mattke.

```{warning}
* Do not create device containers using the original _vrnetlab_ project. _netlab_ is using _containerlab_ and thus needs images built with the [_containerlab vrnetlab_ fork](https://github.com/srl-labs/vrnetlab) (see [containerlab documentation](https://containerlab.dev/manual/vrnetlab/) for more details).
* _vrnetlab_ is an independent open-source project. If it fails to produce a working container image ([example](https://github.com/srl-labs/vrnetlab/issues/231)), please contact them.
```

(vrnetlab-images)=
### Image Names

The *vrnetlab* build process generates container tags based on the underlying VM image name. You will probably have to [change the default _netlab_ container image name](default-device-type) with the **‌defaults.devices._device_.clab.image** lab topology parameter ([more details](topo-defaults)) or with the `netlab defaults devices._device.clab.image=_new_image_name_` command.

(vrnetlab-usernames)=
### Usernames and Passwords

Most *vrnetlab* containers start with an unconfigured virtual machine and download the initial device configuration (including usernames and passwords) through the emulated VM console port. The *vrnetlab* project currently uses **admin** as the default username and **admin** (or **admin@123**) as the default password.

While we're trying to keep _netlab_ default settings in sync with _vrnetlab_ code, you could experience a mismatch between what *vrnetlab* configures on a network device and what *netlab*  thinks it will do. In that case, change the _netlab_ defaults with:

```
$ netlab defaults devices._device_.clab.group_vars.ansible_user=_username_
$ netlab defaults devices._device_.clab.group_vars.ansible_ssh_pass=_password_
```

You can also use another _vrnetlab_ detail: most containers can use `USERNAME` and `PASSWORD` environment variables to specify the username/password of the admin user. You can set these variables using the node **clab.env.USERNAME** and **clab.env.PASSWORD** parameters. For example, use these node settings to have a custom username and password for a Cisco IOSv device:

```
provider: clab

nodes:
  rtr:
    device: iosv
    ansible_user: Frodo
    ansible_ssh_pass: Baggins
    clab.env.USERNAME: Frodo
    clab.env.PASSWORD: Baggins
```

To change the default *vrnetlab* username/password for a device (not a single node), set the **defaults.devices._device_.clab.env.USERNAME** and **defaults.devices._device_.clab.env.PASSWORD** parameters, for example:

```
$ netlab defaults devices.iosv.clab.env.USERNAME=Frodo
$ netlab defaults devices.iosv.clab.env.PASSWORD=Baggins
```

Note: if you change these settings to non-standard values, you also have to adjust *netlab* Ansible variables:

```
$ netlab defaults devices.iosv.clab.group_vars.ansible_username=Frodo
$ netlab defaults devices.iosv.clab.group_vars.ansible_ssh_pass=Baggins
```

(vrnetlab-internal-net)=
### Internal Container Networking

The packaged container's architecture requires an internal network. Traditionally, the [*vrnetlab* fork](https://github.com/srl-labs/vrnetlab) supported by *containerlab* used the IPv4 prefix 10.0.0.0/24 on that network and assigned IPv4 address 10.0.0.15 to the management interface, clashing with the *netlab* loopback address pool.

Fortunately, that fork also adds management VRF (and default route within the management VRF) to most device configurations, making the overlap between the *vrnetlab* internal subnet and the *netlab* loopback pool irrelevant. However, all VMs running within *vrnetlab* containers will have the same IP and MAC address on the management interface, potentially confusing any network management system you might use with your lab.

Recently, *vrnetlab* implemented **[Transparent Management](https://containerlab.dev/manual/vrnetlab/#management-interface)**, which configures the IPv4 address configured on the container management interface on the network device VM. This feature is controlled by the `CLAB_MGMT_PASSTHROUGH` container environment variable and is enabled for all _netlab_ devices for which _vrnetlab_ already implemented it by July 2026. If you want to enable this feature on other devices, set the **devices._device_.clab.node.env.CLAB_MGMT_PASSTHROUGH** [topology default parameter](topo-defaults) or **clab.env.CLAB_MGMT_PASSTHROUGH** node variable to **True**.

```{warning}
* Setting this environment variable to True for a *‌vrnetlab* container that does not implement the Transparent Management might result in an unreachable management interface.
* If a *vrnetlab* node is unreachable after **netlab up**, Transparent Management passthrough may be the cause. Either rebuild the Docker image with an up-to-date version of *vrnetlab*, or disable this passthrough for the affected node by setting `clab.env.CLAB_MGMT_PASSTHROUGH: "false"`.
```

The "management" VRF configured by most *vrnetlab* containers should eliminate the overlap between loopback and management IPv4 addresses. However, if you're still experiencing connectivity problems or initial configuration failures even after rebuilding the containers with the [latest vrnetlab version](https://github.com/srl-labs/vrnetlab), add the following parameters to the lab configuration file to change the _netlab_ loopback addressing pool:

```
addressing:
  loopback:
    ipv4: 10.255.0.0/24
  router_id:
    ipv4: 10.255.0.0/24
```

Alternatively, add the same settings to the [user defaults file](defaults-user-file).

(vrnetlab-wait)=
### Waiting for the VM

During the **netlab up** process, *containerlab* starts the containers and reports success. The virtual machines in those containers may take minutes to start, and until they're ready and have initial device configuration (including a management IP address and the SSH server configuration), _netlab_ cannot continue the initial configuration process.

The *vrnetlab* containers usually report their *health state*, changing from `starting` to `healthy` once the VM running inside the container is configured. _netlab_ checks the container health state[^CHS] and the SSH server availability[^CSSH] by default, but you can set the **defaults.providers.clab.healthy_timeout** [topology default](topo-defaults) to zero to disable the health check, or to the maximum time you expect the containers to need to become healthy if you're starting large topologies on an underpowered server.

[^CHS]: For containers that provide it

[^CSSH]: For containers that run the SSH server

However, having the *vrnetlab* containers in *healthy* state (the VMs have initial configuration) does not guarantee their SSH servers are ready. _netlab_ thus performs an additional "*is the device ready*" check during the initial configuration process: it attempts to establish an SSH session with the device and run a command[^NLCC]. The SSH session is retried until it succeeds or until **netlab_check_retries** (default: 20) times **netlab_check_delay** (default: 5) seconds expire (100 seconds with the default values). Each attempt takes up to **netlab_check_delay** seconds in case the TCP session is stuck in the SYN state.

[^NLCC]: Specified in the **netlab_check_command** variable; usually `show version`

The **netlab_check_retries** parameter is set higher in system defaults for virtual machines that are slow to boot (for example, **vjunos-router**), but if you're working on a slow system, you might have to increase it even further. Set the **netlab_check_retries** node variable to increase the number of retries for an individual node or set the **defaults.devices._device_.clab.group_vars.netlab_check_retries** variable to increase the number of retries for a specific device (see also [](topo-defaults) and [](defaults-user-file))

Alternatively, you could set the minimum wait time for container SSH servers (VM SSH servers are checked by Vagrant) with the **defaults.providers.clab.ssh_timeout** [topology default](topo-defaults).

Finally, if you have trouble starting very large topologies because of CPU usage spikes while containers or virtual machines boot, try [starting containers in batches](clab-batches).

## Advanced Topics

(clab-podman)=
### Podman Support

Containerlab supports [**docker** and **podman** containers](https://containerlab.dev/cmd/deploy/#runtime). You can specify the **podman** runtime with the **providers.clab.runtime** [topology default](topo-defaults), for example:

```
provider: clab
defaults.providers.clab.runtime: podman
```

```{warning}
* The _containerlab_ podman support is experimental. Don't expect miracles.
* Because *containerlab* runs as **root**, the *podman* containers it creates are not visible to regular users. To use the **podman** runtime, you MUST run **netlab** as **root**.
* We tested the basic *podman-with-containerlab* functionality on Ubuntu 26.04. We did not test advanced features like multi-provider labs.
```

To use `podman` runtime with `clab` provider, use the **netlab install podman** command on Ubuntu/Debian to install _podman_ and _containerlab_. On other Linux distributions, ensure that:

* You've enabled the _podman_ API
* The _podman_ management socket is available
* The _podman_ Docker compatibility package (usually `podman-docker`) is installed (the **docker** command must be available).

(lab-clab-binds)=
### Using File Binds

You can use **clab.binds** to map container paths to host file system paths, for example:

```
nodes:
- name: gnmic
  device: linux
  image: ghcr.io/openconfig/gnmic:latest
  clab:
    binds:
      gnmic.yaml: '/app/gnmic.yaml:ro'
      '/var/run/docker.sock': '/var/run/docker.sock'
```

```{tip}
You don't have to worry about dots in filenames: _netlab_ knows that the keys of the **‌clab.binds** and **‌clab.config_templates** dictionaries are filenames. They are not expanded into hierarchical dictionaries.
```

(clab-config-template)=
### Generating and Binding Custom Configuration Files

In addition to binding pre-existing files, _netlab_ can generate custom config files on the fly based on Jinja2 templates. For example, this is used internally to create the `/etc/hosts` file for the **frr** container image:

```
frr:
 clab:
  image: quay.io/frrouting/frr:10.7.1
  node:
    kind: frr
    config_templates:
      hosts: /etc/hosts:shared
```

In the above example, the `hosts.j2` Jinja2 template from the configuration file templates search path[^CFSP] is rendered into a file that is shared between all nodes (`shared` mode) and mapped into the `/etc/hosts` file within the container.

[^CFSP]: See [](dev-config-deploy-paths) for more details.

_netlab_ tries to locate the Jinja2 templates in the device-specific **paths.templates.dirs** directories[^CFTD]; the template file name is the dictionary key (for example, `hosts`) with the `.j2` suffix.

[^CFTD]: See [](change-search-paths) for more details.

For example, with the default path settings, the user-specified `hosts.j2` template could be in the `templates/frr` subdirectory of:

* The lab topology directory
* The current directory
* The `~/.netlab` directory or
* The `/etc/netlab` directory.

```{tip}
The template search path is based on directories existing at the time you run **‌netlab create** or **‌netlab up**. Creating new directories after that point will not change the search path.
```

You can use the ```clab.config_templates``` node attribute to add your own container configuration files[^UG], for example:

[^UG]: As the global provider parameters aren't copied into node parameters, use groups to specify the same configuration templates for multiple devices.

```
provider: clab

nodes:
  t1:
    device: linux
    clab:
      config_templates:
        some_daemon: /etc/some_daemon.cf
```

Faced with the above lab topology, _netlab_ creates ```node_files/t1/some_daemon``` from ```some_daemon.j2``` (found in the configuration template search path) and maps it to ```/etc/some_daemon.cf``` within the container file system.

### Jinja2 Filters Available in Custom Configuration Files

The custom configuration files are generated within _netlab_ and can use standard Jinja2 filters. If you have Ansible installed as a Python package[^HB], _netlab_ tries to import the **ipaddr** family of filters, making filters like **ipv4**, **ipv6**, or **ipaddr** available in custom configuration file templates.

```{warning}
Ansible developers love to restructure stuff and move it into different directories. This functionality works with two implementations of **ipaddr** filters (tested on Ansible 2.10 and Ansible 7.4/ Ansible Core 2.14) but might break in the future. We're effectively playing whack-a-mole with Ansible developers.
```

[^HB]: Installing Ansible with Homebrew or into a separate virtual environment won't work -- _netlab_ has to be able to import Ansible modules

(clab-other-parameters)=
### Using Other Containerlab Node Parameters

You can also change these *containerlab* parameters:

* **clab.kind** -- [containerlab device kind](https://containerlab.dev/manual/kinds/). Set in the system defaults for all supported devices; use it only to specify the device type for [unknown devices](platform-unknown).
* **clab.type** to set node type (used by Nokia SR OS and Nokia SR Linux).
* **clab.dns** to [configure DNS servers and search domains](https://containerlab.dev/manual/nodes/#dns)
* **clab.env** to [set container environment](https://containerlab.dev/manual/nodes/#env) (used to [set interface names for Arista cEOS](https://containerlab.dev/manual/kinds/ceos/#additional-interface-naming-considerations))
* **clab.exec** to execute a list of commands after the container has started. If you want to start shell scripts, use **clab.binds** or **clab.config_templates** to make those scripts available to the container
* **clab.license** to configure a license file for those platforms that require one
* **clab.ports** to [map container ports to host ports](https://containerlab.dev/manual/nodes/#ports)
* **clab.cmd** to [change the command of a container image](https://containerlab.dev/manual/nodes/#cmd).
* **clab.startup-delay** to make certain node(s) [boot/start later than others](https://containerlab.dev/manual/nodes/#startup-delay) (amount in seconds)
* **clab.stages** to execute additional commands during container deployment or to make containers wait on other containers.
* **clab.restart-policy** to set the [container restart policy](https://containerlab.dev/manual/nodes/#restart-policy)
* **clab.network-mode** to set the [network-mode](https://containerlab.dev/manual/nodes/#network-mode)

```{warning}
String values (for example, the command to execute specified in **clab.cmd**) are put into single quotes when written into the `clab.yml` containerlab configuration file. Ensure you're not using single quotes in your command line.
```

The complete list of supported Containerlab attributes is in the [system defaults](https://github.com/ipspace/netlab/blob/dev/netsim/providers/clab.yml#L22) and can be printed with the `netlab show defaults providers.clab.attributes` command.

To enable additional *containerlab* attributes in your lab topology, add them to the **defaults.providers.clab.attributes.node._keys** dictionary, for example:

```
provider: clab
defaults.providers.clab.attributes.node._keys:
  env:
  user: str
```

(clab-prefix)=
### Changing Container Names

By default, Netlab uses `clab` as the [containerlab naming prefix](https://containerlab.dev/manual/topo-def-file/#prefix),
which causes each container to be named `clab-{ topology name }-{ node name }`.

If you prefer plain node names (for example, to match DNS names used in your network), set the `defaults.providers.clab.lab_prefix`
to an empty string to remove both prefix strings, leaving just the node name as the container name.

Example:
```
netlab up topo.yml -s defaults.providers.clab.lab_prefix=""
```

```{warning}
*containerlab* uses `host`, `macvlan`, and `ipvlan` as special node names. You cannot use them as node names with the *clab* provider.
```

```{warning}
Do not change the containerlab lab prefix if you're using the **multilab** plugin to run multiple labs on the same
server.
```

(clab-batches)=
### Starting Containers in Batches

*containerlab* starts all containers in parallel. The resulting CPU overload might cause boot failures in large topologies. As a workaround, you can start containers in batches configured with the **defaults.providers.clab.batch_size** [topology default](topo-defaults) (an integer between 1 and 50). The batch size can also be specified in the `NETLAB_PROVIDERS_CLAB_BATCH__SIZE` environment variable.

Example:

```
provider: clab
defaults.device: frr
defaults.providers.clab.batch_size: 2

nodes: [ a,b,c,x,z ]
module: [ ospf ]

links: [ a-x, a-z, b-x, b-z, c-x, c-z ]
```

```{tip}
Please note that the `batch_size` is set artificially low to ensure this small lab topology generates three batches. Realistic `batch_size` depends on your hardware resources (CPU, memory) and VM type.
```

The containers are batched based on their order in **‌nodes** dictionary. You might want to adjust the node order to group containers with long start times (for example, Cisco Nexus OS or Junos virtual machines running in containers) into as few batches as possible. Alternatively, you could use the **clab.start_after** node parameter to start large nodes in sequence, for example:

```
provider: clab
nodes:
  sw1:
    device: nxos
  sw2:
    device: nxos
    clab.start_after: [ sw1 ]
```

Implementation details:

* The containerlab batch size is used behind the scenes to create the **clab.start_after** lists for all nodes started after the first batch.
* The **clab.start_after** list is transformed into the **clab.stages.create.wait-for** list to delay container creation until other containers have started
* The *wait-for stage* parameter used in the **wait-for** list is `healthy` for containers with defined healthchecks (mostly virtual machines running in containers) and `configure` (the post-deploy scripts are done) for other containers.

```{warning}
* The **‌clab.start_after** list can contain only nodes started as containers; you cannot use it to wait for virtual machines in a [multi-provider lab](labs-multi-provider).
* **‌start_after** and **‌stages** are advanced parameters that _netlab_ does not check for dependency cycles. *‌containerlab* detects them, though, and will refuse to start the lab if one is detected.
```

```{eval-rst}
.. toctree::
   :caption: Building and Installing Container Images
   :maxdepth: 1
   :hidden:

   arcos.md
   ceos.md
   bird.md
   dnsmasq.md
   iosxr-clab.md
   linux.md
   netscaler.md
   vpp.md
..
```
