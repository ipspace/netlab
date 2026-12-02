(build-netscaler)=
# Using a Netscaler Container

We tested Netscaler release 13.1 and made the Dockerfile needed to build a container that's easy to start in _netlab_ available as part of _netlab_ release 25.11.

To add a Netscaler node to a _netlab_ lab topology:

* Build a local **netlab/netscaler** container with `netlab clab build netscaler`
* Use the **netscaler** device to add the load balancer to a lab topology:

```
nodes:
  lb1:
    provider: clab
    device: netscaler
```

* With the **netscaler** device, _netlab_ configures the hostname, the interfaces, and their IPv4 addresses (as SNIPs). **netlab connect** and SSH as user `clab` (password `clab@123`) start the Netscaler CLI. Use `docker exec -it <container> bash` to get a Linux shell.
* Use the **linux** device with the **netlab/netscaler** image if you want to configure the Netscaler yourself. _netlab_ does not configure the Netscaler, and you'll get a bash shell when you connect to the node with **netlab connect**. Use the **nscli** command to start the Netscaler CLI, and log in with username `clab` and password `clab@123`.

You'll find even more details [in this Github discussion](https://github.com/ipspace/netlab/discussions/2732).
