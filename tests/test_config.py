"""Tests for client settings (data folder, server address validation)."""

import pytest

from client.core import config


def test_env_variable_overrides_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv(config.DATA_DIR_ENV, str(tmp_path))
    assert config.db_path() == tmp_path / "client.db"


def test_windows_uses_appdata(monkeypatch):
    monkeypatch.delenv(config.DATA_DIR_ENV, raising=False)
    monkeypatch.setattr(config.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", r"C:\Users\Jan\AppData\Roaming")
    assert config.data_dir().name == "Necris"
    assert str(config.data_dir()).startswith(r"C:\Users\Jan\AppData\Roaming")


def test_macos_uses_application_support(monkeypatch, tmp_path):
    monkeypatch.delenv(config.DATA_DIR_ENV, raising=False)
    monkeypatch.setattr(config.sys, "platform", "darwin")
    monkeypatch.setattr(config.Path, "home", lambda: tmp_path)
    assert config.data_dir() == tmp_path / "Library" / "Application Support" / "Necris"


def test_linux_uses_xdg_data_home(monkeypatch, tmp_path):
    monkeypatch.delenv(config.DATA_DIR_ENV, raising=False)
    monkeypatch.setattr(config.sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert config.data_dir() == tmp_path / "Necris"


@pytest.fixture
def linux_home(monkeypatch, tmp_path):
    """A clean per-user data folder (no MESSENGER_DATA_DIR)."""
    monkeypatch.delenv(config.DATA_DIR_ENV, raising=False)
    monkeypatch.setattr(config.sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    return tmp_path


def _old_account(base):
    old = base / "Komunikator"
    old.mkdir()
    (old / "client.db").write_bytes(b"konto Ali")
    return old


def test_account_from_the_old_komunikator_folder_is_moved_on_first_start(linux_home):
    old = _old_account(linux_home)
    path = config.prepare_db_path()
    assert path == linux_home / "Necris" / "client.db"
    assert path.read_bytes() == b"konto Ali"
    assert not old.exists()


def test_existing_necris_folder_is_never_overwritten(linux_home):
    _old_account(linux_home)
    (linux_home / "Necris").mkdir()
    (linux_home / "Necris" / "client.db").write_bytes(b"nowe konto")
    path = config.prepare_db_path()
    assert path.read_bytes() == b"nowe konto"
    assert (linux_home / "Komunikator" / "client.db").read_bytes() == b"konto Ali"


def test_fresh_install_starts_with_no_folder(linux_home):
    assert config.prepare_db_path() == linux_home / "Necris" / "client.db"
    assert not (linux_home / "Necris").exists()  # the start window creates it with the account


def test_failed_move_keeps_using_the_old_folder(linux_home, monkeypatch):
    old = _old_account(linux_home)

    def refuse(self, target):
        raise PermissionError("file is open")

    monkeypatch.setattr(config.Path, "rename", refuse)
    assert config.prepare_db_path() == old / "client.db"


def test_data_dir_override_disables_the_move(linux_home, monkeypatch):
    _old_account(linux_home)
    monkeypatch.setenv(config.DATA_DIR_ENV, str(linux_home / "test"))
    assert config.prepare_db_path() == linux_home / "test" / "client.db"
    assert (linux_home / "Komunikator" / "client.db").exists()


@pytest.mark.parametrize(
    "url",
    [
        "https://serwer.example.com",
        " https://a.pl ",
        "https://komunikator.example.pl:8443",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://192.168.1.20:8000",
        "http://10.0.0.5",
        "http://172.20.1.1:8000",
        "http://[::1]:8000",
    ],
)
def test_valid_server_urls(url):
    assert config.is_valid_server_url(url)
    assert config.server_url_problem(url) is None


@pytest.mark.parametrize(
    "url",
    ["", "127.0.0.1:8000", "ftp://a.pl", "http://", "https://", "http://a b", "https://a.pl:abc"],
)
def test_invalid_server_urls(url):
    assert not config.is_valid_server_url(url)
    assert config.server_url_problem(url) == config.UrlProblem.BAD_FORMAT


@pytest.mark.parametrize(
    "url",
    [
        "http://serwer.example.com",
        "http://8.8.8.8:8000",
        "http://172.32.0.1",  # just outside the private 172.16-31 range
        "http://192.169.0.1",
        "http://localhost.serwer.pl",  # a name that only looks local
        "http://127.0.0.1.nip.io",
    ],
)
def test_plain_http_to_the_internet_is_refused(url):
    assert config.server_url_problem(url) == config.UrlProblem.NEEDS_HTTPS


@pytest.mark.parametrize(
    ("host", "local"),
    [
        ("localhost", True),
        ("LOCALHOST", True),
        ("127.0.0.2", True),
        ("192.168.0.1", True),
        ("10.1.2.3", True),
        ("::1", True),
        ("fd00::1", True),
        ("8.8.8.8", False),
        ("serwer.pl", False),
        ("", False),
    ],
)
def test_local_host_means_this_computer_or_home_network(host, local):
    assert config.is_local_host(host) is local
