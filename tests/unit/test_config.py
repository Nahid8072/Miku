from pathlib import Path

import pytest
from pydantic import ValidationError

from miku.config import ConfigurationError, Settings, load_settings


def test_default_settings_do_not_create_data_directories(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = load_settings()
    assert settings.host == "127.0.0.1"
    assert settings.workspace_root == tmp_path / ".miku-data" / "workspace"
    assert settings.state_dir == tmp_path / ".miku-data" / "state"
    assert list(tmp_path.iterdir()) == []


def test_load_resolves_paths_against_config_directory(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text(
        'workspace_root = "workspace"\nstate_dir = "state"\nport = 8766\n',
        encoding="utf-8",
    )
    settings = load_settings(config)
    assert settings.workspace_root == tmp_path / "workspace"
    assert settings.state_dir == tmp_path / "state"
    assert settings.port == 8766
    assert not settings.workspace_root.exists()
    assert not settings.state_dir.exists()


@pytest.mark.parametrize(
    "values",
    [
        {"host": "0.0.0.0"},
        {"host": "localhost"},
        {"host": "::1"},
        {"port": True},
        {"port": "8765"},
        {"port": 0},
        {"port": 65536},
        {"log_level": "TRACE"},
        {"allow_all": True},
        {"workspace_root": Path("relative")},
    ],
)
def test_unsafe_or_ambiguous_settings_are_rejected(values):
    with pytest.raises(ValidationError):
        Settings.model_validate(values)


@pytest.mark.parametrize("relationship", ["equal", "state_inside", "workspace_inside"])
def test_control_state_and_workspace_must_not_overlap(tmp_path, relationship):
    workspace = tmp_path / "workspace"
    state = workspace
    if relationship == "state_inside":
        state = workspace / "state"
    elif relationship == "workspace_inside":
        state = tmp_path
    with pytest.raises(ValidationError, match="must not overlap"):
        Settings(workspace_root=workspace, state_dir=state)


def test_filesystem_root_cannot_be_workspace(tmp_path):
    with pytest.raises(ValidationError, match="filesystem root"):
        Settings(workspace_root=Path(tmp_path.anchor), state_dir=tmp_path / "state")


@pytest.mark.parametrize(
    "content",
    [
        'host = "SECRET_CANARY"\n',
        'unknown = "SECRET_CANARY"\n',
        'workspace_root = ["SECRET_CANARY"]\n',
        'state_dir = ""\n# SECRET_CANARY\n',
        'token = "SECRET_CANARY',
    ],
)
def test_config_failures_do_not_echo_input(tmp_path, content):
    config = tmp_path / "config.toml"
    config.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigurationError) as error:
        load_settings(config)
    assert str(error.value) == "Configuration is unavailable or invalid"
    assert "SECRET_CANARY" not in str(error.value)


def test_missing_explicit_configuration_is_not_ignored(tmp_path):
    with pytest.raises(ConfigurationError):
        load_settings(tmp_path / "missing.toml")


def test_settings_do_not_load_untrusted_environment(monkeypatch):
    monkeypatch.setenv("MIKU_HOST", "0.0.0.0")
    monkeypatch.setenv("MIKU_ALLOW_ALL", "true")
    assert load_settings().host == "127.0.0.1"
