(release-notes)=
Release Notes
=============

**Release 26.13 (2026-12-18)**

The highlights of release 26.13 include:

* EVPN on Juniper cRPD by [@ssasso](https://github.com/ssasso)
* LAG on FortiOS by [@a-v-popov](https://github.com/a-v-popov)
* The VLAN MTU is applied to VLAN subinterfaces and checked against the port MTU
* Attribute validation errors include a link to the attribute documentation

[More details](release-26.13), new [device features](release-26.13-device-features), and [breaking changes](release-26.13-breaking)

**Release 26.12 (2026-12-02)**

The 26.12 release is primarily a cleanup release:

* Most error messages include a link to the relevant documentation
* Platform support tables are generated from device features, and _netlab_ reports more errors when you use a feature the device cannot configure
* New tutorials: [](tutorial-lab-start) and [](tutorial-multiple-labs)

Other new functionality includes:

* Support for [CapeOS Bolt](caveats-capeos-bolt), and VLANs on Juniper cRPD (by [@ssasso](https://github.com/ssasso))
* The *multilab* plugin can [automatically allocate lab IDs](plugin-multilab-auto-id)
* Groundwork for the upcoming *clabernetes* provider (by [@kiangribi](https://github.com/kiangribi))

[More details](release-26.12), new [device features](release-26.12-device-features), and [breaking changes](release-26.12-breaking)

**Release 26.11 (2026-11-19)**

The highlights of release 26.11 include:

* Support for IP Infusion OcNOS by [@victorkhgith](https://github.com/victorkhgith) and including previous work by [@roc-ops](https://github.com/roc-ops), and Extreme VOSS by [@sdargoeuves](https://github.com/sdargoeuves)
* The new **[netlab node](netlab-node)** command starts, stops, restarts, or pauses individual *containerlab* nodes (by [@Muddyblack](https://github.com/Muddyblack))
* **netlab validate** can print [JSON results](netlab-validate-json)
* *Netmiko* is the default configuration method for most Arista, Cisco, and Extreme devices. It is also used by **netlab config**, **netlab config --reload**, and **netlab collect**
* The [JSON schema of lab topologies](topology-schema) by [@kiangribi](https://github.com/kiangribi) enables attribute completion and validation in YAML editors
* OSPFv3, IBGP, static routes, and route redistribution on Cisco ASAv by [@sdargoeuves](https://github.com/sdargoeuves)

We also decided to [deprecate Ubuntu 22.04 and Python 3.10](install-netlab).

[More details](release-26.11), new [device features](release-26.11-device-features), and [breaking changes](release-26.11-breaking)

**Release 26.10 (2026-10-02)**

The highlights of release 26.10 include:

* SRv6 support on Junos and Nokia SR Linux
* Global IPv4 BGP routes with SRv6 next hops can be propagated over EBGP on FRRouting and Cisco IOS XR.
* Static route entries can use lists of prefixes, nodes, or pools.
* *containerlab* nodes can start in batches or wait for other nodes to start.
* **netlab install netmiko** installs the Netmiko and Paramiko packages needed for Netmiko-based device configuration.

[More details](release-26.10) and new [device features](release-26.10-device-features)

**Release 26.09 (2026-09-18)**

The highlights of release 26.09 include:

* The [**services** module](module-services) supports [syslog clients and servers](services-syslog-parameters).
* DNS and Syslog are implemented on most supported platforms.
* The new **netmiko** [device configuration mode](platform-config-mode) for virtual machines
* [Generic prefix sets](generic-routing-prefix-set) in ACL rules and prefix lists
* LAG on Mikrotik RouterOS7

We also decided to [deprecate Cisco IOSv](caveats-iosv) and [sunset the libvirt (Vagrant) provider](libvirt-sunset).

[More details](release-26.09), new [device features](release-26.09-device-features), and [breaking changes](release-26.09-breaking)

**Release 26.08 (2026-08-10)**

The highlights of release 26.08 include:

* Support for ArcOS by [@roc-ops](https://github.com/roc-ops), VPP (FD.io) by [@jbemmel](https://github.com/jbemmel), and SONiC containers (also by [@roc-ops](https://github.com/roc-ops))
* The [**routing** module](generic-routing) supports [IPv4/IPv6 access control lists](generic-routing-acl) (by [@DanPartelly](https://github.com/danpartelly))
* The new [**services** module](module-services) configures [DNS clients and servers](services-platform)
* GRE tunnels on Arista EOS and GRE/WireGuard tunnels on Mikrotik RouterOS7 and OpenBSD (by [@snuffy22](https://github.com/snuffy22))
* *clab* provider supports the **podman** container runtime ([details](lab-clab))

We couldn't avoid a few changes with a non-zero chance of breaking your existing setup:

* *netlab* always configures an IPv6 *containerlab* management subnet to support *vrnetlab* containers using Transparent Management feature.
* Linux nodes (and devices based on them, like BIRD) do not accept IPv6 default route from the management network (most other devices use a management VRF)
* We switched to [sudo-less *containerlab* operation](https://containerlab.dev/install/#sudo-less-operation).

[More details](release-26.08), new [device features](release-26.08-device-features), and [breaking changes](release-26.08-breaking)

**Release 26.07 (2026-07-12)**

The highlights of release 26.07 include:

* The [**multiserver** plugin](plugin-multiserver) distributes containerlab devices across multiple servers.
* The [**GRE tunnel** plugin](plugin-tunnel-gre) supports GRE tunnels on Cisco IOS, FRR, VyOS, and Junos (vSRX and vJunos-router).
* The [**WireGuard tunnel** plugin](plugin-tunnel-wireguard) supports WireGuard tunnels on FRR.
* The [**bgp.session** plugin](plugin-bgp-session) and the [OSPF module](module-ospf) support graceful restart on Arista EOS, BIRD, FortiOS, and FRR
* The [**bgp.policy** plugin](plugin-bgp-policy) supports the **bgp.role** attribute on FRR and BIRD.

We also had to make a few breaking changes:

* The VirtualBox provider has been removed.
* BIRD v3 is now the [default BIRD version](build-bird).
* Mikrotik RouterOS 7 BGP templates use the new(er) BGP configuration syntax.

[More details](release-26.07) and [breaking changes](release-26.07-breaking)

**Release 26.06 (2026-06-07)**

* Nokia SR Linux supports [SR-MPLS](module-sr-mpls) over IPv6 and [MPLS/VPN](mpls-l3vpn-supported-platforms) services.
* FortiOS supports [OSPFv3](module-ospf).
* **[netlab install](netlab-install)** scripts work on Ubuntu 26.04
* You can [build custom Linux Vagrant boxes](linux-build) and set the full box name with the **[netlab libvirt package](netlab-libvirt-package)** command.

[More details](release-26.06) and [breaking changes](release-26.06-breaking)

**Release 26.05 (2026-05-16)**

* Support for global BGP routes with SRv6 next hops on FRR and IOS XR
* Support for Juniper cSRX container
* Streamline and speed up the FortiOS initial device configuration
* Junos OSPF/IS-IS [route redistribution](routing_import), VRF [IS-IS instances](isis-platform-integration), and OSPF interface parameters
* We changed the minimum supported Python version to 3.10. New _netlab_ versions will thus no longer run on Ubuntu 20.04.
* You can [define scripts](dev-cli-hooks) (for example, device license management) that are executed at various points in the `netlab up` and `netlab down` processes.

[More details](release-26.05) and [breaking changes](release-26.05-breaking)

**Release 26.04 (2026-04-12)**

* New [**bgp.advertise**](bgp-advertise-prefix) node/VRF attribute — advertise prefixes from IP routing tables into BGP on most platforms.
* The **bgp.originate** node attribute can be used to [originate IPv4 and IPv6 prefixes](bgp-advertise-prefix) in global and VRF BGP instances.
* Extreme Networks EXOS initial platform support
* Static routes on Nexus OS, Nokia SR OS, SR Linux, OpenBSD
* EVPN/VXLAN-over-IPv6 on FRRouting

[More details](release-26.04)

**Release 26.03 (2026-03-10)**

* [New Cisco IOS XR features](release-26.03-ios-xr): SR-MPLS, MPLS/VPN, MPLS 6PE, EVPN over MPLS, VRRP, full BGP routing policy support
* [Juniper cRPD](caveats-crpd) support
* [EVPN/VXLAN](module-evpn) on Juniper vPTX and vJunos-router
* OpenBSD BGP support
* [SR-MPLS support for OSPFv2](sr-mpls-platforms) on EOS, FRR, IOS XE, IOS XR

[More details](release-26.03) and [breaking changes](release-26.03-breaking)

**Release 26.02 (2026-02-11)**

* Support for [Kubernetes (KinD) clusters](plugin-kind) based on work by [@wnagele](https://github.com/wnagele)
* Layer-2 EVPN/VXLAN support on Cat8000v, IOL, IOLL2
* Containers can be [configured with Linux scripts or *containerlab* startup-config parameter](platform-config-mode) instead of with an Ansible playbook.
* **[netlab graph](netlab-graph)** command can create graphs from a subset of nodes or links

[More details](release-26.02) and [a tiny breaking change](release-26.02-breaking)

**Release 26.01.01 (2026-01-14)**

Release 26.01.01 is a bug-fix release [fixing](bug-fixes-26.01.01) the **[netlab status](netlab-status)** crash.

**Release 26.01 (2026-01-12)**

Release 26.01 introduces a major rewrite of the device configuration file generation process, making it fully independent of Ansible. Ansible is used solely for configuration deployment.

Other new features include:

* EVPN for VXLAN-over-IPv6
* The 'skip_config' [node attribute](node-attributes) can be used to deploy partially-provisioned labs
* Lightweight [netlab API HTTP server](netlab-api)

[More details](release-26.01) and [breaking changes](release-26.01-breaking)

For older releases, check the [release notes archive](release-archive.md).

```eval_rst
.. toctree::
   :caption: Individual release notes
   :maxdepth: 1

   release/26.13.md
   release/26.12.md
   release/26.11.md
   release/26.10.md
   release/26.09.md
   release/26.08.md
   release/26.07.md
   release/26.06.md
   release/26.05.md
   release/26.04.md
   release/26.03.md
   release/26.02.md
   release/26.01.md
   release-archive.md
```   
