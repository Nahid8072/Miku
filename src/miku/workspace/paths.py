"""Portable lexical rejection before any native filesystem calls."""

import re

from miku.workspace.errors import WorkspaceError

_NAME = re.compile(r"[A-Za-z0-9_. -]+", re.ASCII)
_DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])", re.ASCII)


def validate_path(path: str, *, allow_root: bool = False) -> tuple[str, ...]:
    """Accept only unambiguous relative components; never decode or normalize."""
    if not isinstance(path, str) or not path or len(path) > 1024:
        raise WorkspaceError("invalid_path")
    if path == "." and allow_root:
        return ()
    parts = tuple(path.split("/"))
    if len(parts) > 16:
        raise WorkspaceError("invalid_path")
    for part in parts:
        if (
            not part
            or part in (".", "..")
            or len(part) > 255
            or _NAME.fullmatch(part) is None
            or part.startswith(" ")
            or part.endswith((" ", "."))
            or part.casefold().startswith(".miku-")
            or _DEVICE.fullmatch(part.split(".", 1)[0].rstrip(" ").upper()) is not None
        ):
            raise WorkspaceError("invalid_path")
    return parts
