"""Boots the ISO in QEMU and reaches the live system as a user does: on
the serial console, which shows the SSH login of the boot, and over SSH
with the root password from there.

QEMU uses KVM when /dev/kvm is writable, and emulates the CPU otherwise.
UEFI boots need the OVMF firmware, whose files the environment variables
OVMF_CODE and OVMF_VARS locate.
"""

import os
import re
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

type Firmware = Literal["bios", "uefi"]
type Medium = Literal["cdrom", "usb"]

OVMF_CODE = Path(os.environ.get("OVMF_CODE", "/usr/share/OVMF/OVMF_CODE_4M.fd"))
OVMF_VARS = Path(os.environ.get("OVMF_VARS", "/usr/share/OVMF/OVMF_VARS_4M.fd"))

BOOT_TIMEOUT_SECONDS = 600
SHUTDOWN_TIMEOUT_SECONDS = 60
COMMAND_TIMEOUT_SECONDS = 600

# diskbench needs room for the working set of a run plus 1 GiB. The file
# is sparse, so it takes no space until the run writes.
TARGET_DISK_BYTES = 2 * 1024**3

# The system UUID that the firmware of each test machine reports, which
# the names towards servers derive from.
SYSTEM_UUID = "5f2c3a9e-8b1d-4c6e-9a7f-0d4b2e1c3a5b"

# The network of QEMU announces this IPv6 prefix in its router
# advertisements, and the network interface has this MAC address.
IPV6_PREFIX = "fd00:1234:5678::"
MAC_ADDRESS = "52:54:00:12:34:56"

# live-info prints the login as lines such as "  password  WORDS" and
# "  host key  SHA256:... (ED25519)". The console may show it more than
# once, and the last one counts.
PASSWORD_LINE = re.compile(r"^  password  (\S+)$", re.MULTILINE)
HOST_KEY_LINE = re.compile(r"^  host key  (SHA256:\S+) ", re.MULTILINE)


class LiveSystemError(Exception):
    """The live system did not behave as a user expects."""


@dataclass(frozen=True)
class BootSetup:
    firmware: Firmware
    medium: Medium

    def __str__(self) -> str:
        return f"{self.firmware}-{self.medium}"


@dataclass(frozen=True)
class ConsoleLogin:
    password: str
    host_key: str


def parse_console_login(console: str) -> ConsoleLogin | None:
    passwords = PASSWORD_LINE.findall(console)
    host_keys = HOST_KEY_LINE.findall(console)
    if not passwords or not host_keys:
        return None
    return ConsoleLogin(password=passwords[-1], host_key=host_keys[-1])


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def accelerator_args() -> list[str]:
    if os.access("/dev/kvm", os.R_OK | os.W_OK):
        return ["-accel", "kvm", "-cpu", "host"]
    return ["-accel", "tcg", "-cpu", "max"]


def firmware_args(firmware: Firmware, work: Path) -> list[str]:
    match firmware:
        case "bios":
            # SeaBIOS is the default firmware of QEMU.
            return []
        case "uefi":
            if not (OVMF_CODE.is_file() and OVMF_VARS.is_file()):
                raise LiveSystemError(
                    f"read OVMF firmware {OVMF_CODE} and {OVMF_VARS}: set OVMF_CODE and OVMF_VARS"
                )
            variables = work / "ovmf-vars.fd"
            shutil.copyfile(OVMF_VARS, variables)
            return [
                "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={OVMF_CODE}",
                "-drive", f"if=pflash,format=raw,unit=1,file={variables}",
            ]  # fmt: skip


def medium_args(medium: Medium, iso: Path) -> list[str]:
    match medium:
        case "cdrom":
            return [
                "-drive", f"if=none,id=boot,format=raw,media=cdrom,readonly=on,file={iso}",
                "-device", "ide-cd,drive=boot,bootindex=0",
            ]  # fmt: skip
        case "usb":
            return [
                "-device", "qemu-xhci,id=xhci",
                "-drive", f"if=none,id=boot,format=raw,readonly=on,file={iso}",
                "-device", "usb-storage,bus=xhci.0,drive=boot,bootindex=0",
            ]  # fmt: skip


