"""Limits and immutable tool results; content is excluded from representations."""

from typing import Annotated, Literal

from pydantic import Field

from miku.domain.models import StrictModel


class WorkspaceLimits(StrictModel):
    max_file_bytes: Annotated[int, Field(ge=1, le=1_048_576)] = 1_048_576
    max_entries: Annotated[int, Field(ge=1, le=10_000)] = 1000


class FileEntry(StrictModel):
    name: str
    kind: Literal["file", "directory"]


class FileListing(StrictModel):
    entries: tuple[FileEntry, ...]


class FileContent(StrictModel):
    content: str = Field(repr=False)


class WriteReceipt(StrictModel):
    bytes_written: int


ToolResult = FileListing | FileContent | WriteReceipt
