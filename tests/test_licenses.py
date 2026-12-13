"""Checks the licences folder that scripts/licenses.sh writes, on apk
files that the tests build: the package list, the standard texts, the
licence files that packages carry, the licence files from sources, and
the licence of diskbench-iso.
"""

import dataclasses
import io
import subprocess
import tarfile
from dataclasses import dataclass
from pathlib import Path

import pytest

from repository import ROOT

SCRIPT = ROOT / "scripts/licenses.sh"


def tar_gz(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def write_apk(path: Path, info: dict[str, str], files: dict[str, bytes] | None = None) -> Path:
    """Writes an apk file as Alpine does: a gzip stream that holds the
    .PKGINFO, followed by one that holds the files of the package."""
    pkginfo = "".join(f"{key} = {value}\n" for key, value in info.items()).encode()
    path.write_bytes(tar_gz({".PKGINFO": pkginfo}) + tar_gz(files or {}))
    return path


@dataclass(frozen=True)
class Inputs:
    spdx_dir: Path
    project_dir: Path
    sources_dir: Path
    packages: list[Path]


def write_licences(destination: Path, inputs: Inputs) -> None:
    subprocess.run(
        [
            "sh",
            str(SCRIPT),
            str(destination),
            str(inputs.spdx_dir),
            str(inputs.project_dir),
            str(inputs.sources_dir),
            *map(str, inputs.packages),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def tree(directory: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(directory)): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def entries(package_list: str) -> dict[str, list[str]]:
    """Returns the entries of the package list by package name, each as
    its lines."""
    blocks = package_list.split("\n\n")[1:]
    return {block.split()[0]: block.splitlines() for block in blocks if block.strip()}


@pytest.fixture
def inputs(tmp_path: Path) -> Inputs:
    spdx_dir = tmp_path / "spdx"
    spdx_dir.mkdir()
    (spdx_dir / "GPL-2.0-only.txt").write_text("GNU GENERAL PUBLIC LICENSE\n")
    (spdx_dir / "MIT.txt").write_text("MIT License\n")

    project_dir = tmp_path / "project"
    project_dir.mkdir()
    (project_dir / "LICENSE").write_text("MIT No Attribution\n")
    (project_dir / "AUTHORS").write_text("The diskbench-iso Authors\n")

    sources_dir = tmp_path / "sources"
    (sources_dir / "linux-firmware/LICENSES").mkdir(parents=True)
    (sources_dir / "linux-firmware/WHENCE").write_text("File: x\nLicense: Redistributable.\n")
    (sources_dir / "linux-firmware/LICENSES/LICENCE.x").write_text("Firmware licence\n")

    apks = tmp_path / "apks"
    apks.mkdir()
    common = {"url": "https://example.org/", "commit": "0123abcd"}
    packages = [
        write_apk(
            apks / "busybox.apk",
            {
                "pkgname": "busybox",
                "pkgver": "1.38.0-r9",
                "license": "GPL-2.0-only",
                "origin": "busybox",
            }
            | common,
        ),
        write_apk(
            apks / "intel-ucode.apk",
            {
                "pkgname": "intel-ucode",
                "pkgver": "20261110-r0",
                "license": "custom",
                "origin": "intel-ucode",
            }
            | common,
            {
                "usr/share/licenses/intel-ucode/LICENSE": b"Intel licence\n",
                "lib/firmware/x": b"\x00",
            },
        ),
        write_apk(
            apks / "linux-firmware-x.apk",
            {
                "pkgname": "linux-firmware-x",
                "pkgver": "20261124-r0",
                "license": "custom",
                "origin": "linux-firmware",
            }
            | common,
            {"lib/firmware/x": b"\x00"},
        ),
        write_apk(
            apks / "multi.apk",
            {
                "pkgname": "multi",
                "pkgver": "1.0-r0",
                "license": "(MIT OR GPL-2.0-only) AND MIT",
                "origin": "multi",
            }
            | common,
        ),
        write_apk(
            apks / "zlib.apk",
            {"pkgname": "zlib", "pkgver": "1.4-r0", "license": "Zlib", "origin": "zlib"} | common,
        ),
        write_apk(
            apks / "local.apk",
            {
                "pkgname": "local",
                "pkgver": "0.2.0-r1",
                "license": "MIT",
                "url": "https://example.org/local",
                "origin": "local",
            },
        ),
    ]
    return Inputs(spdx_dir, project_dir, sources_dir, packages)


def test_package_list_names_each_package_with_its_texts(tmp_path: Path, inputs: Inputs) -> None:
    write_licences(tmp_path / "out", inputs)

    listed = entries((tmp_path / "out/PACKAGES.txt").read_text())
    assert list(listed) == ["busybox", "intel-ucode", "linux-firmware-x", "local", "multi", "zlib"]
    assert listed["busybox"] == [
        "busybox 1.38.0-r9",
        "  licence   GPL-2.0-only",
        "  texts     spdx/GPL-2.0-only.txt",
        "  upstream  https://example.org/",
        "  origin    busybox",
        "  aports    0123abcd",
    ]


def test_package_list_points_to_the_licence_files_of_a_package(
    tmp_path: Path, inputs: Inputs
) -> None:
    write_licences(tmp_path / "out", inputs)

    listed = entries((tmp_path / "out/PACKAGES.txt").read_text())
    assert "  texts     packages/intel-ucode/LICENSE" in listed["intel-ucode"]
    assert "  not SPDX  custom" in listed["intel-ucode"]
    assert (tmp_path / "out/packages/intel-ucode/LICENSE").read_bytes() == b"Intel licence\n"


def test_package_list_points_to_the_licence_files_from_its_source(
    tmp_path: Path, inputs: Inputs
) -> None:
    write_licences(tmp_path / "out", inputs)

    listed = entries((tmp_path / "out/PACKAGES.txt").read_text())
    assert "  texts     sources/linux-firmware/" in listed["linux-firmware-x"]
    assert "  texts     none" in listed["zlib"], "zlib has no licence files from its source"


def test_package_list_names_each_identifier_once(tmp_path: Path, inputs: Inputs) -> None:
    write_licences(tmp_path / "out", inputs)

    listed = entries((tmp_path / "out/PACKAGES.txt").read_text())
    assert "  texts     spdx/GPL-2.0-only.txt spdx/MIT.txt" in listed["multi"]


def test_package_list_marks_a_licence_without_a_standard_text(
    tmp_path: Path, inputs: Inputs
) -> None:
    write_licences(tmp_path / "out", inputs)

    listed = entries((tmp_path / "out/PACKAGES.txt").read_text())
    assert "  texts     none" in listed["zlib"]
    assert "  not SPDX  Zlib" in listed["zlib"]


def test_package_list_leaves_out_the_commit_of_a_local_package(
    tmp_path: Path, inputs: Inputs
) -> None:
    write_licences(tmp_path / "out", inputs)

    listed = entries((tmp_path / "out/PACKAGES.txt").read_text())
    assert not [line for line in listed["local"] if line.startswith("  aports")]


def test_folder_holds_the_used_texts_and_the_licence_of_diskbench_iso(
    tmp_path: Path, inputs: Inputs
) -> None:
    write_licences(tmp_path / "out", inputs)

    files = tree(tmp_path / "out")
    assert sorted(files) == [
        "PACKAGES.txt",
        "README.txt",
        "diskbench-iso/AUTHORS",
        "diskbench-iso/LICENSE",
        "packages/intel-ucode/LICENSE",
        "sources/linux-firmware/LICENSES/LICENCE.x",
        "sources/linux-firmware/WHENCE",
        "spdx/GPL-2.0-only.txt",
        "spdx/MIT.txt",
    ]
    assert files["spdx/MIT.txt"] == b"MIT License\n"
    assert files["diskbench-iso/LICENSE"] == b"MIT No Attribution\n"
    assert files["sources/linux-firmware/WHENCE"] == b"File: x\nLicense: Redistributable.\n"


def test_readme_says_where_the_source_code_lies(tmp_path: Path, inputs: Inputs) -> None:
    write_licences(tmp_path / "out", inputs)

    readme = (tmp_path / "out/README.txt").read_text()
    source_code = readme.split("\nSource code\n", 1)[1]
    assert "https://gitlab.alpinelinux.org/alpine/aports" in source_code
    assert "https://distfiles.alpinelinux.org/distfiles/" in source_code
    assert "https://github.com/pkgshed/diskbench-iso" in source_code


def test_folder_does_not_depend_on_the_order_of_the_packages(
    tmp_path: Path, inputs: Inputs
) -> None:
    reversed_inputs = dataclasses.replace(inputs, packages=list(reversed(inputs.packages)))
    write_licences(tmp_path / "first", inputs)
    write_licences(tmp_path / "second", reversed_inputs)

    assert tree(tmp_path / "first") == tree(tmp_path / "second")
