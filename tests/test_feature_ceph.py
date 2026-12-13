"""Checks the ceph feature on the live system: its commands run."""

import pytest

from live_system import LiveSystem

pytestmark = pytest.mark.boot


@pytest.mark.with_feature("ceph")
@pytest.mark.parametrize("command", ["rbd --version", "rados --version", "ceph --version"])
def test_ceph_command_runs(live_system: LiveSystem, command: str) -> None:
    live_system.run(command)
