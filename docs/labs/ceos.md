(build-ceos)=
# Installing Arista EOS Container

To use Arista EOS with containerlab you need to register for a free account on [Arista's website](https://www.arista.com/en/login).  You then have two options to download the EOS container.

```{tip}
[Labs as Code (Part 2)](https://routerjockey.com/labs-as-code-part-2/) by Tony Mattke walks you through the cEOS image import and uses it in a multi-area OSPF and BGP lab.
```

## Option 1: Download the Container from Arista's Website

* Download cEOS from [Arista Software Download page](https://www.arista.com/en/support/software-download) (registration/login required)
* The downloaded file is a xzipped tar file. If it's saved as .tar file (that's what Chrome on MacOS does), rename it to .tar.xz file
* Unzip the file with `unxz filename`

cEOS tar archive does not contain the container image name (repository and tag); you have to set them when importing the archive into Docker image repository. To display the default cEOS container image name used by *netlab*, run `netlab show images -d eos`. You can use a different tag for your cEOS image (very useful if you want to test different cEOS versions), but then you'll have to specify it in your topology file.

* Install the Docker image with `docker image import <tar-filename> <tag>`, for example `docker image import cEOS64-lab-4.31.2F.tar ceos:4.31.2F`.

If you used a container tag that differs from _netlab_ defaults, specify it in the topology file ([more details](tutorial-release)). For example, to use cEOS 4.31.2F when _netlab_ expects a different container name, add the following line to the lab topology file:

```
defaults.devices.eos.clab.image: "ceos:4.31.2F"
```

Alternatively, if you want to use the same cEOS image in all your labs, add the following line to `~/.netlab.yml` [user defaults file](defaults-user-file) (replacing `ceos:4.31.2F` with your image tag).

```
devices.eos.clab.image: "ceos:4.31.2F"
```

## Option 2: Download the container using eos-downloader

See the [eos-downloader documentation](https://pypi.org/project/eos-downloader/) for details.

* Go to [the user portal page](https://www.arista.com/en/users/profile) and create a portal token to generate and record your token[^AC]
* Install eos-downloader:

```bash
pip install eos-downloader
```

* Follow the instructions via the [eos-downloader documentation](https://pypi.org/project/eos-downloader/).

[^AC]: Assuming you have an account with that capability. It looks like guest accounts cannot create API tokens.
