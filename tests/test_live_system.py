"""Checks the live system as a user meets it, with any features: the
console shows the SSH login, root logs in over SSH with it, the tools
run, the GPU drivers stay unloaded without their firmware, and a short
benchmark leaves a run archive that scp copies back.
"""

import ipaddress
import zipfile
from pathlib import Path

import pytest

from diceware import joins_words
from live_system import IPV6_PREFIX, SYSTEM_UUID, LiveSystem
from network_capture import dhcpv4_client_identifiers
from repository import ROOT, apkbuild_variables, shell_variables

pytestmark = pytest.mark.boot

WORDLIST = "/usr/share/eff-wordlist/eff_large_wordlist.txt"

# SLAAC appends the EUI-64 of the MAC address 52:54:00:12:34:56 to the
# prefix: the MAC address with ff:fe in the middle, and the
# universal/local bit of the first byte flipped, 52 to 50.
# ip prints addresses in the canonical form of RFC 5952, which
# ipaddress writes as well.
SLAAC_ADDRESS = str(ipaddress.IPv6Address(f"{IPV6_PREFIX}5054:ff:fe12:3456"))
LINK_LOCAL_ADDRESS = "fe80::5054:ff:fe12:3456"

# The DUID-UUID of RFC 6355: the type 4, and the bytes of the UUID.
DUID = "00:04:" + ":".join(SYSTEM_UUID.replace("-", "")[i : i + 2] for i in range(0, 32, 2))

# The short run of the image check of diskbench: the fill, a queue depth
# test, which needs the asynchronous engine of fio, and a flush test, on
# ext4 on the second disk. diskbench writes the archive into the results
# directory below the home directory of root.
SHORT_RUN = """
set -e
mkfs.ext4 -q /dev/vda
mkdir -p /mnt/target
mount /dev/vda /mnt/target
mkdir /mnt/target/bench
diskbench run --target /mnt/target/bench --name "boot test" \
    --profile quick \
    --only prepare/fill,random/randread-4k-qd32,durability/write-4k-fdatasync \
    --size 64MiB --ramp-time 1s --runtime standard=3s
"""


def test_root_logs_in_over_ssh_with_the_password_on_the_console(live_system: LiveSystem) -> None:
    assert live_system.run("id -u").strip() == "0"


def test_ssh_host_key_matches_the_console(live_system: LiveSystem) -> None:
    assert live_system.login is not None
    assert live_system.scanned_host_key == live_system.login.host_key


def test_password_is_a_diceware_passphrase(live_system: LiveSystem) -> None:
    word_count = int(shell_variables(ROOT / "overlay/etc/conf.d/live-password")["words"])
    wordlist = {line.split("\t")[1] for line in live_system.run(f"cat {WORDLIST}").splitlines()}
    assert live_system.login is not None
    assert joins_words(live_system.login.password, wordlist, word_count)


def test_only_root_can_read_the_password(live_system: LiveSystem) -> None:
    modes = live_system.run("stat -c '%a %U %n' /etc/issue /run/live-password")
    assert modes.splitlines() == ["600 root /etc/issue", "600 root /run/live-password"]


def test_live_system_names_the_features_of_the_iso(
    live_system: LiveSystem, features: frozenset[str]
) -> None:
    named = live_system.run("cat /etc/diskbench-live-features").split()
    assert sorted(named) == sorted(features)


def test_diskbench_reports_the_packaged_version(live_system: LiveSystem) -> None:
    version = apkbuild_variables("diskbench")["pkgver"]
    assert live_system.run("diskbench --version").strip() == f"diskbench v{version}"


@pytest.mark.parametrize(
    "command",
    [
        "fio --version",
        "smartctl --version",
        "nvme version",
        "lsblk --version",
        "mount --version",
        "tmux -V",
        "rsync --version",
        "lsusb --version",
        "cyme --version",
        "dysk --version",
        "iperf3 --version",
        "ethtool --version",
        "iscsiadm --version",
    ],
)
def test_tool_runs(live_system: LiveSystem, command: str) -> None:
    live_system.run(command)


# Router advertisements and SLAAC take a few seconds after boot, so each
# check waits for its result first.
def wait_and_show(check: str, show: str) -> str:
    return f"for i in $(seq 30); do {check} && break; sleep 1; done; {show}"


def test_slaac_address_derives_from_the_mac_address(live_system: LiveSystem) -> None:
    show = "ip -o -6 addr show scope global"
    addresses = live_system.run(wait_and_show(f"{show} | grep -q -F ' {SLAAC_ADDRESS}/64 '", show))
    assert f" {SLAAC_ADDRESS}/64 " in addresses


