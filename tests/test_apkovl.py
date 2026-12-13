"""Checks the apkovl, the archive of the files of the live system, as
mkimage/genapkovl-diskbench.sh writes it on the host. The archive must
hold the overlays and the world of the base and of the selected
features, with fixed owners and modes, and the same bytes in every run.
"""

import os
import shutil
import subprocess
import tarfile
from dataclasses import dataclass
from pathlib import Path

import pytest

from repository import ROOT, world_packages

GENAPKOVL = ROOT / "mkimage/genapkovl-diskbench.sh"
OVERLAY = ROOT / "overlay"
WORLD = ROOT / "world"
SOURCE_DATE_EPOCH = 1797109083


@dataclass(frozen=True)
class Feature:
    name: str
    overlay: Path
    world: Path


def write_apkovl(work: Path, overlays: list[Path], worlds: list[Path], features: str) -> Path:
    """Runs genapkovl-diskbench.sh as the build does, and returns the
    archive that it writes."""
    work.mkdir(parents=True)
    world = work / "world"
    world.write_text("".join(path.read_text() for path in worlds))
    environment = os.environ | {
        "DISKBENCH_OVERLAYS": " ".join(str(overlay) for overlay in overlays),
        "DISKBENCH_WORLD": str(world),
        "DISKBENCH_FEATURES": features,
        "ISO_VERSION": "1.0.0",
        "SOURCE_DATE_EPOCH": str(SOURCE_DATE_EPOCH),
    }
    subprocess.run(["sh", str(GENAPKOVL), "diskbench"], cwd=work, env=environment, check=True)
    return work / "diskbench.apkovl.tar.gz"


def read_member(archive: Path, name: str) -> str:
    with tarfile.open(archive) as apkovl:
        member = apkovl.extractfile(name)
        assert member is not None, f"{name} is no file"
        return member.read().decode()


@pytest.fixture
def example_feature(tmp_path: Path) -> Feature:
    """A feature with a file of its own, and a package."""
    directory = tmp_path / "example"
    (directory / "overlay/etc").mkdir(parents=True)
    (directory / "overlay/etc/example.conf").write_text("example\n")
    (directory / "world").write_text("# An example package.\nexample-package\n")
    return Feature("example", directory / "overlay", directory / "world")


def test_apkovl_holds_the_base_overlay_and_world(tmp_path: Path) -> None:
    archive = write_apkovl(tmp_path / "base", [OVERLAY], [WORLD], "")

    world = read_member(archive, "etc/apk/world").split()
    assert world == sorted(world_packages(WORLD))
    assert read_member(archive, "etc/inittab") == (OVERLAY / "etc/inittab").read_text()
    assert read_member(archive, "etc/diskbench-live-features") == ""


def test_apkovl_adds_the_files_and_the_world_of_a_feature(
    tmp_path: Path, example_feature: Feature
) -> None:
    archive = write_apkovl(
        tmp_path / "feature",
        [OVERLAY, example_feature.overlay],
        [WORLD, example_feature.world],
        example_feature.name,
    )

    assert "example-package" in read_member(archive, "etc/apk/world").split()
    assert read_member(archive, "etc/example.conf") == "example\n"
    assert read_member(archive, "etc/diskbench-live-features") == "example\n"


def test_apkovl_fixes_owners_modes_and_times(tmp_path: Path) -> None:
    archive = write_apkovl(tmp_path / "base", [OVERLAY], [WORLD], "")

    with tarfile.open(archive) as apkovl:
        members = apkovl.getmembers()
    assert {(member.uid, member.gid) for member in members} == {(0, 0)}
    assert {member.mtime for member in members} == {SOURCE_DATE_EPOCH}
    modes = {member.name: member.mode for member in members if not member.issym()}
    assert modes["etc"] == 0o755
    assert modes["etc/inittab"] == 0o644
    assert modes["usr/local/bin/live-info"] == 0o755


def test_apkovl_is_the_same_whatever_the_modes_and_times_of_the_checkout(tmp_path: Path) -> None:
    first = write_apkovl(tmp_path / "first", [OVERLAY], [WORLD], "")

    # A checkout with another umask and other times holds the same files.
    checkout = tmp_path / "checkout"
    shutil.copytree(OVERLAY, checkout)
    for path in [checkout, *checkout.rglob("*")]:
        path.chmod(path.stat().st_mode | 0o020)
        os.utime(path, (0, 0))
    second = write_apkovl(tmp_path / "second", [checkout], [WORLD], "")

    assert first.read_bytes() == second.read_bytes()