class LiveSystem:
    """A live system in QEMU, with a second, empty disk at /dev/vda for
    benchmarks, and its SSH server at a port of 127.0.0.1. QEMU records
    the network traffic of the live system in its network capture."""

    def __init__(self, iso: Path, setup: BootSetup, work: Path) -> None:
        self.iso = iso
        self.setup = setup
        self.work = work
        self.serial_log = work / "serial.log"
        self.network_capture = work / "network.pcap"
        self.ssh_port = free_port()
        self.login: ConsoleLogin | None = None
        self.scanned_host_key: str | None = None
        self._known_hosts = work / "known_hosts"
        self._askpass = work / "askpass"
        self._qemu: subprocess.Popen[bytes] | None = None

    def _qemu_command(self) -> list[str]:
        target_disk = self.work / "target.img"
        report_errors = "werror=report,rerror=report"
        forward_ssh = f"hostfwd=tcp:127.0.0.1:{self.ssh_port}-:22"
        with target_disk.open("wb") as disk:
            disk.truncate(TARGET_DISK_BYTES)
        # A reboot ends QEMU, so a kernel panic fails instead of booting
        # the live system again. When the host cannot write the disk image,
        # for example because its filesystem is full, QEMU would pause the
        # live system. It reports the error to the live system instead, so
        # the test fails with it.
        return [
            "qemu-system-x86_64",
            "-machine", "q35",
            "-m", "2048",
            "-smp", "2",
            "-display", "none",
            "-monitor", "none",
            "-no-reboot",
            "-uuid", SYSTEM_UUID,
            "-serial", f"file:{self.serial_log}",
            "-netdev", f"user,id=net,ipv6-net={IPV6_PREFIX}/64,{forward_ssh}",
            "-device", f"virtio-net-pci,netdev=net,mac={MAC_ADDRESS}",
            "-object", f"filter-dump,id=capture,netdev=net,file={self.network_capture}",
            "-drive", f"if=none,id=target,format=raw,{report_errors},file={target_disk}",
            "-device", "virtio-blk-pci,drive=target",
            *accelerator_args(),
            *firmware_args(self.setup.firmware, self.work),
            *medium_args(self.setup.medium, self.iso),
        ]  # fmt: skip

    def boot(self) -> None:
        with (self.work / "qemu.log").open("wb") as qemu_log:
            self._qemu = subprocess.Popen(
                self._qemu_command(), stdout=qemu_log, stderr=subprocess.STDOUT
            )

    def is_running(self) -> bool:
        return self._qemu is not None and self._qemu.poll() is None

    def console(self) -> str:
        if not self.serial_log.exists():
            return ""
        # The console ends lines with carriage returns as well, which the
        # newline translation of read_text would turn into blank lines.
        return self.serial_log.read_bytes().decode(errors="replace").replace("\r", "")

    def console_tail(self, lines: int = 60) -> str:
        return "\n".join(self.console().splitlines()[-lines:])

    def _fail(self, message: str) -> LiveSystemError:
        qemu_log = (self.work / "qemu.log").read_text(errors="replace")
        return LiveSystemError(
            f"{message}\n--- QEMU ---\n{qemu_log}\n--- serial console ---\n{self.console_tail()}"
        )

    def wait_for_console_login(self) -> ConsoleLogin:
        deadline = time.monotonic() + BOOT_TIMEOUT_SECONDS
        while (login := parse_console_login(self.console())) is None:
            if not self.is_running():
                raise self._fail("QEMU exited before the console showed the SSH login")
            if time.monotonic() > deadline:
                raise self._fail(
                    f"the console showed no SSH login within {BOOT_TIMEOUT_SECONDS} seconds"
                )
            time.sleep(2)
        self.login = login
        return login

    def trust_host_key(self) -> str:
        """Records the host key that the SSH server presents, for ssh and
        scp to check. Whether it matches the console is for a test to
        decide."""
        scan = subprocess.run(
            ["ssh-keyscan", "-T", "10", "-t", "ed25519", "-p", str(self.ssh_port), "127.0.0.1"],
            capture_output=True,
            text=True,
        )
        if not scan.stdout:
            raise self._fail(f"scan the host key of the SSH server: {scan.stderr.strip()}")
        self._known_hosts.write_text(scan.stdout)
        fingerprint = subprocess.run(
            ["ssh-keygen", "-lf", str(self._known_hosts)],
            check=True,
            capture_output=True,
            text=True,
        )
        self.scanned_host_key = fingerprint.stdout.split()[1]
        return self.scanned_host_key

    def _ssh_options(self) -> list[str]:
        return [
            "-o", f"UserKnownHostsFile={self._known_hosts}",
            "-o", "StrictHostKeyChecking=yes",
            "-o", "PreferredAuthentications=password",
            "-o", "PubkeyAuthentication=no",
            "-o", "ConnectTimeout=10",
            "-o", "LogLevel=ERROR",
        ]  # fmt: skip

    def _password_environment(self) -> dict[str, str]:
        """ssh and scp read the password from an askpass program, which
        prints the password that the console showed."""
        if self.login is None:
            raise LiveSystemError("log in over SSH: the console showed no login yet")
        if not self._askpass.exists():
            self._askpass.write_text('#!/bin/sh\necho "$LIVE_SYSTEM_PASSWORD"\n')
            self._askpass.chmod(0o700)
        return os.environ | {
            "LIVE_SYSTEM_PASSWORD": self.login.password,
            "SSH_ASKPASS": str(self._askpass),
            "SSH_ASKPASS_REQUIRE": "force",
        }

    def _run_client(self, command: list[str], description: str, timeout: float) -> str:
        result = subprocess.run(
            command,
            env=self._password_environment(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if result.returncode != 0:
            raise LiveSystemError(
                f"{description}: exit status {result.returncode}\n{result.stdout}{result.stderr}"
            )
        return result.stdout

    def run(self, command: str, timeout: float = COMMAND_TIMEOUT_SECONDS) -> str:
        """Runs COMMAND as root over SSH, and returns its standard output."""
        ssh = ["ssh", *self._ssh_options(), "-p", str(self.ssh_port), "root@127.0.0.1", command]
        return self._run_client(ssh, f"run {command!r} on the live system", timeout)

    def copy_from(self, remote_path: str, local_dir: Path) -> None:
        source = f"root@127.0.0.1:{remote_path}"
        scp = ["scp", *self._ssh_options(), "-P", str(self.ssh_port), source, f"{local_dir}/"]
        self._run_client(scp, f"copy {remote_path} from the live system", COMMAND_TIMEOUT_SECONDS)

    def power_off(self) -> None:
        # The connection may close before ssh reads the exit status of
        # poweroff, so the end of QEMU decides.
        with suppress(LiveSystemError, subprocess.TimeoutExpired):
            self.run("poweroff", timeout=30)
        deadline = time.monotonic() + SHUTDOWN_TIMEOUT_SECONDS
        while self.is_running():
            if time.monotonic() > deadline:
                raise self._fail(
                    f"the live system did not power off within {SHUTDOWN_TIMEOUT_SECONDS} seconds"
                )
            time.sleep(1)

    def kill(self) -> None:
        if self._qemu is not None and self._qemu.poll() is None:
            self._qemu.kill()
            self._qemu.wait()


@contextmanager
def booted_live_system(iso: Path, setup: BootSetup, work: Path) -> Iterator[LiveSystem]:
    """Boots the live system, waits for the SSH login on its console, and
    powers it off at the end. QEMU ends in any case."""
    system = LiveSystem(iso, setup, work)
    system.boot()
    try:
        system.wait_for_console_login()
        system.trust_host_key()
        yield system
        system.power_off()
    finally:
        system.kill()
