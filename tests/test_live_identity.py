"""Checks how the live-identity service of the live system reads the
system UUID, which the names towards servers derive from, and how it
writes the DUID. A placeholder UUID that many computers share, or none,
must yield nothing, so that the service picks a random UUID instead.
"""

import subprocess
from pathlib import Path

import pytest

from repository import ROOT

SERVICE = ROOT / "overlay/etc/init.d/live-identity"


def system_uuid(uuid_file: Path) -> str:
    """Runs system_uuid of the service with the UUID file in the argument,
    and returns what it prints."""
    result = subprocess.run(
        ["sh", "-c", '. "$1" && uuid_file=$2 && system_uuid', "sh", str(SERVICE), str(uuid_file)],
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def test_system_uuid_prints_a_uuid_in_lowercase(tmp_path: Path) -> None:
    uuid_file = tmp_path / "product_uuid"
    uuid_file.write_text("5F2C3A9E-8B1D-4C6E-9A7F-0D4B2E1C3A5B\n")
    assert system_uuid(uuid_file) == "5f2c3a9e-8b1d-4c6e-9a7f-0d4b2e1c3a5b"


@pytest.mark.parametrize(
    "content",
    [
        "00000000-0000-0000-0000-000000000000\n",
        "FFFFFFFF-FFFF-FFFF-FFFF-FFFFFFFFFFFF\n",
        "03000200-0400-0500-0006-000700080009\n",
        "Not Settable\n",
        "",
    ],
    ids=["zeros", "ones", "ami-default", "text", "empty"],
)
def test_system_uuid_rejects_placeholders(tmp_path: Path, content: str) -> None:
    uuid_file = tmp_path / "product_uuid"
    uuid_file.write_text(content)
    assert system_uuid(uuid_file) == ""


def test_system_uuid_prints_nothing_without_the_file(tmp_path: Path) -> None:
    assert system_uuid(tmp_path / "missing") == ""


def test_duid_uuid_holds_the_type_and_the_bytes_of_the_uuid() -> None:
    result = subprocess.run(
        [
            "sh",
            "-c",
            '. "$1" && duid_uuid "$2"',
            "sh",
            str(SERVICE),
            "5f2c3a9e-8b1d-4c6e-9a7f-0d4b2e1c3a5b",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == "00:04:5f:2c:3a:9e:8b:1d:4c:6e:9a:7f:0d:4b:2e:1c:3a:5b"
