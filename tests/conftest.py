"""The options and the shared fixtures of the tests.

The boot tests boot the ISO with each firmware from each medium. Each
boot setup boots once, for the boot tests of every module. A boot test
that needs a feature, or its absence, says so with the markers
with_feature and without_feature, and the tests skip it for an ISO with
other features.
"""

from collections.abc import Generator, Iterator
from pathlib import Path

import pytest

from live_system import BootSetup, LiveSystem, booted_live_system
from repository import available_features

BOOT_SETUPS = [
    BootSetup(firmware="bios", medium="cdrom"),
    BootSetup(firmware="bios", medium="usb"),
    BootSetup(firmware="uefi", medium="cdrom"),
    BootSetup(firmware="uefi", medium="usb"),
]


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--iso",
        type=Path,
        help="the ISO that the boot tests boot, as just test passes it",
    )
    parser.addoption(
        "--features",
        default="",
        help="the features of the ISO, separated by spaces, as just test passes them",
    )


def selected_features(config: pytest.Config) -> frozenset[str]:
    return frozenset(config.getoption("--features").split())


@pytest.fixture(scope="session")
def iso(request: pytest.FixtureRequest) -> Path:
    path: Path | None = request.config.getoption("--iso")
    if path is None:
        pytest.fail("boot an ISO: pass --iso PATH, or run just test", pytrace=False)
    if not path.is_file():
        pytest.fail(f"read ISO {path}: no such file, run just build", pytrace=False)
    return path


@pytest.fixture(scope="session")
def features(request: pytest.FixtureRequest) -> frozenset[str]:
    """The features of the ISO under test."""
    names = selected_features(request.config)
    unknown = sorted(names - set(available_features()))
    if unknown:
        pytest.fail(f"select features {unknown}: no such features", pytrace=False)
    return names


@pytest.fixture(scope="session", params=BOOT_SETUPS, ids=str)
def live_system(
    request: pytest.FixtureRequest, iso: Path, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[LiveSystem]:
    setup: BootSetup = request.param
    with booted_live_system(iso, setup, tmp_path_factory.mktemp(str(setup))) as system:
        yield system


def pytest_runtest_setup(item: pytest.Item) -> None:
    features = selected_features(item.config)
    for marker in item.iter_markers("with_feature"):
        (feature,) = marker.args
        if feature not in features:
            pytest.skip(f"the ISO has no {feature} feature")
    for marker in item.iter_markers("without_feature"):
        (feature,) = marker.args
        if feature in features:
            pytest.skip(f"the ISO has the {feature} feature")


# A failed test of a live system shows the end of its serial console,
# which holds the messages of the boot.
@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    report = yield
    system = getattr(item, "funcargs", {}).get("live_system")
    if report.failed and isinstance(system, LiveSystem):
        report.sections.append(("serial console", system.console_tail()))
    return report
