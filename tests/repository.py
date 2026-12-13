"""Reads the declarations of the repository: build.conf, the world file,
the APKBUILDs of the packages directory, the features, and the lock
files.

build.conf and the APKBUILDs are shell scripts, so a shell reads them,
exactly as the build does.
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGES_DIR = ROOT / "packages"
FEATURES_DIR = ROOT / "features"


def shell_variables(script: Path) -> dict[str, str]:
    """Returns the variables that sourcing SCRIPT sets, in a clean
    environment."""
    result = subprocess.run(
        ["env", "-i", "sh", "-c", 'set -a && . "$0" && env -0', str(script)],
        cwd=script.parent,
        check=True,
        capture_output=True,
        text=True,
    )
    assignments = (entry.partition("=") for entry in result.stdout.split("\0") if entry)
    return {name: value for name, _, value in assignments}


def build_settings() -> dict[str, str]:
    return shell_variables(ROOT / "build.conf")


def apkbuild_variables(package: str) -> dict[str, str]:
    return shell_variables(PACKAGES_DIR / package / "APKBUILD")


def local_packages() -> set[str]:
    """Returns the names of the packages that the build makes from the
    APKBUILDs of the packages directory."""
    return {apkbuild.parent.name for apkbuild in PACKAGES_DIR.glob("*/APKBUILD")}


def world_packages(world: Path = ROOT / "world") -> list[str]:
    """Returns the packages of a world file, as the build reads them:
    every word outside a comment. A missing file has none."""
    if not world.exists():
        return []
    lines = world.read_text().splitlines()
    return [word for line in lines for word in line.partition("#")[0].split()]


def available_features() -> list[str]:
    """Returns the names of the optional features, as the features
    directory defines them."""
    return sorted(path.name for path in FEATURES_DIR.iterdir() if path.is_dir())


@dataclass(frozen=True)
class LockedAportsFile:
    commit: str
    path: str
    sha256: str


@dataclass(frozen=True)
class LockedFirmwareLicence:
    tag: str
    path: str
    sha256: str


@dataclass(frozen=True)
class LockedPackage:
    arch: str
    repository: str
    name: str
    version: str
    sha256: str


@dataclass(frozen=True)
class Lock:
    branch: str
    aports_files: tuple[LockedAportsFile, ...]
    firmware_licences: tuple[LockedFirmwareLicence, ...]
    packages: tuple[LockedPackage, ...]


def read_lock(path: Path = ROOT / "alpine.lock") -> Lock:
    """Parses the records of alpine.lock, as scripts/lock.sh writes them."""
    branches: list[str] = []
    aports_files: list[LockedAportsFile] = []
    firmware_licences: list[LockedFirmwareLicence] = []
    packages: list[LockedPackage] = []

    for number, line in enumerate(path.read_text().splitlines(), start=1):
        if not line or line.startswith("#"):
            continue
        match line.split():
            case ["alpine", branch]:
                branches.append(branch)
            case ["aports", commit, file_path, sha256]:
                aports_files.append(LockedAportsFile(commit, file_path, sha256))
            case ["firmware-licence", tag, file_path, sha256]:
                firmware_licences.append(LockedFirmwareLicence(tag, file_path, sha256))
            case ["package", arch, repository, name, version, sha256]:
                packages.append(LockedPackage(arch, repository, name, version, sha256))
            case _:
                raise ValueError(f"parse {path.name} line {number}: unknown record {line!r}")

    if len(branches) != 1:
        raise ValueError(f"parse {path.name}: want one alpine record, found {len(branches)}")
    return Lock(branches[0], tuple(aports_files), tuple(firmware_licences), tuple(packages))
