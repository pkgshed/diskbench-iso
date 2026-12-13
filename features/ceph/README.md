# ceph

Adds the Ceph commands rbd, rados, and ceph, to benchmark RBD images as block devices.

The kernel of the base ISO holds the Ceph clients already: rbd for RBD images, and ceph for CephFS. The base ISO mounts CephFS without this feature; see [Benchmark network storage](../../docs/live-system.md#benchmark-network-storage). Mapping an RBD image needs the rbd command, which this feature adds with the Ceph libraries and Python. The live system holds them in RAM, about 88 MB, which is why they are optional. The live system starts no Ceph service.

To map an image, copy the configuration and the keyring of a client to the live system, and map the image:

```sh
mkdir -p /etc/ceph
scp ADMIN_HOST:/etc/ceph/ceph.conf ADMIN_HOST:/etc/ceph/ceph.client.CLIENT.keyring /etc/ceph/
rbd map POOL/IMAGE --id CLIENT
```

Replace the following:

- `ADMIN_HOST`: a host of the cluster that holds the files.
- `CLIENT`: the name of the Ceph client, such as `admin`.
- `POOL` and `IMAGE`: the pool and the name of the RBD image.

`rbd map` prints the block device of the image, such as `/dev/rbd0`, which diskbench benchmarks like any other device. To unmap it, run `rbd unmap /dev/rbd0`.
