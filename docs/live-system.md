# Use the live system

This guide is for people who boot the diskbench live system to benchmark the disks of a computer, or storage across the network. It shows how to boot the image, log in, prepare a target, connect network storage, run diskbench, and copy the run archives off before you shut down. For the profiles and options of diskbench, see the [diskbench documentation](https://github.com/pkgshed/diskbench#documentation).

## Before you begin

The live system needs the following:

- A computer with an x86-64 CPU, BIOS or UEFI firmware, and Secure Boot turned off. The boot loader of the image isn't signed, so firmware with Secure Boot refuses to start it.
- Enough RAM for the live system and the results of your runs. The boot tests give it 2 GiB.
- A USB stick or a disc with the image; see [Get started](../README.md#get-started).
- A computer with an SSH client to log in from, and a network with DHCP or IPv6 router advertisements, or a direct cable between the two computers. Without either, use the screen and keyboard of the computer.

The live system loads no GPU drivers, and the ISO holds no GPU firmware. The screen shows the console at the resolution that the firmware of the computer sets.

## Boot the live system

To boot the live system, follow these steps:

1. Plug in the USB stick or insert the disc.
2. Start the computer, and choose the boot medium in the boot menu of its firmware. The boot loader starts the live system after one second.
3. Wait for the SSH login on the screen. Root logs in on the screen without a prompt, and the system prints the following:

   ```text
   diskbench live 1.0.0, Alpine Linux 3.25.0, kernel 7.3.8-0-lts
     diskbench v0.2.0, fio-3.43, smartctl 7.5

   SSH login
     address   192.168.1.23
     user      root
     password  karma-stew-mummify-oblivion-hurled
     host key  SHA256:FQOb+M8ywmpvtedZI2vChCUrxP94FpoyPfrkH6yrLgQ (ED25519)

     ssh root@192.168.1.23
     scp 'root@192.168.1.23:results/*.diskbench.zip' .
   ```

   When a network link is up, the system waits up to 20 seconds for an address. To show the login again, for example after you plug in a network cable, run `live-info`.

Leave the boot medium in the computer while the live system runs, because the kernel loads its modules from it. diskbench refuses to benchmark the boot medium, because it's mounted.

## Log in

Each boot sets a new root password, and SSH gets new host keys. To log in over SSH, follow these steps:

1. On your own computer, run the `ssh` command that the screen shows:

   ```sh
   ssh root@ADDRESS
   ```

   Replace `ADDRESS` with the address on the screen.

2. Compare the fingerprint that `ssh` shows on the first connection with the host key on the screen, and accept it only if they match.
3. Enter the password from the screen.

The live system takes IPv4 addresses from DHCP, and IPv6 addresses from router advertisements and DHCPv6. Its IPv6 address derives from the hardware address of the network interface, so it stays the same at each boot, and DHCP servers see the same DUID at each boot; see [Grant the live system access](#grant-the-live-system-access).

### Log in over a direct cable

Without DHCP or a router, connect your computer to the live system with a network cable. Both computers give themselves an IPv6 link-local address, which starts with `fe80::`, so they reach each other without any setup. The screen shows a line for each interface of the live system with a link, under **Over a direct cable, without DHCP or a router**:

```sh
ssh root@fe80::5054:ff:fe12:3456%INTERFACE
```

Replace `INTERFACE` with the network interface of your own computer that the cable plugs into, such as `eth0` or `en7`. A link-local address needs it, because every interface has such an address. To copy run archives, put the address in brackets, as in `scp 'root@[fe80::5054:ff:fe12:3456%INTERFACE]:results/*.diskbench.zip' .`

### Other consoles

The other virtual consoles of the screen, and a serial console, show the same login before their login prompt. The serial console runs on the first serial port at 115200 baud, when the computer has one. Log in there as root with the password.

## Prepare a target

diskbench needs a target that it can overwrite: an empty directory on the filesystem under test, or an unused block device. A directory needs free space for the working set plus 1 GiB. For the details, see [Run benchmarks](https://github.com/pkgshed/diskbench/blob/main/docs/usage.md) in the diskbench documentation.

> **Warning:** Creating a filesystem destroys the data on the device. Check the device name with `lsblk` before you run `mkfs`.

To benchmark a disk through a new ext4 filesystem, follow these steps:

1. Find the disk under test:

   ```sh
   lsblk -o NAME,SIZE,MODEL,MOUNTPOINTS
   ```

2. Create the filesystem and mount it:

   ```sh
   mkfs.ext4 /dev/DEVICE
   mount /dev/DEVICE /mnt
   mkdir /mnt/bench
   ```

   Replace `DEVICE` with the device or the partition, such as `nvme0n1`.

For a disk attached over USB, check how it's connected before you benchmark it. `lsusb -t` and `cyme --tree` show the speed of its link, such as 480M for USB 2 or 10000M for 10 Gb/s, and its driver: `uas` is faster than `usb-storage`. A fast drive on a slow link measures the link, not the drive.

A drive in a Thunderbolt or USB4 enclosure appears as a disk only after the computer authorizes the enclosure. Desktop systems do this with a service that the live system lacks, so check the security level, and authorize the enclosure yourself:

```sh
cat /sys/bus/thunderbolt/devices/domain0/security
cat /sys/bus/thunderbolt/devices/*/authorized
echo 1 > /sys/bus/thunderbolt/devices/DEVICE/authorized
```

Replace `DEVICE` with the enclosure whose `authorized` file holds `0`, such as `0-1`. A security level of `none` needs no authorization. Thunderbolt carries less PCIe bandwidth than a fast NVMe drive can use, so a benchmark there measures the connection as much as the drive.

To see the free space of the mounted filesystems, run `dysk`. A target directory needs free space for the working set plus 1 GiB.

The live system also holds `mkfs.xfs`, `mkfs.btrfs`, `parted`, `sfdisk`, `mdadm`, `lvm`, and `cryptsetup`, to measure other filesystems and setups. An ISO that you build with the `zfs` feature holds `zpool` and `zfs` as well; see [zfs](../features/zfs/README.md).

## Benchmark network storage

diskbench measures storage across the network through a block device or a mounted filesystem, as it measures a local disk. The live system holds the clients of the kernel for NVMe over TCP and RDMA, iSCSI, and Ceph.

### Measure the network first

A benchmark across the network can't exceed the speed of the network. To measure the network, follow these steps:

1. Show the link speed of the network interface, such as `Speed: 25000Mb/s`:

   ```sh
   ethtool INTERFACE
   ```

   Replace `INTERFACE` with the network interface towards the storage, such as `eth1`. `ip link` lists the interfaces.

2. On a computer next to the storage, start an iperf3 server with `iperf3 -s`.
3. On the live system, measure in both directions:

   ```sh
   iperf3 -c SERVER
   iperf3 -c SERVER -R
   ```

   Replace `SERVER` with the address of the iperf3 server.

DHCP and router advertisements set up every interface with a link. iperf3 measures across IPv4 and IPv6 alike; to force one, add `-4` or `-6`. For a storage network without DHCP and router advertisements, set the address yourself, and the MTU if the network uses jumbo frames:

```sh
ip addr add ADDRESS/PREFIX dev INTERFACE
ip link set INTERFACE mtu 9000 up
```

For an IPv6 address, use `ip -6 addr add` with the same arguments.

### Grant the live system access

Servers often reserve addresses or grant access by the name of the host: DHCPv4 and DHCPv6 servers by its DUID, NVMe over Fabrics targets by its host NQN, and iSCSI targets by its initiator name. The live system derives all three from the system UUID in the firmware, so a computer keeps its names across boots. The login shows them under **Servers see this computer as**; add them to the reservations of the DHCP server and to the access list of the target. When the firmware has no usable system UUID, the boot warns about it, and the names change at each boot.

### Connect NVMe over TCP

To connect a subsystem of an NVMe over TCP target, run the following commands:

```sh
modprobe nvme-tcp
nvme discover -t tcp -a ADDRESS -s 4420
nvme connect -t tcp -a ADDRESS -s 4420 -n SUBSYSTEM_NQN
nvme list
```

Replace `ADDRESS` with the IPv4 or IPv6 address of the target, and `SUBSYSTEM_NQN` with an NQN that `nvme discover` lists. `nvme list` shows the new NVMe devices. For NVMe over RDMA, load `nvme-rdma` and use `-t rdma`. To disconnect, run `nvme disconnect -n SUBSYSTEM_NQN`.

The kernel of the live system supports neither TLS for NVMe over TCP nor the in-band authentication of NVMe hosts, so a target must not require them.

### Connect iSCSI

To log in to an iSCSI target, run the following commands:

```sh
rc-service iscsid start
iscsiadm -m discovery -t sendtargets -p ADDRESS
iscsiadm -m node -T TARGET_IQN -p ADDRESS --login
lsblk -o NAME,SIZE,TRAN
```

Replace `ADDRESS` with the address of the target, and `TARGET_IQN` with a target that the discovery lists. Put an IPv6 address in brackets, as in `-p '[fd00::10]'`. The disks of the target appear with the transport `iscsi`. To log out, run the login command with `--logout` instead of `--login`.

### Use Ceph

To mount CephFS, pass the addresses of the monitors and the key of a client:

```sh
mount -t ceph MONITOR:6789:/ /mnt -o name=CLIENT,secret=KEY
```

Replace `MONITOR` with the address of a monitor, in brackets for IPv6 as in `[fd00::10]`, `CLIENT` with the name of the Ceph client, such as `admin`, and `KEY` with its key. To benchmark an RBD image as a block device, build the ISO with the `ceph` feature, which adds the `rbd` command; see [ceph](../features/ceph/README.md).

## Run a benchmark

A long run must survive a lost SSH connection, so start it inside tmux. To run a benchmark, follow these steps:

1. Start a tmux session:

   ```sh
   tmux new-session -s bench
   ```

2. Preview the run, and start it:

   ```sh
   diskbench plan --target /mnt/bench --profile quick
   diskbench run --target /mnt/bench --profile quick --name "NAME"
   ```

   Replace `NAME` with a name for the run, such as `990 Pro 2TB, ext4`.

3. Optional: To leave the run, press Ctrl+B, then D. To return to it, run `tmux attach -t bench`.

When the run ends, diskbench prints the path of its run archive in the `results` directory of root, such as `/root/results/20261212T222504Z-990-pro-2tb-ext4.diskbench.zip`.

## Copy the run archives off

The live system runs from RAM, so the run archives are gone when it shuts down. To keep them, copy them to your own computer before you shut down:

```sh
scp 'root@ADDRESS:results/*.diskbench.zip' .
```

Replace `ADDRESS` with the address of the live system.

Without a network, copy the archives to a second USB stick:

```sh
mkdir -p /media/stick
mount /dev/PARTITION /media/stick
cp /root/results/*.diskbench.zip /media/stick/
umount /media/stick
```

Replace `PARTITION` with the partition of the USB stick, such as `sdc1`.

To look at the runs, open the archives in the viewer of diskbench on your own computer; see [The report](https://github.com/pkgshed/diskbench/blob/main/docs/report.md).

## Read the licences

The boot medium holds the `licenses` folder of the ISO. It lists every package of the live system with its licence and upstream project, and holds the texts of the licences:

```sh
less /media/*/licenses/README.txt
less /media/*/licenses/PACKAGES.txt
```

For firmware, `sources/linux-firmware/WHENCE` in the folder names the licence of each firmware file.

## Shut down

To shut the live system down, run the following command:

```sh
poweroff
```
