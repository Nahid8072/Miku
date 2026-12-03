import pytest

import miku.authorization.service as service
from miku.workspace.errors import WorkspaceError


def test_expired_deadline_stops_before_authorization_or_filesystem(workspace_case, monkeypatch):
    calls = 0

    def fake_monotonic():
        nonlocal calls
        calls += 1
        return 0.0 if calls == 1 else 2.0

    monkeypatch.setattr(service.time, "monotonic", fake_monotonic)
    before = sorted(path.name for path in workspace_case.root.iterdir())
    with pytest.raises(WorkspaceError) as error:
        workspace_case.executor.execute(
            workspace_case.request("read_file", "notes.txt"), max_execution_seconds=0.5
        )
    assert error.value.code == "execution_timeout"
    assert workspace_case.policy.calls == []
    assert sorted(path.name for path in workspace_case.root.iterdir()) == before


@pytest.mark.parametrize("seconds", [0.0, -1.0, float("nan"), float("inf")])
def test_invalid_execution_limits_fail_closed(workspace_case, seconds):
    with pytest.raises(WorkspaceError) as error:
        workspace_case.executor.execute(
            workspace_case.request("read_file", "notes.txt"), max_execution_seconds=seconds
        )
    assert error.value.code == "invalid_request"
    assert workspace_case.policy.calls == []
