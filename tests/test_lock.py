"""Checks without network access that alpine.lock pins what the
declarations of the build name. After a change of build.conf, the world
file, or an APKBUILD, these tests fail until "just lock" runs.

They catch a stale lock in seconds, where the offline build would fail
only minutes in, when apk misses a package.
"""

import re
from collections import Counter

import pytest

from repository import (
    Lock,
    apkbuild_variables,
    build_settings,
    local_packages,
    read_lock,
    world_packages,
)

SHA256 = re.compile(r"[0-9a-f]{64}")


@pytest.fixture(scope="module")
def lock() -> Lock:
    return read_lock()


@pytest.fixture(scope="module")
def settings() -> dict[str, str]:
    return build_settings()


def locked_names(lock: Lock) -> set[str]:
    return {package.name for package in lock.packages}


def test_lock_pins_the_branch_of_build_conf(lock: Lock, settings: dict[str, str]) -> None:
    assert lock.branch == settings["ALPINE_BRANCH"], "run just lock"


def test_lock_pins_the_aports_commit_of_build_conf(lock: Lock, settings: dict[str, str]) -> None:
    commits = {file.commit for file in lock.aports_files}
    assert commits == {settings["APORTS_COMMIT"]}, "run just lock"


def test_lock_pins_packages_of_the_architecture_of_build_conf(
    lock: Lock, settings: dict[str, str]
) -> None:
    architectures = {package.arch for package in lock.packages}
    assert architectures == {settings["ARCH"]}, "run just lock"


def test_lock_pins_every_package_of_the_world(lock: Lock) -> None:
    alpine_packages = set(world_packages()) - local_packages()
    missing = sorted(alpine_packages - locked_names(lock))
    assert not missing, f"run just lock, which pins the world packages {missing}"


def test_lock_pins_every_builder_package(lock: Lock, settings: dict[str, str]) -> None:
    builder_packages = set(settings["BUILDER_PACKAGES"].split())
    missing = sorted(builder_packages - locked_names(lock))
    assert not missing, f"run just lock, which pins the builder packages {missing}"


@pytest.mark.parametrize("package", sorted(local_packages()))
def test_lock_pins_the_dependencies_of_a_local_package(lock: Lock, package: str) -> None:
    depends = set(apkbuild_variables(package).get("depends", "").split())
    missing = sorted(depends - locked_names(lock))
    assert not missing, f"run just lock, which pins the dependencies {missing} of {package}"


def test_lock_pins_each_package_once(lock: Lock) -> None:
    counts = Counter(package.name for package in lock.packages)
    duplicates = sorted(name for name, count in counts.items() if count > 1)
    assert not duplicates


def test_lock_pins_every_file_by_sha256(lock: Lock) -> None:
    checksums = [file.sha256 for file in lock.aports_files]
    checksums += [package.sha256 for package in lock.packages]
    malformed = [checksum for checksum in checksums if not SHA256.fullmatch(checksum)]
    assert not malformed
