"""The options and the shared fixtures of the tests."""

from collections.abc import Generator
from pathlib import Path

import pytest

from live_system import LiveSystem


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--iso",
        type=Path,
        help="the ISO that the boot tests boot, as just test passes it",
    )


@pytest.fixture(scope="session")
def iso(request: pytest.FixtureRequest) -> Path:
    path: Path | None = request.config.getoption("--iso")
    if path is None:
        pytest.fail("boot an ISO: pass --iso PATH, or run just test", pytrace=False)
    if not path.is_file():
        pytest.fail(f"read ISO {path}: no such file, run just build", pytrace=False)
    return path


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
