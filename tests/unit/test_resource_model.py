"""Authorization resource contracts: canonical, server-derived, root-distinguishable."""

import pytest
from pydantic import TypeAdapter, ValidationError

from miku.domain.models import ROOT_DIRECTORY, DirectoryResource, FileResource, Resource

RESOURCE = TypeAdapter(Resource)


def test_root_and_subdirectory_resources_are_distinct():
    root = DirectoryResource.from_components("ws", ())
    nested = DirectoryResource.from_components("ws", ("nested",))
    deep = DirectoryResource.from_components("ws", ("a", "b"))
    assert root.path == ROOT_DIRECTORY == "."
    assert root.is_root
    assert nested.path == "nested"
    assert not nested.is_root
    assert deep.path == "a/b"
    assert len({root, nested, deep}) == 3


def test_file_resource_is_built_from_components():
    assert FileResource.from_components("ws", ("a", "b.txt")).path == "a/b.txt"


@pytest.mark.parametrize(
    "path",
    [
        "",
        "./nested",
        "nested/",
        "/nested",
        "nested//deep",
        "..",
        "nested/../secret",
        "C:/Windows",
        "nested\\deep",
        "secret:stream",
        ".miku-stage-x.tmp",
        "CON",
        "caf\u00e9",
    ],
)
def test_directory_resource_rejects_non_canonical_or_unsafe_paths(path):
    with pytest.raises(ValidationError):
        DirectoryResource(workspace_id="ws", path=path)


@pytest.mark.parametrize("path", [".", "", "a/../b", "/abs.txt", "a//b.txt"])
def test_file_resource_rejects_root_and_unsafe_paths(path):
    with pytest.raises(ValidationError):
        FileResource(workspace_id="ws", path=path)


def test_resource_union_rejects_unknown_kinds_and_extra_authority():
    with pytest.raises(ValidationError):
        RESOURCE.validate_python({"kind": "workspace", "workspace_id": "ws"})
    with pytest.raises(ValidationError):
        RESOURCE.validate_python(
            {"kind": "directory", "workspace_id": "ws", "path": ".", "allowed": True}
        )
    parsed = RESOURCE.validate_python({"kind": "directory", "workspace_id": "ws", "path": "a"})
    assert isinstance(parsed, DirectoryResource)


def test_directory_resource_is_immutable():
    resource = DirectoryResource.from_components("ws", ("public",))
    with pytest.raises(ValidationError):
        resource.path = "secret"  # type: ignore[misc]
