# zfs

Adds OpenZFS, to benchmark ZFS pools: the ZFS kernel module and the zpool and zfs commands.

The kernel module comes with the other modules of the kernel, and the build pins it to the exact version of the kernel. The live system starts no ZFS service, so it imports no pool at boot. To use a pool on the disks of the computer, import it yourself:

```sh
zpool import
zpool import POOL
```

Replace `POOL` with the name of a pool that the first command lists.

## Licence

OpenZFS is under the Common Development and Distribution License (CDDL), and Linux is under the GNU General Public License version 2. Whether a Linux system with OpenZFS as a kernel module may be distributed is a matter of debate, which no court has settled. For that reason, CI and the releases of this repository never build or publish an ISO with this feature. Build it yourself, for your own use. If you give such an ISO to others, the licence question is yours to answer.
