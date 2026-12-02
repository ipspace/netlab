(dev-new-devices)=
# Contributing New Devices

Adding new devices to *netlab* shouldn't be too hard:

* [Figure out the device image to use](#device-images)
* [Create device settings file](dev-device-parameters) including [Ansible variables](#using-your-device-with-ansible-playbooks)
* Add [Ansible task lists](#configuring-the-device) to deploy and fetch device configurations
* Add [initial](#initial-device-configuration)- and [module-specific](#configuration-modules) configuration templates
* [Test and document your work](#test-your-changes)

[Adding support for a new virtualization provider](#adding-an-existing-device-to-a-new-virtualization-provider) to an existing device is even simpler.

```eval_rst
.. contents:: Table of Contents
   :depth: 2
   :local:
   :backlinks: none
```

## Device Images

*netlab* supports two VM/container virtualization providers: *Vagrant* to run *libvirt/KVM* VMs, and *containerlab* to run Docker container images. 

If you can create a Vagrant box for the network device you want to use, or get a Docker container, it makes sense to proceed. Otherwise, yell at your vendor.

In this step, you should have a repeatable *build my box* recipe. It's perfectly understandable that one might have to register at a vendor web site to download a container or a Vagrant box, or the images used to build a Vagrant box. Asking the potential users to "_contact the account team_" is not[^1].

Please publish the recipe (it's OK to add it to *netlab* documentation under *install* directory) before proceeding. We want to have repeatable installation instructions ;)

[^1]: That was one of the reasons ArcOS was taken off the list of supported platforms.

(dev-device-parameters)=
## Device Parameters (System Settings)

After building a Vagrant box or a container, you have to integrate it with *netlab*. Start with *device name*:

* Device name should not be too long (up to 16 characters is still OK) and should contain alphanumeric characters, but no special characters or blanks.
* Check the [list of supported platforms](../platforms.md) for existing device names.

After you decided what *device name* to use, create `<device-name>.yml` file in `netsim/devices` directory. You'll use that file to store device parameters.

The device parameters will have to include ([more details](device-box.md#adding-new-device-settings)):

* Device **description** -- a short string describing the device
* Device caveats (**device_caveats**) -- **true** or the anchor of the [device caveats](platform-caveats) section (when it's not `caveats-<device-name>`). The [list of supported devices](platform-devices) displays a link to the caveats next to the device name. If the VM and container versions of your device need separate rows in that list (for example, Arista vEOS and cEOS), set the **docname** and **device_caveats** parameters in the **libvirt** and **clab** dictionaries.
* Interface name template (**interface_name**), including `{ifindex}` to insert interface number.
* The number of the first interface (**ifindex_offset**) if it's different from 1. Sometimes the data plane interfaces start with zero, sometimes they start with 2 because the management interface is interface 1.
* Name of the management interface (**mgmt_if**) if it cannot be generated from the interface name template (some devices use `mgmt0` or similar). This is the interface Vagrant uses to connect to the device via SSH.
* Loopback interface name (**‌loopback_interface_name**), optionally including `{ifindex}` to insert loopback interface number.
* [Image name or box name](device-box.md#adding-new-device-settings) for every supported virtualization provider.

Here's the device parameters file for the dummy device (`none.yml`):

```
interface_name: eth{ifindex}
loopback_interface_name: Loopback{ifindex}
libvirt:
  image: none
clab:
  image: none
external:
  image: none
group_vars:
  ansible_connection: paramiko_ssh
  ansible_network_os: none
```

Some devices use different interface names for VMs and containers. Specify provider-specific parameters in `<provider>.parameter` settings. For example, Arista vEOS and cEOS have different management interface names:

```
interface_name: Ethernet{ifindex}
description: Arista vEOS
mgmt_if: Management1
loopback_interface_name: Loopback{ifindex}
clab:
  mgmt_if: Management0
```

Network OS containers could also use interface names that are different from the names of the underlying Linux interfaces. For example, Arista cEOS uses **EthernetX** in device configuration to refer to Linux interface **ethX**. To deal with such a device, specify Linux (container) interface name in **clab.interface.name** parameter:

```
interface_name: Ethernet{ifindex}
description: Arista vEOS
clab:
  interface:
    name: et{ifindex}
```

Finally, you can specify node attributes that are copied into node data in the **node** dictionary. If you want to specify provider-specific node parameters, use **_provider_.node** dictionary. For example, containers require the **clab.kind** attribute and Arista cEOS requires an extra environment variable:

```
interface_name: Ethernet{ifindex}
description: Arista vEOS
clab:
  node:
    kind: ceos
    env:
      INTFTYPE: et
```

After creating the device parameters file, you'll be able to use your device in network topology and use **netlab create** command to create detailed device data and virtualization provider configuration file.

(dev-device-features)=
### Device Features

Device parameters file can also include numerous *features*. The following features control the initial device configuration; additional features are described in the developer documentation for individual modules.

* **features.initial.system_mtu** -- The device supports system MTU settings
* **features.initial.generate_mac** -- Optional list of interface types that need configured MAC addresses. Recognized values are **ethernet** and **svi**. See Cisco IOSvL2 and EOS device definitions and configuration templates for more details.
* **features.initial.min_mtu** -- The minimum IPv4 MTU supported by your device (the minimum IPv6 MTU cannot be lower than 1280)
* **features.initial.max_mtu** -- The maximum MTU supported by your device (the maximum MTU cannot be higher than 9216)
* **features.initial.min_phy_mtu** -- The minimum physical MTU that can be configured on your device (many devices won't accept the physical MTU lower than 1500 bytes).
* **features.initial.mgmt_vrf** -- The device uses a management VRF and can have [two default routes](node-router-host) (management and global) when [running as a host](node-attributes).
* **features.initial.ipv4.unnumbered** -- The device supports unnumbered IPv4 interfaces. The IP address of the primary loopback interface should be used as the IPv4 address of those interfaces.
* **features.initial.ipv6** -- Set this feature to **false** if your device (or its initial configuration template) cannot configure IPv6 interface addresses. _netlab_ reports an error (that can be disabled with the **defaults.warnings.nodes.ipv6** setting) when such a device has IPv6 addresses on the loopback or any other interface. A device without this feature or with **features.initial.ipv6** dictionary (see below) is assumed to support IPv6 addresses.
* **features.initial.ipv6.lla** -- The device supports IPv6 interfaces using just link-local addresses.
* **features.initial.ipv6.use_ra** -- The device (when running as a host) listens to IPv6 RA messages to generate a default route
* **features.initial.ra** -- The device implements [IPv6 RA parameters](links-ra) (see [](dev-initial-ra)). _netlab_ copies the link **ra** attributes only into routers with this feature, reports an error when an interface of a router without this feature has **ra** attributes, and warns the user when no router attached to a link with **ra** attributes supports them.
* **features.initial.hosts** -- Set this feature to **false** if your initial configuration template does not configure the static hosts table (the names and addresses of other lab devices). This feature is not checked; it is used only in the [supported features tables](dev-features-tables). A device without this feature is assumed to configure the static hosts table.
* **features.initial.lldp** -- Set this feature to **false** if your initial configuration template does not enable LLDP (and LLDP is not enabled by default on your device). This feature is not checked; it is used only in the [supported features tables](dev-features-tables). A device without this feature is assumed to run LLDP.
* **features.initial.bandwidth** -- The device's initial configuration template configures interface bandwidth. _netlab_ warns the user (the warning can be disabled with the **defaults.warnings.nodes.bandwidth** setting) when a device without this feature has interfaces with the **bandwidth** attribute.
* **features.initial.mtu** -- Set this feature to **false** if your initial configuration template does not configure interface MTU. This feature is not checked; it is used only in the [supported features tables](dev-features-tables). A device without this feature is assumed to configure interface MTU.
* **features.initial.caveats.lldp**, **features.initial.caveats.loopback**, **features.initial.caveats.extra_loopbacks**, **features.initial.caveats.bandwidth**, **features.initial.caveats.mtu** -- **true** or the anchor of the [caveats](platform-caveats) section describing the limitations of the LLDP, loopback interface, additional loopbacks, interface bandwidth, or MTU configuration (used only in the [supported features tables](dev-features-tables))
* **features.initial.roles** -- The list of roles a device can have (default: `[ router ]`)
* **features.initial.collect** (bool) -- netlab knows how to collect device configuration (default: False). When this feature is set, the device MUST have the `fetch-config` tasklist.
* **features.initial.reload** (bool or `custom`) -- netlab can reload the complete saved device configuration after starting the lab (default: False). When set to `True`, the saved configuration is deployed like a custom configuration template (using the [device configuration method](platform-config-mode) or the `deploy-config` tasklist) and merged with the running configuration. Set it to `custom` if your device requires a different approach (for example, **configure replace** command) implemented in the `reload-config` tasklist; the saved configuration is then deployed with the **reload-config.ansible** playbook. Devices with the **features.netmiko.reload** feature use *netmiko* to reload the configuration regardless of this setting ([more details](dev-config-netmiko-reload)).
* **features.initial.normalize** -- The device needs the configuration normalization step before the initial configuration is applied to any devices in the lab. Usually used for devices that act as simple bridges when started (Arista cEOS, Cisco IOLL2). When this feature is set, the device MUST have the `normalize` template.
* **features.groups** -- The groups this device belongs to. You can set this feature to [`[ unprovisioned ]`](group-special-names) for devices that _netlab_ cannot configure yet. Don't forget to remove the **unprovisioned** group once you implement the Ansible [device configuration task list](dev-new-devices-configure).

```{tip}
Please note that the MTU used by netlab is always the layer-3 MTU. If your device expects layer-2 MTU configuration, add the size of the layer-2 header to the interface **mtu** variable.
```

All device features are optional; a lack of a feature indicates the device does not support it (there is no need to set a feature to *False* unless you're [overriding an inherited value](dev-device-inheritance)).

Provider-specific features (**_provider_.features**) are merged with the device features. Set a module to *False* in provider-specific features (for example, `clab.features.vrf: False`) if the device does not support that module with the specified provider.

For example, an Arista EOS device can use system-wide MTU and supports unnumbered IPv4 and LLA-only IPv6 interfaces:

```
loopback_interface_name: Loopback{ifindex}
features:
  initial:
    system_mtu: True
    ipv4:
      unnumbered: True
    ipv6:
      lla: True
```

```{tip}
To display the actual features of a device, use the **‌netlab show defaults devices._device_.features** command. The features can also be displayed with other [show commands](netlab-show).
```

(dev-device-roles)=
### Device Roles

Most devices act as routers (the default behavior); some behave as [hosts](node-router-host) (devices that use static routes, do not have to run routing protocols, and do not forward packets between interfaces) or support more than one role.

Devices that support roles other than **router** MUST have the list of supported roles defined in the **features.initial.roles** device parameter. They should also have the **role** device parameter set to the desired default behavior to simplify the device configuration templates[^RC]

```{warning}
Devices running as hosts MUST also support the **‌routing** configuration module (Linux hosts are an exception [handled in the `linux.py` device quirk](https://github.com/ipspace/netlab/blob/dev/netsim/devices/linux.py#L17)) and configure static routes from the **‌routing.static** node data structure.
```

[^RC]: The **role** device parameter is copied into the node data, ensuring the **role** variable is always defined in configuration templates.

For example, Linux nodes can be only hosts:

```
role: host
features:
  initial:
    roles: [ host ]
```

Arista EOS switches can be hosts or routers (default: router):

```
role: router
features:
  initial:
    roles: [ host, router ]
```

(dev-device-inheritance)=
### Device Setting Inheritance

If you're adding a new device that is very similar to another device (example: Cisco IOSv/CSR1KV or Juniper vSRX/vMX/vPTX) use _device setting inheritance_:

* Specify new device as a subtype of an existing device with the **parent: _device_** setting.
* Specify modified device parameters in the new device's YAML configuration file.
* Set parameters that exist on the parent device but do not exist on the child device to `None` by specifying an empty value in the YAML file.

For example, Cisco CSR 1000v supports unnumbered IPv4 interfaces (IOSv does not) but does not support all VLAN modes that can be implemented in IOSv. It also uses different interface names and supports SR-MPLS and VXLAN.

The changes between the two devices are described with the following YAML data structure:

```yaml
description: Cisco CSR 1000v
parent: iosv
interface_name: GigabitEthernet{ifindex}
ifindex_offset: 2
libvirt:
  image: cisco/csr1000v
group_vars:
  netlab_device_type: csr
features:
  initial:
    ipv4:
      unnumbered: true
  isis:
    unnumbered:
      ipv4: true
  sr: true
  vlan:
    model: switch
    svi_interface_name: BDI{vlan}
    mixed_trunk:
    native_routed:
    subif_name:
  vxlan: true
```

(dev-devices-provider-inheritance)=
### Provider Setting Inheritance

A virtualization provider that uses the devices of another provider (for example, a provider that runs containerlab labs in a different environment) can inherit their device settings with the **parent: _provider_** setting in its YAML file. The device settings for the child provider are the device settings for the parent provider merged with the device settings for the child provider, so a device can override the inherited settings in the _child-provider_ dictionary. For example, a device could use a different container image with a child provider:

```yaml
clab:
  image: quay.io/frrouting/frr:10.7.1
  node:
    kind: linux
child_provider:
  image: registry.example.com/frr:10.7.1
```

A device can remove an inherited setting by setting it to *null* in the _child-provider_ dictionary.

_netlab_ processes the provider setting inheritance after the device setting inheritance; the device settings for the parent provider already include the settings inherited from the parent device. The device settings for the child provider therefore take precedence over the settings inherited from the parent device for the parent provider: if a device sets the image for the child provider, a device using it as its parent device can change the child provider image only in its _child-provider_ dictionary.

Only the device settings are inherited. The child provider has to define its own provider settings (for example, the configuration template, the **start** and **stop** commands, or the node attributes), and it can't be used in a multi-provider topology unless the primary provider lists it as a secondary provider.

The inherited node settings are copied into the _child-provider_ dictionary of the nodes using the child provider (for example, **node.child_provider.kind**), so the [device quirks](dev-device-hooks) and the provider configuration templates must use the node provider instead of the parent provider name to access them. The provider configuration templates get the name of the provider that creates the configuration file in the **current_provider** variable and use it to access the provider node data (for example, `n[current_provider]` in **clab.j2**), so they also work when they create the configuration file of a child provider.

A child provider can reuse the code of its parent provider by subclassing the parent provider class; the containerlab provider methods use the node data and select the nodes of the provider they're called for. When searching for the provider templates (the provider configuration template and the configuration files mapped into the nodes, for example, the FRR `/etc/hosts` file), _netlab_ adds the parent provider template directories after the child provider template directories. The child provider therefore needs only the templates it changes; its templates replace the parent provider templates with the same relative path (for example, `frr/hosts.j2`).

The child provider also uses the provider-specific configuration templates of its parent providers. When searching for a device configuration template or a custom configuration template, _netlab_ tries the template names that contain the node provider (for example, `vlan/linux-c9s.j2`) with the names of its parent providers (`vlan/linux-clab.j2`) before trying the next template name (`vlan/linux.j2`).

(dev-device-plugin)=
### Device Plugins

A device definition can specify one or more [plugins](../plugins.md) in its **plugin** attribute (a string or a list of strings). _netlab_ adds these plugins to the list of lab plugins whenever a lab topology uses the device. The plugins are found through the usual plugin search path and can modify any part of the lab topology.

For example, the [KinD cluster](plugin-kind) device uses the following definition to load the `kind` plugin:

```yaml
description: Kubernetes in Docker (KinD) cluster
parent: linux
plugin: [ kind ]
```

**Notes:**

* The **plugin** attribute is evaluated before the plugins are loaded and before the group parameters are copied into nodes. _netlab_ loads the plugins of devices specified in nodes, [groups](topo-groups), default groups (**defaults.groups**), [topology components](../components.md), component nodes, and include requests, and the plugins of the default device (**defaults.device**) if at least one node does not have a **device** attribute. _netlab_ might thus load plugins of devices that are not used in the lab topology (for example, devices specified in unused components or default groups).
* The **plugin** attribute is inherited from the parent device. Set it to an empty list to disable the plugins specified in the parent device.
* Lab users can disable the device plugins with **defaults.devices._device_.plugin: []**.

## Vagrant Template File

If you'll use a Vagrant box to start the network device as a VM, you have to add a template that will generate the part of *Vagrantfile* (or *containerlab* configuration file) describing your virtual machine. See `netsim/templates/provider/...` directories for more details.

(dev-devices-ansible-vars)=
## Using Your Device with Ansible Playbooks

If you want to configure your device with **[netlab initial](../netlab/initial.md)** or **[netlab config](../netlab/config.md)**, or connect to your device with **[netlab connect](../netlab/connect.md)**, you'll have to add Ansible variables that will be copied into **group_vars** part of the Ansible inventory. Add those variables into the **group_vars** part of your device parameter file.

The Ansible variables should include:

* `ansible_connection` -- use **paramiko** for SSH access; you wouldn't want to be bothered with invalid SSH keys in a lab setup, and recent versions of Ansible became somewhat inconsistent in that regard.

* `ansible_network_os` -- must be specified if your device uses **network_cli** connection. 

* `netlab_device_type` or `ansible_network_os`[^DTP] is used to select the configuration task lists and templates used by **[netlab initial](../netlab/initial.md)**, **[netlab config](../netlab/config.md)**, and **[netlab collect](../netlab/collect.md)** commands. Use `netlab_device_type` when you're creating different devices running the same operating system (example: Juniper vSRX and vMX both run Junos).

* `ansible_user` and `ansible_ssh_pass` must often be set to the default values included in the network device image.

* `netlab_container` tells device quirks and configuration templates whether the device runs as a container (sharing the host kernel) or as a virtual machine (including a virtual machine in a vrnetlab container). Set it to `True` in the provider-specific group variables (for example, `clab.group_vars`) of true containers. Users can change it in node data, either directly or through [group node data](topo-groups) (`groups._name_.netlab_container`), but not with group **vars**, which are used only in the Ansible inventory.

[^DTP]: `netlab_device_type` takes precedence over `ansible_network_os`.

For example, here are the group variables for Cisco IOSv:

```
group_vars:
  ansible_user: vagrant
  ansible_ssh_pass: vagrant
  ansible_become_method: enable
  ansible_become_password: vagrant
  ansible_network_os: ios
  ansible_connection: network_cli
  netlab_device_type: ios
```

If you want to use the same device with multiple virtualization providers, you might have to specify provider-specific Ansible group variables in `<provider>.group_vars` key. For example, cEOS uses a different administrator username/password than the vEOS Vagrant box:

```
group_vars:
  ansible_user: vagrant
  ansible_ssh_pass: vagrant
  ansible_network_os: eos
  ansible_connection: network_cli
clab:
  interface:
    name: et{ifindex}
  node:
    kind: ceos
    env:
      INTFTYPE: et
  mgmt_if: Management0
  image: ceos:4.31.2F
  group_vars:
    ansible_user: admin
    ansible_ssh_pass: admin
    ansible_become: yes
    ansible_become_method: enable
```

## Waiting for the Device to Become Ready

Some devices cannot be configured as soon as the virtualization provider reports they have started. If your device needs extra time to start its SSH server or detect its interfaces, add the [device readiness checks](dev-ready) (container health check, SSH server check, CLI command check, or an Ansible task list) to the device parameters file. [More details...](ready.md)

(dev-new-devices-configure)=
## Configuring the Device

To configure your device (including initial configuration), you'll need to create an Ansible task list that deploys configuration snippets to your device. *netlab* merges configuration snippets with existing device configuration (instead of building a complete configuration and replacing it).

There are four ways to configure a device:

* **Configuration templates**: you'll have to create a single Ansible *configuration deployment task list* that will deploy configuration templates. The configuration deployment task list must be in the `netsim/ansible/tasks/deploy-config` and must match the `ansible_network_os` or `netlab_device_type` Ansible variable specified in the device parameters file. [More details...](config/deploy.md)
* **Ansible modules** (or REST API): you'll have to create an Ansible task list for initial configuration and any other configuration module supported by the device. The task list has to be in the device-specific subdirectory of `netsim/ansible/tasks/` directory; the subdirectory name must match the `ansible_network_os` or `netlab_device_type` Ansible variable specified in the device parameters file. The task list name has to be `initial.yml` for initial configuration deployment or `<module>.yml` for individual configuration modules. [More details...](config/deploy.md)

```{warning}
_netlab_ assumes you're using Jinja2-based device configuration templates. Add empty template files to the module-specific `netsim/ansible/templates` directory if you configure your device solely through an Ansible task list.
```

* **Daemon configuration files** (Linux-based containers): you'll have to create Jinja2 templates that will generate configuration files for your Linux-based daemon. Those files will be mapped into the target container and available when the container starts. [More details...](dev-config-daemon)
* **Linux configuration scripts** (Linux-based containers): you'll have to create Jinja2 templates that will generate `sh` scripts that will configure your device. Those files will be mapped into the target container and executed during the **netlab initial** process. [More details...](dev-config-script)

You might also want to implement configuration download to allow the lab users to save final device configurations with **collect-configs.ansible** playbook used by **[netlab collect](../netlab/collect.md)** command -- add a task list collecting the device configuration into the `netsim/ansible/tasks/fetch-config` directory. Alternatively, use the **features.netmiko.collect** or **features.command.collect** device feature to collect the device configuration without an Ansible playbook ([more details](dev-config-netmiko-collect)).

## Initial Device Configuration

Most lab users will want to use the **netlab initial** or **netlab up** command to build and deploy initial device configurations, from IP addressing to routing protocol configuration.

If you decide to configure your devices using configuration templates, you must create Jinja2 templates for initial device configuration and for any configuration modules you want to support.

Jinja2 templates that will generate IP addressing and LLDP configuration have to be within the `netsim/ansible/templates/initial` directory. The name of your template must match the `netlab_device_type` or `ansible_network_os` Ansible variable specified in device parameters file.

Jinja2 templates for individual configuration modules have to be in a subdirectory of the `netsim/ansible/templates` directory. The subdirectory name has to match the module name and the name of the template must match the `netlab_device_type` or `ansible_network_os` Ansible variable specified in device parameters file.

Use existing configuration templates and *[initial device configurations](../platforms.md#initial-device-configurations)* part of *[supported platforms](../platforms.md)* document to figure out what settings your templates should support. [More details...](config/initial.md)

## Configuration Modules

Similar to the initial device configuration, create templates supporting [individual configuration modules](../module-reference.md) in module-specific subdirectories of the `templates` directory.

Use existing configuration templates and module description to figure out which settings your templates should support.

For every configuration module you add, update the device's `features` dictionary to indicate that the configuration module is supported by the network device. When a configuration module has no extra options (or your device doesn't support them), simply add `_module_: True` line. Explore existing device YAML definitions for more details. For example, this is the definition declaring that Cisco IOSv supports BFD (with no extra options) and BGP with a number BGP-specific features:

```
features:
  bfd: true
  bgp:
    local_as: true
    vrf_local_as: true
    local_as_ibgp: true
    activate_af: true
```

The list of supported devices is used by the **netlab create** command to ensure the final lab topology doesn't contain unsupported/unimplemented module/device combinations.

## Adding an Existing Device to a New Virtualization Provider

To add a device that is already supported by *netlab* to a new virtualization environment follow these steps:

* Get or build a Vagrant box or container image.
* Add the [image/box/container name](device-box.md#adding-new-device-settings) for the new virtualization provider to device parameters file.
* Add device-specific virtualization provider configuration template to provider-specific subdirectory of `netsim/templates/provider` directory. Use existing templates to figure out what exactly needs to be done.
* When adding a *libvirt* device, specify the default number of virtual CPUs and VM memory (in MB) in the **libvirt.node.cpu** and **libvirt.node.memory** device parameters, and the NIC model (when it's not **virtio**) in the **libvirt.node.nic_model_type** device parameter. Do not set them in the device provisioning template.
* You might need to add provider-specific device settings to device parameters file. See the above Arista cEOS examples for more details.
* You might have to add provider-specific [device readiness checks](dev-ready) (for example, the container health check and the SSH server check for *vrnetlab* containers).

**Notes**
* The **node** dictionary within provider-specific device settings is copied directly into node data under provider key. For example, **clab.node**  Arista cEOS setting (from `netsim/devices/eos.yml`) is copied into **nodes.s1.clab** assuming S1 is an EOS device and you're using *clab* provider.
* Other provider-specific device settings overwrite global device settings.

## Test Your Changes

* Create a simple topology using your new device type in the `tests/integration` directory.
* Create Ansible inventory and Vagrantfile with `netlab create`
* Start your virtual lab
* Perform initial device configuration with `netlab initial`
* Log into the device and verify interface state and interface IP addresses

## Final Steps

* Fix the documentation (at least **install.md** and **platforms.md** documents).
* Make sure you created at least one test topology in `tests/integration/platform` directory.
* Submit a pull request against the **dev** branch.

You'll find more details in the [](dev-config-implementation).
