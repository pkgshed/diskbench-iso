"""Checks without network access that the lock files pin what the
declarations of the build name. After a change of build.conf, a world
file, or an APKBUILD, these tests fail until "just lock" runs.

They catch a stale lock in seconds, where the offline build would fail
only minutes in, when apk misses a package.
"""

import re
from collections import Counter

import pytest

from repository import (
    FEATURES_DIR,
    Lock,
    apkbuild_variables,
    available_features,
    build_settings,
    local_packages,
    read_lock,
    world_packages,
)

SHA256 = re.compile(r"[0-9a-f]{64}")
FEATURES = available_features()


@pytest.fixture(scope="module")
def lock() -> Lock:
    return read_lock()


@pytest.fixture(scope="module")
def settings() -> dict[str, str]:
    return build_settings()


def feature_lock(feature: str) -> Lock:
    path = FEATURES_DIR / feature / "alpine.lock"
    if not path.exists():
        pytest.fail(f"read {path.relative_to(FEATURES_DIR.parent)}: no such file, run just lock")
    return read_lock(path)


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
    checksums += [file.sha256 for file in lock.firmware_licences]
    checksums += [package.sha256 for package in lock.packages]
    checksums += [package.sha256 for name in FEATURES for package in feature_lock(name).packages]
    malformed = [checksum for checksum in checksums if not SHA256.fullmatch(checksum)]
    assert not malformed


def test_lock_pins_the_firmware_licences_of_the_locked_firmware(lock: Lock) -> None:
    firmware_versions = {
        package.version.rsplit("-r", 1)[0]
        for package in lock.packages
        if re.fullmatch(r"linux-firmware(-.+)?", package.name)
    }
    tags = {file.tag for file in lock.firmware_licences}
    assert tags == firmware_versions, "run just lock"


def test_lock_pins_the_licence_index_of_the_firmware(lock: Lock) -> None:
    paths = {file.path for file in lock.firmware_licences}
    assert "WHENCE" in paths, "WHENCE names the licence of each firmware file"
    assert any(path.startswith("LICENSES/") for path in paths), "run just lock"


@pytest.mark.parametrize("feature", FEATURES)
def test_feature_lock_pins_the_branch_and_architecture_of_build_conf(
    feature: str, settings: dict[str, str]
) -> None:
    locked = feature_lock(feature)
    assert locked.branch == settings["ALPINE_BRANCH"], "run just lock"
    assert {package.arch for package in locked.packages} <= {settings["ARCH"]}, "run just lock"


@pytest.mark.parametrize("feature", FEATURES)
def test_lock_pins_every_package_of_a_feature(lock: Lock, feature: str) -> None:
    world = set(world_packages(FEATURES_DIR / feature / "world")) - local_packages()
    pinned = locked_names(lock) | locked_names(feature_lock(feature))
    missing = sorted(world - pinned)
    assert not missing, f"run just lock, which pins the packages {missing} of {feature}"


# The base ISO, which CI builds, must hold nothing that only a feature
# adds, and each feature lock pins only what its feature adds.
@pytest.mark.parametrize("feature", FEATURES)
def test_feature_lock_pins_only_what_the_feature_adds(lock: Lock, feature: str) -> None:
    shared = sorted(locked_names(lock) & locked_names(feature_lock(feature)))
    assert not shared, f"run just lock, the base and {feature} both pin {shared}"
