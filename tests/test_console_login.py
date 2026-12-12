"""Checks how the boot tests read the SSH login that live-info prints on
the serial console."""

from live_system import ConsoleLogin, parse_console_login

LOGIN = """\
SSH login
  address   10.0.2.15
  user      root
  password  {password}
  host key  SHA256:{fingerprint} (ED25519)
"""


def test_parse_console_login_reads_password_and_host_key() -> None:
    console = "boot messages\n" + LOGIN.format(password="abacus-zoom", fingerprint="AAAA")
    assert parse_console_login(console) == ConsoleLogin(
        password="abacus-zoom", host_key="SHA256:AAAA"
    )


def test_parse_console_login_takes_the_last_login() -> None:
    console = LOGIN.format(password="first-one", fingerprint="AAAA")
    console += LOGIN.format(password="second-one", fingerprint="BBBB")
    assert parse_console_login(console) == ConsoleLogin(
        password="second-one", host_key="SHA256:BBBB"
    )


def test_parse_console_login_waits_for_the_host_key() -> None:
    assert parse_console_login("  password  abacus-zoom\n") is None


def test_parse_console_login_ignores_a_missing_password() -> None:
    console = "  password  none: the live-password service has not run\n"
    console += "  host key  SHA256:AAAA (ED25519)\n"
    assert parse_console_login(console) is None
