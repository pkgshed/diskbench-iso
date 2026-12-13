"""Checks the release archive of the ISO, the zip that releases publish:
it holds the ISO and the licences folder below a directory of the same
name, in a form that does not depend on the build host. The licences
folder holds the licence files of linux-firmware that alpine.lock pins.
The boot medium of the live system holds the same licences folder, which
lists every package of the live system.
"""

import hashlib
import zipfile
from pathlib import Path

import pytest

from live_system import LiveSystem
from repository import read_lock

pytestmark = pytest.mark.boot

READ_BYTES = 1024 * 1024


@pytest.fixture(scope="session")
def release_archive(iso: Path) -> Path:
    path = iso.with_suffix(".zip")
    if not path.is_file():
        pytest.fail(f"read release archive {path}: no such file, run just build", pytrace=False)
    return path


def listed_packages(package_list: str) -> set[str]:
    """Returns the names of the packages of a PACKAGES.txt: the first word
    of each line that starts an entry, after the introduction."""
    entries = package_list.split("\n\n", 1)[1]
    return {line.split()[0] for line in entries.splitlines() if line and not line.startswith(" ")}


def test_release_archive_holds_the_iso_and_the_licences(release_archive: Path, iso: Path) -> None:
    with zipfile.ZipFile(release_archive) as archive:
        names = archive.namelist()
    directory = f"{iso.stem}/"
    assert f"{directory}{iso.name}" in names
    assert f"{directory}licenses/PACKAGES.txt" in names
    assert f"{directory}licenses/README.txt" in names
    others = [
        name
        for name in names
        if name != f"{directory}{iso.name}" and not name.startswith(f"{directory}licenses/")
    ]
    assert not others


def test_release_archive_holds_the_tested_iso(release_archive: Path, iso: Path) -> None:
    archived = hashlib.sha256()
    with (
        zipfile.ZipFile(release_archive) as archive,
        archive.open(f"{iso.stem}/{iso.name}") as entry,
    ):
        while chunk := entry.read(READ_BYTES):
            archived.update(chunk)
    tested = hashlib.sha256()
    with iso.open("rb") as file:
        while chunk := file.read(READ_BYTES):
            tested.update(chunk)
    assert archived.hexdigest() == tested.hexdigest()


# Sorted entries, all stored with one time and without the extra
# attributes of the build host, make the bytes of the archive depend on
# its files only.
def test_release_archive_does_not_depend_on_the_build_host(release_archive: Path) -> None:
    with zipfile.ZipFile(release_archive) as archive:
        entries = archive.infolist()
    names = [entry.filename for entry in entries]
    assert names == sorted(names)
    assert {entry.compress_type for entry in entries} == {zipfile.ZIP_STORED}
    assert len({entry.date_time for entry in entries}) == 1
    assert not [entry.filename for entry in entries if entry.extra]


def test_release_archive_holds_the_locked_firmware_licences(
    release_archive: Path, iso: Path
) -> None:
    sources = f"{iso.stem}/licenses/sources/linux-firmware/"
    with zipfile.ZipFile(release_archive) as archive:
        archived = {
            name.removeprefix(sources): hashlib.sha256(archive.read(name)).hexdigest()
            for name in archive.namelist()
            if name.startswith(sources)
        }
    locked = {file.path: file.sha256 for file in read_lock().firmware_licences}
    assert archived == locked


def test_boot_medium_holds_the_licences_of_the_release_archive(
    live_system: LiveSystem, release_archive: Path, iso: Path
) -> None:
    with zipfile.ZipFile(release_archive) as archive:
        archived = archive.read(f"{iso.stem}/licenses/PACKAGES.txt").decode()
    assert live_system.run("cat /media/*/licenses/PACKAGES.txt") == archived


def test_licences_list_every_package_of_the_live_system(live_system: LiveSystem) -> None:
    listed = listed_packages(live_system.run("cat /media/*/licenses/PACKAGES.txt"))
    installed = set(live_system.run("apk info").split())
    assert installed - listed == set()
    assert {"diskbench", "linux-lts", "busybox"} <= listed
