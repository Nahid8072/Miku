import json
import os
import subprocess
import sys


def run_cli(directory, *args):
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    environment["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-m", "miku", *args],
        cwd=directory,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


def test_installed_command_reports_inactive_foundation_without_creating_data(tmp_path):
    result = run_cli(tmp_path)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "status": "foundation_only",
        "policy": "deny_all",
        "execution_enabled": False,
    }
    assert json.loads(result.stderr)["event"] == "application_started"
    assert list(tmp_path.iterdir()) == []


def test_invalid_config_stops_startup_without_leaking_values(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text('host = "SECRET_CANARY"\n', encoding="utf-8")
    result = run_cli(tmp_path, "--config", str(config))
    assert result.returncode == 2
    assert result.stdout == ""
    assert "SECRET_CANARY" not in result.stderr
    assert json.loads(result.stderr)["event"] == "configuration_rejected"
    assert list(tmp_path.iterdir()) == [config]


def test_explicit_missing_config_fails_closed(tmp_path):
    result = run_cli(tmp_path, "--config", str(tmp_path / "missing.toml"))
    assert result.returncode == 2
    assert result.stdout == ""
    assert json.loads(result.stderr)["event"] == "configuration_rejected"


def run_server_cli(directory, *args):
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    environment["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "from miku.server_cli import main; raise SystemExit(main())",
            *args,
        ],
        cwd=directory,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


def test_mcp_server_requires_explicit_high_entropy_bearer_token(tmp_path):
    config = tmp_path / "server.toml"
    config.write_text('workspace_root = "workspace"\nstate_dir = "state"\n', encoding="utf-8")
    result = run_server_cli(tmp_path, "--config", str(config))
    assert result.returncode == 2
    assert result.stdout == ""
    assert json.loads(result.stderr)["event"] == "configuration_rejected"

    config.write_text(
        'workspace_root = "workspace"\nstate_dir = "state"\nmcp_bearer_token = "short"\n',
        encoding="utf-8",
    )
    result = run_server_cli(tmp_path, "--config", str(config))
    assert result.returncode == 2
    assert "short" not in result.stderr
    assert json.loads(result.stderr)["event"] == "configuration_rejected"
