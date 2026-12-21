(module-bgp)=
# BGP Configuration Module

This configuration module configures the BGP routing process and BGP neighbors on most [supported platforms](platform-routing-support). The configuration module sets up BGP sessions according to these simple design rules:

* EBGP sessions are established between directly connected IP addresses on every link where the connected routers belong to different autonomous systems. Parallel sessions are established for all address families (IPv4, IPv6) configured on the link.
* When two routers belong to the same autonomous system, netlab creates IBGP sessions between their loopback interfaces or with the first external interface if a router (or a routing daemon) does not have a loopback interface. Parallel sessions are established for all address families configured on the loopback interfaces.
* IGBP sessions could form a full mesh (when no router reflectors are configured in the autonomous system) or a hubs-and-spokes topology with a single route reflector cluster and a (configurable) full mesh of IBGP sessions between route reflectors.
* Sessions (IBGP or EBGP) between directly connected IP addresses are established whenever the devices' real AS or local AS differ. This allows you to build scenarios such as IBGP-over-EBGP (EVPN design) or an IBGP mesh across multiple autonomous systems (ISP migration scenario).

More interesting BGP topologies can be created with [custom plugins](../plugins.md).

```{note}
Use **[netlab report](../netlab/report.md)** or **[netlab create -o report](../netlab/create.md)** commands to create reports on BGP autonomous systems and BGP neighbors. Use the **[‌netlab show reports bgp](netlab-show-reports)** command to display available BGP reports.
```

```eval_rst
.. contents:: Table of Contents
   :depth: 2
   :local:
   :backlinks: none
```

## Supported BGP Features

_netlab_ BGP configuration module supports these features:

* Multiple autonomous systems
* 2-octet and 4-octet BGP AS numbers. 4-octet AS numbers can be specified in as.dot notation.
* IPv4 and IPv6 address families
* Direct (single-hop) EBGP sessions
* IBGP sessions between loopback interfaces
* EBGP sessions between auto-generated IPv6 link-local addresses
* RFC8950-style IPv4 address family on EBGP IPv6 LLA sessions and regular IPv6 BGP sessions
* BGP route reflectors and BGP confederations
* Next-hop-self control on IBGP and confederation EBGP sessions
* BGP community propagation
* Configurable activation of default address families
* Configurable link prefix and routing table advertisement
* Additional (dummy) prefix advertisement
* [Route import](routing_import) (redistribution)
* Changing local autonomous system for individual BGP sessions (*local-as*)
* Static **router-id** and **cluster-id**
* Interaction with OSPF or IS-IS ([IGP is disabled on external links](routing_external))

Even more BGP features are implemented in the following plugins:

