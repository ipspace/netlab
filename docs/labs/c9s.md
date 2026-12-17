(lab-c9s)=
# Using clabernetes with *netlab*

[clabernetes](https://containerlab.dev/manual/clabernetes/) (c9s) runs _containerlab_ topologies in a Kubernetes cluster. The **c9s** provider creates a _containerlab_ topology file and deploys it with the _containerlab_ **c9s** runtime; you need _containerlab_ and access to a Kubernetes cluster running _clabernetes_, but you don't need root privileges or a container runtime for the lab nodes on the host running _netlab_.

:::{admonition} AI-Generated Content
:class: note

The draft of this documentation was written by AI.
:::

```{warning}
The **c9s** provider is a work in progress. It can create, start, and stop a lab and display its status, but it cannot configure the lab devices yet. Use **[netlab up --no-config](netlab-up)** to start a lab.
```

```eval_rst
.. contents:: Table of Contents
   :depth: 2
   :local:
   :backlinks: none
```

## Requirements

To use the **c9s** provider, you need:

* _containerlab_ release 0.83.0 or later
* A Kubernetes cluster running _clabernetes_ release 0.11.0 or later (required by _containerlab_ 0.83.0). Labs with Linux nodes need a release newer than 0.12.1 (see [](c9s-limitations)). _containerlab_ stores the node data in persistent volumes (the cluster needs a default storage class) and exposes the node ports with LoadBalancer services.
* The **CLAB_KUBECONFIG** or **KUBECONFIG** environment variable pointing to the kubeconfig file of that cluster. Set the **CLAB_KUBE_CONTEXT** environment variable to use a context other than the current context of the kubeconfig file.

Use `provider: c9s` in the lab topology to select the **c9s** provider.

### Creating a Test Cluster

You can create a single-node test cluster with [kind](https://kind.sigs.k8s.io/) (Kubernetes in Docker) on a Linux host running Docker, and install _clabernetes_ into it with [Helm](https://helm.sh/):

```
$ export KUBECONFIG=~/netlab-c9s.kubeconfig
$ kind create cluster --name netlab
$ helm upgrade --install --wait --create-namespace --namespace c9s \
    clabernetes oci://ghcr.io/clabernetes/clabernetes/clabernetes
```

_kind_ writes the cluster credentials into the file specified in the **KUBECONFIG** environment variable; keep that variable set when you use _netlab_. The _kind_ cluster has a default storage class but no LoadBalancer implementation, so the lab nodes get no external addresses unless you install one (for example, MetalLB). _netlab_ does not need these addresses.

Use `kind delete cluster --name netlab` to remove the test cluster.

## Using the c9s Provider

The **c9s** provider [inherits the containerlab device settings](dev-devices-provider-inheritance) and uses the same [container images](clab-images). You can change the device settings for the **c9s** provider in the **defaults.devices._device_.c9s** dictionary, for example:

```
defaults.devices.frr.c9s.image: registry.example.com/frr:10.7.1
```

**netlab up** deploys the lab into the `c9s-`_lab_ Kubernetes namespace. The names of the lab nodes are _lab_-_node_; the _containerlab_ **c9s** runtime changes the lab and node names into Kubernetes names (for example, `R_1` becomes `r-1`). **netlab down** removes the lab, including the persistent volumes of the lab nodes.

You can use the node parameters described in [](clab-other-parameters) in the **c9s** node dictionary (for example, **c9s.env**), apart from **stages**, **start_after**, **network-mode**, and **runtime**. The **c9s.restart-policy** parameter can be `always` (default for Linux containers) or `unless-stopped`.

(c9s-limitations)=
## Limitations

_clabernetes_ cannot implement all _containerlab_ features, and the **c9s** provider does not support all _netlab_ features yet:

* You can use only point-to-point links between managed nodes. The **c9s** provider rejects [multi-access links and stub links](links-types) unless you [turn the stub links into loopbacks](links-loopback). It also rejects links with [unmanaged nodes](external-unmanaged); _containerlab_ would turn them into stub links.
* The _containerlab_ **c9s** runtime changes the node names into Kubernetes names (lowercase, with a dash instead of every run of other characters than letters, digits, and dashes, and without leading or trailing dashes); the node names have to be unique after that change.
* The lab name (the topology **name**, by default the name of the lab directory) has to be unique within the Kubernetes cluster after the same change. **netlab up** refuses to start a lab when the cluster runs a lab with the same name deployed from another _containerlab_ topology file, for example, by another user, and replaces a lab deployed from the same file (a leftover of the current lab). **netlab down** refuses to remove such a lab as well; use **netlab down --force** to clean up after a lab that could not start. _containerlab_ records the path of the topology file but not the host, so _netlab_ cannot tell apart the labs started from the same directory on different hosts.
* _clabernetes_ release 0.12.1 and older cannot deploy a node that belongs to more than one [group](topo-groups), and _netlab_ adds every Linux node to two groups. The _containerlab_ topology lists all groups of a node, and _clabernetes_ uses that list as a Kubernetes label value, which cannot contain commas.
* _clabernetes_ ignores the [management network](clab-mgmt-ip) settings. The lab nodes get the management IP addresses assigned by _netlab_, but you cannot reach them from the host running _netlab_ (**netlab status** displays them anyway).
* You cannot use [uplinks](clab-network-external) or [port forwarding](clab-port-forwarding). _clabernetes_ exposes a set of default ports and the container ports listed in **c9s.ports** on the LoadBalancer address of each lab node.
* You cannot combine the **c9s** provider with [other virtualization providers](labs-multi-provider), or use the _containerlab_ [stages or batches](clab-batches).
* You cannot use [external tools](tools-intro) or the [KinD plugin](plugin-kind). _netlab_ runs them as containers on the local host. Set **defaults.tools._tool_.enabled** to `False` in the lab topology to disable a tool [enabled in the user defaults](tools-enable-default).
* The **c9s** provider cannot execute configuration scripts within the container network namespace on the host (the **ns** configuration mode). Linux containers execute their configuration scripts within the containers. The BusyBox **ip** command in the default Linux container image ignores the bond parameters; use an image with the **iproute2** package to configure [link aggregation](module-lag) on Linux containers.
* The **c9s** provider does not map the `/etc/hosts`, `/etc/hostname`, and `/etc/resolv.conf` files into the containers (_clabernetes_ manages them), and rejects the **c9s.binds** that map other files into them.
* The **c9s** provider does not support [traffic control](links-netem), **netlab initial**, **netlab config**, **netlab connect**, **netlab exec**, **netlab capture**, or **netlab node** yet.
* The configuration templates of some devices use the _containerlab_ node data (for example, **clab.type**). **netlab create** fails for Nokia SR OS nodes (**sros** and **srsim** devices) with the **c9s** provider.
