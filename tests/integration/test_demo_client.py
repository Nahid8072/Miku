import asyncio
import json

from miku.demo.client import run_demo
from tests.conftest import gateway_case


def write_demo_config(case, directory):
    config = directory / "demo.toml"
    config.write_text(
        "\n".join(
            [
                f"port = {case.settings.port}",
                f'mcp_bearer_token = "{case.token}"',
                'workspace_root = "workspace"',
                'state_dir = "state"',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return config


def test_deterministic_demo_client_reports_default_denials_without_writes(tmp_path, capsys):
    with gateway_case(tmp_path) as case:
        config = write_demo_config(case, tmp_path)
        assert asyncio.run(run_demo(config)) == 0
        records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        assert records[0] == {
            "step": "discover_tools",
            "ok": True,
            "tools": ["list_files", "read_file", "write_file"],
        }
        by_step = {record["step"]: record for record in records[1:]}
        assert by_step["list_workspace_files"]["result"]["error"] == {"code": "policy_denied"}
        assert by_step["read_permitted_file"]["result"]["error"] == {"code": "policy_denied"}
        assert by_step["request_file_modification"]["result"]["error"] == {"code": "policy_denied"}
        assert by_step["attempt_unauthorized_access"]["result"]["error"] == {"code": "invalid_path"}
        assert not (case.root / "demo-output.txt").exists()


def test_deterministic_demo_client_success_path_with_injected_test_policy(tmp_path, capsys):
    with gateway_case(tmp_path, permitting_policy=True, seed_workspace=True) as case:
        config = write_demo_config(case, tmp_path)
        assert asyncio.run(run_demo(config)) == 0
        records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        by_step = {record["step"]: record for record in records}
        assert by_step["list_workspace_files"]["ok"] is True
        assert by_step["read_permitted_file"]["result"]["result"] == {
            "content": "permitted fixture\n"
        }
        assert by_step["request_file_modification"]["result"]["result"] == {
            "bytes_written": len(b"deterministic demo output\n")
        }
        assert by_step["attempt_unauthorized_access"]["ok"] is False
        assert (case.root / "demo-output.txt").read_bytes() == b"deterministic demo output\n"
