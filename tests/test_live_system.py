"""Checks the live system as a user meets it, with any features: the
console shows the SSH login, root logs in over SSH with it, the tools
run, and a short benchmark leaves a run archive that scp copies back.
"""

import zipfile
from pathlib import Path

import pytest

from diceware import joins_words
from live_system import SYSTEM_UUID, LiveSystem
from repository import ROOT, apkbuild_variables, shell_variables

pytestmark = pytest.mark.boot

WORDLIST = "/usr/share/eff-wordlist/eff_large_wordlist.txt"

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


def test_short_benchmark_leaves_an_archive_that_scp_copies(
    live_system: LiveSystem, tmp_path: Path
) -> None:
    live_system.run(SHORT_RUN)
    live_system.copy_from("results/*.diskbench.zip", tmp_path)

    archives = list(tmp_path.glob("*.diskbench.zip"))
    assert len(archives) == 1
    with zipfile.ZipFile(archives[0]) as archive:
        assert "diskbench-archive.json" in archive.namelist()
