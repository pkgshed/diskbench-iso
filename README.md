<h1 align="center">diskbench-iso</h1>

<p align="center">
  <strong>A live system on a USB stick or disc, to benchmark the disks of any computer with diskbench.</strong>
</p>

`diskbench-iso` builds a bootable ISO image of [Alpine Linux](https://alpinelinux.org) that runs from RAM and holds [diskbench](https://github.com/pkgshed/diskbench) with everything that it needs. Boot a computer from the image, log in over SSH with the password on its screen, and benchmark its disks without installing anything on it.

The image is for people who measure drives in computers that run another system, or none yet. The build is for people who want to know exactly what that image contains: every input is pinned, and the same commit and signing key give the same image, byte for byte.

## Features

The live system offers the following:

- **Boots anywhere.** One image boots with BIOS and with UEFI, from a disc or from a USB stick that you write it to.
- **Runs from RAM.** The live system writes nothing to the disks of the computer. Only the boot medium stays in use.
- **diskbench ready to run.** diskbench comes with fio and smartmontools, plus the tools to prepare a target: partitioning, filesystems, mdadm, LVM, cryptsetup, nvme-cli, and hdparm. lsusb and cyme show how a USB disk is connected, and dysk shows the free space of filesystems. tmux keeps long runs alive when an SSH connection drops.
- **SSH without a shared secret.** Each boot sets a new random root password, a diceware passphrase of five words, and creates new SSH host keys. The screen and the serial console show both, and nothing else does.
- **A serial console.** The boot loaders and the kernel write to the first serial port too, for servers without a screen.
- **IPv4 and IPv6.** DHCP, DHCPv6, and router advertisements set up the network, and the live system keeps its IPv6 address and its DHCP identity across boots. Over a direct cable, SSH reaches it through its IPv6 link-local address.
- **Network storage.** NVMe over TCP and RDMA, iSCSI, and CephFS connect from the live system, which keeps the same NVMe host NQN and iSCSI initiator name across boots. iperf3 and ethtool measure the network first.
- **Optional features.** Build the ISO yourself with features that the releases leave out, such as OpenZFS to benchmark ZFS pools, or the Ceph commands to benchmark RBD images.

The build offers the following:

- **Declarative.** A world file lists the packages of the live system, an overlay directory holds its configuration, APKBUILDs package what Alpine lacks, and each optional feature is a directory of its own.
- **Pinned.** Lock files pin every Alpine package by SHA-256, and `build.conf` pins the build container and the image builder of Alpine.
- **Reproducible.** The build runs in a Podman container without network access, from inputs that match their checksums.
- **Tested by booting.** The tests boot the image in QEMU with each firmware from each medium, log in over SSH, and run a short benchmark.

## Get started

To benchmark a disk with a released image, follow these steps:

1. Download the release archive and its checksum from the [releases page](https://github.com/pkgshed/diskbench-iso/releases), check the download, and unpack it:

   ```sh
   sha256sum --check diskbench-live-VERSION-x86_64.zip.sha256
   unzip diskbench-live-VERSION-x86_64.zip
   ```

   Replace `VERSION` with the version of the release, such as `1.0.0`. The archive holds the ISO and the `licenses` folder, which lists the software of the ISO with its licences. To check the signature as well, see [Verify a release](docs/build.md#verify-a-release).

2. Write the image to a USB stick, which loses all its data:

   ```sh
   sudo dd if=diskbench-live-VERSION-x86_64/diskbench-live-VERSION-x86_64.iso of=/dev/DEVICE bs=4M conv=fsync status=progress
   ```

   Replace `DEVICE` with the device of the USB stick, such as `sdb`. `lsblk` lists the devices.

3. Boot the computer from the USB stick. The screen shows the SSH login of this boot.

4. From your own computer, log in with the address and the password that the screen shows:

   ```sh
   ssh root@ADDRESS
   ```

5. Benchmark a disk; see [Use the live system](docs/live-system.md).

To build the image yourself, with optional features such as OpenZFS, see [Build the ISO](docs/build.md).

## Documentation

The following guides describe `diskbench-iso` in detail:

- [Use the live system](docs/live-system.md): boot the image, log in, prepare a target, connect network storage, run diskbench, and copy the run archives off.
- [Build the ISO](docs/build.md): build and test the image, keep its packages current, and publish a release.
- [Optional features](features/README.md): what a feature holds, and how to add one.
- [diskbench](https://github.com/pkgshed/diskbench#documentation): the profiles, options, and reports of diskbench itself.

## Licence

For the licence of `diskbench-iso`, see [LICENSE](LICENSE). The ISO holds packages of Alpine Linux, each under its own licence, diskbench under the MIT No Attribution licence, and the large wordlist of the EFF under the Creative Commons Attribution 3.0 United States licence. An optional feature can add software under other licences; see the `README.md` of each feature.

The build lists every package of the ISO with its licence in a `licenses` folder, together with the standard texts of the licences, the licence files that packages carry, and the licence files of linux-firmware. The folder lies at the root of the boot medium and next to the ISO in the release archive. Its `README.txt` describes what it holds, and what it lacks, and says where to find the source code of the packages.
