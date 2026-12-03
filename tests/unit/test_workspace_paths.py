import pytest

from miku.workspace.errors import WorkspaceError
from miku.workspace.models import WorkspaceLimits
from miku.workspace.paths import validate_path


@pytest.mark.parametrize(
    "path",
    [
        "",
        ".",
        "..",
        "../outside",
        "a/../b",
        "a/./b",
        "/etc/passwd",
        "//host/share",
        "C:/Windows/file",
        "C:relative",
        "C:\\Windows\\file",
        "\\rooted",
        "\\\\host\\share",
        "\\\\?\\C:\\file",
        "\\\\.\\NUL",
        "a//b",
        "a/",
        "a\\b",
        "file:stream",
        "file::$DATA",
        "CON",
        "con.txt",
        "PRN.log",
        "aux",
        "nul.txt",
        "COM1",
        "COM9.txt",
        "LPT0",
        "LPT9.log",
        "COM\u00b9.txt",
        "CON .txt",
        "NUL ",
        "trailing.",
        "trailing ",
        " leading",
        "file\x00.txt",
        "file\n.txt",
        "file\t.txt",
        "file\x1b.txt",
        "a*b",
        "a?b",
        'a"b',
        "a<b",
        "a>b",
        "a|b",
        "%2e%2e/outside",
        "SHORTN~1.TXT",
        ".miku-stage-test.tmp",
        "nested/.MIKU-stage-test.tmp",
        "\u00e9.txt",
        "\u202e.txt",
        "a" * 256,
        "/".join(["a"] * 17),
        "a" * 1025,
    ],
)
def test_reject_ambiguous_or_nonportable_paths(path):
    with pytest.raises(WorkspaceError, match="invalid_path"):
        validate_path(path)


@pytest.mark.parametrize("path", ["README.md", "nested/notes.txt", ".hidden", "a b/notes-2.txt"])
def test_valid_path_preserves_exact_spelling(path):
    assert "/".join(validate_path(path)) == path


def test_only_listing_accepts_the_workspace_root():
    assert validate_path(".", allow_root=True) == ()
    with pytest.raises(WorkspaceError):
        validate_path(".")


@pytest.mark.parametrize(
    "values", [{"max_file_bytes": 0}, {"max_entries": True}, {"max_entries": 0}]
)
def test_limits_are_strict_and_positive(values):
    with pytest.raises(ValueError):
        WorkspaceLimits.model_validate(values)