* [bgp.session](plugin-bgp-session): implements numerous BGP session features, including session protection and AS-path manipulation.
* [bgp.policy](plugin-bgp-policy): implements simple BGP routing policies, including weights, local preference, MED, and [RFC 9234](https://www.rfc-editor.org/rfc/rfc9234.html) BGP Roles on EBGP sessions.
* [ebgp.multihop](plugin-ebgp-multihop): implements multihop EBGP sessions.
* [bgp.domain](plugin-bgp-domain): allows you to build topologies that reuse the same BGP ASN in different network parts.

(bgp-platform)=
## Platform Support

_netlab_ supports these  BGP features on [all platforms supporting BGP configuration module](platform-routing-support) (see [platform support table](platform-routing-support) for device-specific caveats):

* 2-octet and 4-octet BGP AS numbers. 4-octet AS numbers can be specified in as.dot notation.
* IPv4 and IPv6 address families
* Direct (single-hop) EBGP sessions
* IBGP sessions between loopback interfaces
* BGP route reflectors
* Next-hop-self control on IBGP sessions
* BGP community propagation
* Configurable link prefix advertisement
* Additional (dummy) prefix advertisement
* Static router-id and cluster-id

The following features are only supported on a subset of platforms:

```{features}
- title: BGP<br>confederations
  enabled: |
    bgp.confederation
- title: Configurable<br>AF activation
  enabled: |
    bgp.activate_af
- title: Routing table<br>advertisement[^BGPADV]
  enabled: |
    bgp.advertise
- title: Route<br>import
  enabled: |
    bgp['import']
  caveats: |
    bgp.caveats['import']
```

(bgp-platform-vrf)=
These platforms support [BGP in VRFs](bgp-vrf) (used by the [VRF](module-vrf) and [EVPN](module-evpn) modules) and the configurable import of other routing protocols into VRF BGP instances:

```{features}
- title: BGP in VRF
  enabled: vrf.bgp
- title: VRF Route<br>import
  enabled: |
    vrf.bgp and 'vrf' in bgp['import']
  caveats: |
    bgp.caveats.vrf_import
```

(bgp-platform-sessions)=
This table shows which BGP session types _netlab_ configures through its device templates, not everything the device software can do. An empty cell means _netlab_ does not configure that feature for the device; it does not mean the vendor lacks support.

The table distinguishes unnumbered sessions using IPv6 link-local addresses from sessions using numbered IPv6 addresses:
```{features}
- title: IPv6 LLA<br>EBGP<br>sessions
  enabled: |
    bgp.ipv6_lla
- title: Unnumbered<br>IPv4 EBGP<br>sessions[^INTv4]
  enabled: |
    bgp.ipv6_lla
- title: RFC 8950<br>IPv4<br>next hops[^RFC8950]
  enabled: |
    bgp.rfc8950
```

[^RFC8950]: IPv6 next hops for IPv4 prefixes advertised over a regular (non-LLA) IPv6 EBGP session. RFC 8950-style next hops over IPv6 LLA sessions used to implement interface EBGP sessions are documented in the *Unnumbered IPv4 EBGP sessions* column.

(bgp-platform-local-as)=
These devices support BGP local-AS functionality to build EBGP or IBGP sessions:
```{features}
- title: EBGP<br>local AS
  enabled: |
    bgp.local_as
- title: IBGP<br>local AS
  enabled: |
    bgp.local_as_ibgp
- title: VRF<br>local AS
  enabled: |
    bgp.vrf_local_as
```


```{tip}
* See [BGP Integration Tests Results](https://release.netlab.tools/_html/coverage.bgp) for more details.
* Use the `netlab show modules -m bgp` command to display the route types that can be imported into BGP.
```

[^BGPADV]: The **[bgp.advertise](bgp-node-params)** node/VRF attribute (advertising prefixes from the IP routing table)

[^INTv4]: IPv4 address family activated on an EBGP session established between IPv6 LLA interfaces and using IPv6 next hop for IPv4 prefixes according to RFC 8950

(bgp-global-parameters)=
## Global BGP Configuration Parameters

You could use *global* or *per-node* parameters to configure BGP autonomous systems and route reflectors:

* Specify BGP AS and route reflector status of individual nodes with **bgp.as** and **bgp.rr** node parameters.
* Using a global **as_list**, specify members and route reflectors in multiple autonomous systems in your lab.

The simplest way to build a network with a single BGP autonomous system is to specify the BGP AS number in the global **bgp.as** parameter and the list of route reflectors in the global **bgp.rr_list** parameter (See [IBGP-over-OSPF Data Center Fabric example](bgp_example/ibgp.md) for details):

```
bgp:
  as: 65000
  rr_list: [ s1, s2 ]
```

(bgp-aslist)=
When building a more complex lab with multiple autonomous systems, you might want to use **bgp.as_list** -- a global parameter that specifies a dictionary of autonomous systems. Every autonomous system in the **bgp.as_list** could have these elements:

* **members** (mandatory) -- list of nodes within the autonomous system.
* **rr** (optional) -- list of route reflectors within the autonomous system.
* **name** (optional) -- a name for the autonomous system that will be used in topology and BGP graphs.

```{tip}
* The elements of the **‌members** and **‌rr** lists can be wildcard- or regular expressions (see [group members](groups-members) for more details)
* You can override the **‌bgp.as_list** settings (for example, route reflector status) with the node attributes. However, a node listed in the **‌members** list of an autonomous system cannot have a different **bgp.as** value.
* A node can be a member of a single autonomous system.
* Route reflectors (**‌rr** list) must also be listed in the **‌members** list.
```

For example, use the following configuration to build a core network connected to two external autonomous systems:

```
bgp:
  as_list:
    65000:
      members: [ rr*, pe* ]
      rr: [ rr* ]
      name: core
    65001:
      members: [ e1 ]
    65002:
      members: [ e2 ]

nodes: [ rr1, rr2, pe1, pe2, e1, e2 ]
``` 

## Advanced Global Configuration Parameters

Advanced global configuration parameters include:

* **bgp.confederation** -- defines BGP confederations ([more details](bgp-confederations))
* **bgp.community** -- configure BGP community propagation. By default, standard and extended communities are propagated to IBGP neighbors, and standard communities are propagated to EBGP neighbors. See *[BGP Community Propagation](#bgp-communities-propagation)* for more details.
* **bgp.advertise_roles** -- a list of link types and roles. Links matching any element of the list will be advertised into BGP. See *[Advertised BGP Prefixes](bgp-advertise-prefix)* for details.
* **bgp.ebgp_role** -- link role set on links connecting nodes from different autonomous systems. See *[Interaction with IGP](#interaction-with-igp)* for details.
* **bgp.advertise_loopback** -- when set to `True` (default), the loopback IP addresses of the default loopback interface and any other [loopback links](links-loopback) are advertised as a BGP prefix. Set it to `False` in the global defaults or as a node attribute to turn off loopback prefix advertisements. You can also control the advertisement of individual loopback prefixes with the **bgp.advertise** interface attribute.
* **bgp.rr_mesh** -- Set it to `False` (default: `True`) to remove the IBGP sessions between BGP route reflectors.

(bgp-node-params)=
## Node Configuration Parameters

Instead of using a global list of autonomous systems, you could specify a BGP autonomous system and route reflector role on individual nodes using these parameters:

* **bgp.as**: AS number -- specified on a node, or as default global value (propagated to all nodes without a specified AS number)
* **bgp.rr** -- The node is a BGP route reflector within its autonomous system.

```{note}
* The **bgp.as** parameter *must* be specified for every node using the BGP configuration module.
* The node AS number could be derived from the global **bgp.as_list**, from the default (global) value of **bgp.as** parameter, or specified on the node itself. Explore [simple BGP example](bgp_example/simple.md) to see how to combine the global AS number with the node AS number.
* Specifying a BGP autonomous system on individual nodes makes sense when each node uses a different BGP AS. See [EBGP leaf-and-spine fabric example](bgp_example/ebgp.md) for details.
```

Additional per-node BGP configuration parameters include:

* **bgp.advertise** -- the list of prefixes that should be advertised into BGP ([details](bgp-advertise-prefix)). These prefixes must usually be in the IP routing table (for example, learned via IGP).

```{tip}
Use **bgp.advertise** link/interface attribute to advertise connected subnets without configuring route redistribution
```

* **bgp.advertise_loopback** -- When set to `False`, BGP does not advertise the IP prefix configured on the loopback interface. See also [*Advanced Global Configuration Parameters*](#advanced-global-configuration-parameters).
* **bgp.community** -- override global BGP community propagation defaults for this node. See *[](bgp-community-propagation)* for more details.
* **bgp.import** -- [import (redistribute) IPv4 and IPv6 routes](routing_import) into global BGP instance (default: **false**)
* **bgp.local_as** -- the autonomous system used on all EBGP sessions. See *[IBGP local-as](bgp-ibgp-localas)* on how this could also result in **IBGP** sessions.
* **bgp.next_hop_self** -- Use *next-hop-self* on IBGP sessions. This parameter can also be specified as a global value; the system default is **true**.
* **bgp.originate** -- a list of additional prefixes to advertise ([details](bgp-advertise-prefix)). Unlike the prefixes listed in the **bgp.advertise**  attribute, these prefixes are supported with a static discard route (usually pointing to *Null0*).
* **bgp.router_id** -- Set a static router ID. The default **router_id** is taken from the IPv4 address of the loopback interface or the **router_id** address pool if the device does not have a loopback interface or there is no usable IPv4 address on the loopback interface.

(bgp-advanced-node)=
Finally, the BGP configuration module supports these advanced node parameters that you probably shouldn't touch without an excellent reason:

* **bgp.rr_cluster_id** -- set static route reflector cluster-ID. The default value is the lowest router ID of all route reflectors within the autonomous system.
* **bgp.rr_mesh** -- Set it to `False` (default: `True`) to remove the IBGP sessions between BGP route reflectors.
* **bgp.replace_global_as** (default: True) -- the default implementation of **neighbor local-as** command replaces the real autonomous system (**bgp.as**) with the *local* autonomous system. Set this parameter to *false* to turn off that functionality and include both autonomous systems in the AS path[^RAS_P].
* **bgp.sessions** (node or global parameter) -- specifies which transport sessions (IPv4, IPv6) should be created for each BGP session type[^SESS_DM] (default: create all transport sessions). This parameter is a dictionary of address families (**ipv4** and **ipv6**) with values being a list of desired session types (**ibgp**, **ebgp**, **localas_ibgp**). See *[bgp-sessions](https://github.com/ipspace/netlab/blob/dev/tests/topology/input/bgp-sessions.yml)* test case for an example.
* **bgp.activate** (node or global parameter) -- specifies which default address families (IPv4 AF on IPv4 session, IPv6 on IPv6 session) should be activated for each BGP session type[^ACT_CFG] (default: activate default address families on all BGP sessions). The format of this parameter is identical to the **bgp.sessions** parameter. See *[EVPN IBGP-over-EBGP](https://github.com/ipspace/netlab/blob/dev/tests/integration/evpn/12-vxlan-ibgp-ebgp.yml)* test case for an example.

```{warning}
* The **‌bgp.sessions** parameter controls which IPv4 and IPv6 BGP neighbors are created.
* The **‌bgp.activate** parameter controls whether the IPv4 AF is actived with IPv4 neighbors (and likewise for IPv6).
* You might need **‌bgp.sessions** parameter in scenarios where you're transporting global IPv4 or IPv6 over an overlay network, for example 6PE or IPv4-over-SRv6 (requires custom configuration template).
* The only somewhat reasonable use case for the **‌bgp.activate** parameter is the "EVPN IBGP over IPv4 EBGP" design peddled by vendors who can't fix their EVPN code to work within an EBGP-only environment. If you feel you have to use it in some other scenario, you probably should think twice ;)
* IBGP neighbors faked with **‌local-as** functionality are a special neighbor type (**‌localas_ibgp**) and have to be explicitely specified in the **‌bgp.sessions** or **‌bgp.activate** parameters.
* Activation of other BGP address families (EVPN, VPNv4, VPNv6...) is controlled with parameters from the corresponding modules.
```

[^SESS_DM]: This parameter influences the data structures built during the data transformation phase and is thus available on all platforms supporting the BGP configuration module.

[^ACT_CFG]: The device configuration templates must support this parameter. It may not be available on all platforms.

[^RAS_P]: This functionality might not be configurable on all platforms. For example, Arista EOS supports only the **neighbor local-as no-prepend replace-as** command.

(bgp-vrf)=
## VRF Parameters

* BGP is always enabled for all VRF address families. By default, _netlab_ redistributes connected interfaces and IGP routes into BGP VRF address families. You can change that on devices supporting configurable route import with the **[bgp.import](routing_import)** VRF parameter.
* You can use **bgp.advertise** VRF attribute and **bgp.advertise** interface/link attribute on most devices to advertise VRF prefixes into the VRF BGP instance without configuring route redistribution.
* You can also use **bgp.originate** VRF attribute on devices that support [VRF discard static routes](generic-routing-static).
* You can set a VRF-specific BGP router ID with **bgp.router_id** VRF parameter. Use this setting when building topologies with back-to-back links between VRFs on the same device.
* To stop the creation of VRF EBGP sessions, set the **bgp** VRF parameter to *False* (see also [](routing_disable_vrf)).

**Limitations:**

* IBGP sessions cannot be used within a VRF instance. You can use the BGP **local-as** feature to create a session that behaves like an IBGP session.
* You should not use the same BGP AS number on PE- and CE-routers; that would trigger the creation of impossible IBGP sessions between global PE loopbacks and in-VRF CE loopbacks. Use [](plugin-bgp-domain) to build a topology with overlapping AS numbers.

(bgp-link-params)=
## Link-Level Parameters

You can also use these link-level parameters to influence the BGP prefix advertisements:

* **bgp.advertise** -- The BGP process will advertise the link IP prefix.

You can also [turn off all EBGP sessions on a link](routing_disable).

The [](plugin-bgp-session) and [](plugin-bgp-policy) plugins add link- and interface-level BGP attributes that apply to EBGP sessions (for example, **bgp.password** or **bgp.locpref**). IBGP sessions are not associated with links, so these attributes make no sense on intra-AS links (or VLANs). _netlab_ generates a warning when you use them on a link without EBGP sessions; set **defaults.bgp.warnings.intra_as_attr** to **False** to hide it. See the [BGP session plugin](bgp-session-apply) documentation for details on applying session attributes to IBGP sessions.

See [examples](#more-examples) for sample usage guidelines.

(bgp-interface-params)=
## Interface-Level Parameters

You can specify **bgp.local_as** for individual node-to-link attachments, for example:

```
links:
- r1:
    bgp.local_as: 65100
  r2:
    bgp.local_as: 65101
```

You can also [turn off all EBGP sessions on an interface](routing_disable).

(bgp-advertise-prefix)=
## Advertised BGP Prefixes

The following IPv4/IPv6 prefixes are configured with **network** statements (or a corresponding export-to-BGP routing policy) within the BGP routing process:

* IPv4/IPv6 prefixes configured on the default loopback interface and [loopback links](links-loopback) unless the **bgp.advertise_loopback** is set to `False`.
* IPv4/IPv6 prefixes from links with **bgp.advertise** parameter set to **true**.
* Prefixes assigned to *stub* networks -- links with a single node attached to them or links with a single router or daemon attached to them (these links would have **role** set to **stub**). To prevent a stub prefix from being advertised, set **bgp.advertise** link parameter to **false**
* Prefixes in the **bgp.advertise** list.
* Prefixes in the **bgp.originate** list. Static routes to *Null0* are created for those prefixes if the device requires an entry in the IP routing table to advertise a BGP prefix.

The entries in the **bgp.advertise** and **bgp.originate** lists can be:

* IPv4 subnets
* IPv6 subnets[^v6dr]
* [Named prefixes](named-prefixes)
* Dictionaries with **ipv4** and **ipv6**[^v6dr] keys

[^v6dr]: Origination of IPv6 prefixes works on devices on which _netlab_ can configure [*discard* static routes](generic-routing-static).

### Using bgp.advertise Link Attribute

* If you set the **bgp.advertise** parameter on a link, all nodes connected to the link advertise the link prefix. In the following example, PE1 and PE2 advertise the link prefix.

```
links:
...
- pe1:
  pe2:
  bgp:
    advertise: true
```

* If you set **bgp.advertise** parameter within a node connected to a link, only that node advertises the link prefix. In the following example, only PE1 advertises the link prefix:

```
links:
...
- pe1:
    bgp:
      advertise: true
  pe2:
```

* You can change the default prefix advertisement rules with the  **defaults.bgp.advertise_roles** list. The system default value of that variable is **[ stub ]**. For example, advertise LAN (multi-access) and stub prefixes using the following setting.

```
defaults:
  bgp:
    advertise_roles: [ lan, stub ]
```

```{tip}
An IP prefix assigned to a link with the **‌role** set to **‌stub** will not be advertised in BGP if there's more than one router or daemon attached to that link. The BGP module checks only the membership in the **‌defaults.bgp.advertise_roles** list for all other values of the **‌role** attribute.
```

(module-bgp-originate)=
### Using bgp.originate Node Attribute

When a node has the **bgp.originate** parameter, _netlab_ adds discard static routes for the IPv4 and IPv6[^v6dr] prefixes listed in that parameter (the static routes point to *Null0*) and configures the advertisement of the corresponding BGP prefix.

For example, PE1 advertises `172.16.0.0/19' in the following topology. Please note that while the prefix is advertised via BGP, it does not have reachable IP addresses (the BGP prefix is based on a discard-everything static route).

```
nodes:
...
  pe1:
    module: [bgp]
    bgp:
      originate:
      - "172.16.0.0/19"
```

```{warning}
* Devices that cannot configure [discard static routes](generic-routing-static) can originate only IPv4 prefixes.
* You can use the **bgp.originate** VRF attribute only on devices that support [VRF discard static routes](generic-routing-static).
```

(bgp-sessions)=
## BGP Sessions

The BGP transformation module builds a list of BGP neighbors for every node. That list of neighbors is then used to configure BGP neighbors within the BGP routing process:

(bgp-ibgp-sessions)=
**IBGP sessions**
* If there are no route reflectors within an autonomous system (no device within the autonomous system has **bgp.rr** set to *true*), you'll get a full mesh of IBGP sessions[^IB_D].
* Route reflector clients have IBGP sessions with route reflectors (nodes within the same AS with **bgp.rr** set).
* Router reflectors usually have IBGP sessions to all other nodes in the same AS. When the remote node is not a router reflector, the *route-reflector-client* option is used on the IBGP session.
* An IBGP session is not created between a pair of route reflectors if the **bgp.rr_mesh** parameter is set to `False` on both nodes.
* IBGP sessions are established between loopback interfaces. You should combine IBGP deployment with an IGP configuration module (for example, [OSPF](ospf.md) or [IS-IS](isis.md)). The only exception to this rule is the routing daemons running on Linux hosts/containers that have no loopback interfaces -- their IBGP sessions originate from the IP address of the first physical interface.
* Parallel IBGP sessions are established for all IP address families configured on loopback interfaces[^BSESS]. See also [IPv6 support](#ipv6-support).

[^IB_D]: Unless you disabled IBGP sessions with the **bgp.sessions** parameter ([more details](bgp-advanced-node))

[^BSESS]: If allowed by the **[bgp.sessions](bgp-advanced-node)** parameter. Furthermore, you could disable the corresponding address family on IBGP or EBGP sessions with the **[bgp.activate](bgp-advanced-node)** parameter.

See the [IBGP Data Center Fabric](bgp_example/ibgp.md) example for more details.

```{tip}
_netlab_ generates a warning for routers with IBGP sessions but no underlying IGP. To turn off that warning (for example, when using IBGP-over-EBGP EVPN design), set **defaults.bgp.warnings.missing_igp** to _False_. To avoid IBGP sessions in scenarios that reuse the same BGP AS number on multiple sites, change the **‌[bgp.sessions](bgp-advanced-node)** parameter or use the [](plugin-bgp-domain).
```

(bgp-ebgp-sessions)=
**EBGP Sessions**

* Whenever multiple nodes connected to the same link use different AS numbers, you'll get a full mesh of EBGP sessions between them[^EB_D].
* Global (**bgp.as**), local (**bgp.local_as**), and [confederation](bgp-confederations) autonomous systems are considered when deciding to create a session between two adjacent nodes, allowing you to create EBGP sessions between nodes belonging to the same AS or IBGP sessions between nodes belonging to different AS.
* Parallel EBGP sessions are established for all IP address families configured on the link[^BSESS]. See also [IPv6 support](#ipv6-support).

[^EB_D]: Unless you disabled EBGP sessions with the **bgp.sessions** parameter ([more details](bgp-advanced-node))

For more details, see the [Simple BGP](bgp_example/simple.md) and [EBGP Data Center Fabric](bgp_example/ebgp.md) examples.

(bgp-ebgp-lla)=
**IPv6 LLA Sessions**

*netlab* creates an IPv6 LLA EBGP session (interface EBGP session) when the **unnumbered** link- or interface attribute is set, or when **ipv6** interface address or link prefix is set to *True* (indicating LLA-only IPv6 interface).

Use the **netlab show module --module bgp --feature ipv6_lla** command to display devices on which you can use this feature.

(bgp-ebgp-rfc8950)=
**EBGP Sessions on Unnumbered IPv4 Links**

*netlab* can use IPv6 EBGP sessions to transport IPv4 address family with IPv6 next hops (RFC 8950) -- the functionality commonly used to implement *interface EBGP sessions*. *netlab* will enable IPv4 AF over IPv6 LLA EBGP sessions when the **unnumbered** link- or interface attribute is set, or when **ipv4** interface address or link prefix is set to *True*.

Use the **netlab show module --module bgp --feature ipv6_lla** command to display devices on which you can use the IPv4 address family on IPv6 LLA EBGP sessions, and the **netlab show module --module bgp --feature rfc8950** command to display devices on which you can use the IPv4 address family on regular IPv6 EBGP sessions.

(bgp-ibgp-localas)=
**IBGP Sessions Resulting from Matching bgp.local_as on an EBGP Session**

When **bgp.local_as** is configured with the same value as the neighbor AS, the result is an IBGP session. Most platforms treat such `localas_ibgp` sessions no differently from regular `ibgp` sessions, but there could be subtle differences (and even bugs)

## IPv6 Support

All BGP configuration templates include IPv4 and IPv6 address family configuration. Both address families are treated identically, allowing you to build IPv4-only, IPv6-only, or dual-stack networks:

* _netlab_ configures an address family (IPv4 or IPv6) in the BGP routing process when the device has at least one interface with an address from that address family.
* BGP configuration uses separate BGP sessions for IPv4 and IPv6 address families[^BSESS]. Create [custom configuration templates](../custom-config-templates.md) to enable IPv6 AF over IPv4 BGP sessions or IPv4 AF over IPv6 BGP sessions.
* Whenever an IBGP neighbor has an IPv4 or IPv6 address on its loopback interface, an IBGP session is configured between the IPv4 or IPv6 addresses, and the IPv4 or IPv6 address family is enabled for that session.
* An EBGP IPv4 or IPv6 session is configured whenever a directly connected router in another AS has an IPv4 or IPv6 address on the directly connected link.

No additional checks are performed regarding the viability of IPv4 or IPv6 BGP sessions. For example:

* You could configure IPv6 addresses on loopback interfaces, but not P2P links. The IPv6 IBGP sessions would be configured, but would not work because the transport network would not support IPv6.
* You could configure IPv4 and IPv6 addresses throughout the network, but use OSPFv2 as the routing protocol. EBGP IPv6 sessions would work, but IBGP IPv6 sessions would not.
* You could configure addresses on individual nodes connected to an inter-AS link. If you configure IPv6 addresses on some nodes but not others, the system might configure useless EBGP sessions.

## Interaction with IGP

The BGP transformation module can set link *role* on links used for EBGP sessions. The link role (when not specified on the link itself) is set to the value of **defaults.bgp.ebgp_role** (default system value: **external**).

**Consequence:** The default settings exclude links with EBGP sessions from IGP processes ([more details](routing_external)). For more details, see the [Simple BGP Example](bgp_example/simple.md).

(bgp-community-propagation)=
## BGP Communities Propagation

The propagation of BGP communities over IBGP and EBGP sessions is controlled by the global or node-level **bgp.community** attribute.

The value of **bgp.community** attribute could be:

* A string: only specified communities will be propagated to IBGP and EBGP neighbors. In the following example, R1 propagates standard communities to all its neighbors.

```
nodes:
  r1:
    bgp:
      community: standard
```

* A list of strings -- all communities specified in the list will be propagated to IBGP and EBGP neighbors. In the following example, R1 propagates standard and extended communities to all its neighbors.

```
nodes:
  r1:
    bgp:
      community: [ standard, extended ]
```

* A dictionary with two keys: **ibgp** and **ebgp**. The value of each key could be a string or a list (see above). The following example sets a network-wide default -- send standard and extended communities to IBGP neighbors and standard communities to EBGP neighbors (this is the global default set in the built-in **topology-defaults.yml** file).

```
bgp:
  community: 
    ibgp: [ standard, extended ]
    ebgp: [ standard ]
```

* To override global defaults and stop community propagation, use an empty list as the **bgp.community** value. In the following example, R1 will not send any BGP communities to its BGP peers.

```
nodes:
  r1:
    bgp:
      community: []
```

The **bgp.community** values can contain these keywords:

* **standard**: Standard BGP communities (RFC 1997) and large BGP communities (RFC 8092) are sent to the neighbor[^NAL]. 
* **extended**: Extended BGP communities (RFC 4360) are sent to the neighbor.
* **large**: Large BGP communities (RFC 8092) are sent to the neighbor
* **2octet**: Standard BGP communities using 2-octet ASN (RFC 1997) are sent to the neighbor.

[^NAL]: Some devices might not propagate the large communities when using the **standard** keyword.

Only some devices support **large** and **2octet** keywords. Use the **[netlab show modules -m bgp](netlab-show-modules)** command to display BGP capabilities supported by individual devices and check the **community** column for more details. Devices without a value in that column support **standard** and **extended** keywords, but the meaning of the **standard** keyword might vary. Some devices (for example, Cisco IOSv and IOS XE) propagate large BGP communities as soon as the standard communities propagation is configured. In contrast, others (for example, Arista EOS) require an explicit configuration of **large** community propagation.

(bgp-confederations)=
## BGP Confederations

BGP confederations are defined in the global **bgp.confederation** dictionary. The dictionary keys are confederation AS numbers; the values are the lists of confederation members. For example, this is how you would define   confederation AS 65000 with members 65001, 65002, and 65003:

```
bgp.confederation:
  65000:
    members: [ 65001, 65002, 65003 ]
```

A confederation must have at least one member AS, and a member AS can belong to a single confederation; it cannot be a confederation AS itself. Lab devices must use confederation member AS numbers, not the confederation AS number.

EBGP sessions between confederation peers are built the same way as all other EBGP sessions; the session type is set to **confed_ebgp** to allow you to control address family activation and community propagation over confederation EBGP sessions.

BGP confederations usually assume a single IGP across all confederation members; _netlab_ bypasses that requirement with the **next-hop-self** option on confederation EBGP sessions.

The current _netlab_ implementation of BGP confederations does not support[^CWP]:

* Single IGP across the confederation members
* Confederation-wide BGP next hops (they are always changed at the member AS boundary)
* Confederation EBGP sessions in VRFs
* Confederation EBGP sessions in combination with BGP local-as functionality

[^CWP]: Note to people who prefer not to read the documentation: issues claiming one of these caveats does not work will be closed immediately and with extreme prejudice.

## Related Plugins

* [](plugin-bgp-domain)
* [](plugin-bgp-originate)
* [](plugin-bgp-policy)
* [](plugin-bgp-session)
* [](plugin-ebgp-multihop)

## More Examples

```eval_rst
.. toctree::
   :maxdepth: 1

   bgp_example/simple.md
   bgp_example/ibgp.md
   bgp_example/ebgp.md
```