def test_ipv6_default_route_comes_from_the_router_advertisement(live_system: LiveSystem) -> None:
    show = "ip -6 route show default"
    routes = live_system.run(wait_and_show(f"{show} | grep -q 'via fe80::'", show))
    assert routes.startswith("default via fe80::")


def test_live_info_shows_the_direct_cable_login(live_system: LiveSystem) -> None:
    assert f"ssh root@{LINK_LOCAL_ADDRESS}%INTERFACE" in live_system.run("live-info")


def test_dhcp_duid_derives_from_the_system_uuid(live_system: LiveSystem) -> None:
    assert live_system.run("cat /var/lib/dhcpcd/duid").strip() == DUID


# dhcpcd reads the DUID when it starts. Had it started before the
# live-identity service, it would have sent a DUID of its own, which the
# file of the service would not show.
def test_dhcpv4_messages_carry_the_duid(live_system: LiveSystem) -> None:
    identifiers = dhcpv4_client_identifiers(live_system.network_capture.read_bytes())
    assert identifiers, "the live system sent no DHCPv4 message with a client identifier"
    duid = bytes.fromhex(DUID.replace(":", ""))
    # The client identifier of RFC 4361: the type 255, an IAID, the DUID.
    assert {(identifier[0], identifier[5:]) for identifier in identifiers} == {(255, duid)}


def test_storage_names_derive_from_the_system_uuid(live_system: LiveSystem) -> None:
    hostnqn = f"nqn.2014-08.org.nvmexpress:uuid:{SYSTEM_UUID}"
    assert live_system.run("cat /etc/nvme/hostnqn").strip() == hostnqn
    assert live_system.run("cat /etc/nvme/hostid").strip() == SYSTEM_UUID
    assert live_system.run("nvme show-hostnqn").strip() == hostnqn
    initiator_name = f"InitiatorName=iqn.2016-04.com.open-iscsi:{SYSTEM_UUID}"
    assert live_system.run("cat /etc/iscsi/initiatorname.iscsi").strip() == initiator_name


# The live system has no udev, so lsusb reads the devices from sysfs. The
# USB stick of the usb boot setup is a mass storage device, which
# usb-storage drives.
def test_lsusb_shows_the_driver_of_a_usb_disk(live_system: LiveSystem) -> None:
    if live_system.setup.medium != "usb":
        pytest.skip("only the usb boot setup has a USB disk")
    assert "Driver=usb-storage" in live_system.run("lsusb -t")


# The modloop leaves out the firmware of the GPU drivers, and keeps the
# firmware of other drivers, such as that of Realtek network cards.
GPU_FIRMWARE = {"amdgpu", "i915", "nvidia", "radeon", "xe"}
GPU_DRIVERS = ["amdgpu", "i915", "nouveau", "radeon", "xe"]


def test_modloop_leaves_out_the_gpu_firmware(live_system: LiveSystem) -> None:
    firmware = set(live_system.run("ls /lib/firmware/").split())
    assert firmware & GPU_FIRMWARE == set()
    assert "rtl_nic" in firmware


# mdev and hwdrivers load the drivers of the hardware with modprobe -b,
# which skips blacklisted drivers. Without the blacklist, modprobe loads
# a GPU driver even without its hardware, so the test needs none.
@pytest.mark.parametrize("driver", GPU_DRIVERS)
def test_hardware_detection_skips_a_gpu_driver(live_system: LiveSystem, driver: str) -> None:
    module = live_system.run(f"find /lib/modules/$(uname -r) -name '{driver}.ko*'")
    assert module.strip(), f"the kernel has no {driver} module"
    live_system.run(f"modprobe -b -q {driver} || true")
    loaded = {line.split()[0] for line in live_system.run("cat /proc/modules").splitlines()}
    assert driver not in loaded


def test_boot_medium_holds_no_system_map(live_system: LiveSystem) -> None:
    boot_files = live_system.run("ls /media/*/boot/").split()
    assert "vmlinuz-lts" in boot_files
    assert not [name for name in boot_files if name.startswith("System.map")]


def test_short_benchmark_leaves_an_archive_that_scp_copies(
    live_system: LiveSystem, tmp_path: Path
) -> None:
    live_system.run(SHORT_RUN)
    live_system.copy_from("results/*.diskbench.zip", tmp_path)

    archives = list(tmp_path.glob("*.diskbench.zip"))
    assert len(archives) == 1
    with zipfile.ZipFile(archives[0]) as archive:
        assert "diskbench-archive.json" in archive.namelist()
