"""Checks the zfs feature on the live system. With the feature, OpenZFS
creates and destroys a pool, and the live system imports no pool at boot.
Without it, the ISO holds no part of OpenZFS, which CI checks for every
ISO that it builds.
"""

import pytest

from live_system import LiveSystem

pytestmark = pytest.mark.boot

# A pool on a file in RAM, which the check destroys again.
POOL_CHECK = """
set -e
modprobe zfs
truncate -s 256M /root/zfs-test.img
zpool create diskbench-test /root/zfs-test.img
zpool list -H -o name,health diskbench-test
zpool destroy diskbench-test
rm /root/zfs-test.img
"""

# The kernel modules of OpenZFS, zfs and spl, its Solaris Porting Layer.
OPENZFS_MODULES = ("zfs.ko", "spl.ko")

# The packages of OpenZFS on the boot medium: zfs, zfs-libs, and others.
OPENZFS_PACKAGE_PREFIXES = ("zfs", "spl")


@pytest.mark.with_feature("zfs")
def test_zfs_creates_and_destroys_a_pool(live_system: LiveSystem) -> None:
    assert live_system.run(POOL_CHECK).split() == ["diskbench-test", "ONLINE"]


@pytest.mark.with_feature("zfs")
def test_zfs_imports_no_pool_at_boot(live_system: LiveSystem) -> None:
    assert live_system.run("find /etc/runlevels -name 'zfs*'") == ""


@pytest.mark.without_feature("zfs")
def test_iso_without_zfs_holds_no_openzfs_module(live_system: LiveSystem) -> None:
    modules = live_system.run("find /.modloop/modules -name '*.ko*'").split()
    assert modules, "the modloop holds no kernel modules"
    openzfs = [path for path in modules if path.rsplit("/", 1)[-1].startswith(OPENZFS_MODULES)]
    assert not openzfs


@pytest.mark.without_feature("zfs")
def test_iso_without_zfs_holds_no_openzfs_package(live_system: LiveSystem) -> None:
    packages = live_system.run("ls /media/*/apks/*/").split()
    assert "APKINDEX.tar.gz" in packages, "found no boot repository on the boot medium"
    openzfs = [name for name in packages if name.startswith(OPENZFS_PACKAGE_PREFIXES)]
    assert not openzfs


@pytest.mark.without_feature("zfs")
def test_iso_without_zfs_holds_no_openzfs_command(live_system: LiveSystem) -> None:
    assert live_system.run("command -v zpool zfs || true") == ""
