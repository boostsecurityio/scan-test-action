"""Fixtures for integration tests."""

import asyncio
import functools
import subprocess
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any, Protocol
from unittest.mock import Mock, patch

import pytest
from aiohttp import ClientResponse, StreamReader
from aiohttp.abc import AbstractStreamWriter
from aiohttp.http_parser import HttpParser
from aioresponses import aioresponses as aioresponses_cls
from aioresponses.compat import stream_reader_factory

_original_response_init = ClientResponse.__init__


@functools.wraps(_original_response_init)
def _response_init(self: ClientResponse, *args: Any, **kwargs: Any) -> None:
    """Default the `stream_writer` that aiohttp 3.14 requires and aioresponses omits."""
    kwargs.setdefault("stream_writer", Mock(spec=AbstractStreamWriter, output_size=0))
    _original_response_init(self, *args, **kwargs)


def _stream_reader_factory(
    loop: asyncio.AbstractEventLoop | None = None,
) -> StreamReader:
    """Give the protocol a parser, as aiohttp 3.14 pauses reading over 128 KiB."""
    reader = stream_reader_factory(loop)
    reader._protocol._parser = Mock(
        spec=HttpParser, feed_data=Mock(return_value=([], False, b""))
    )
    return reader


# aioresponses 0.7.x compat for aiohttp 3.14; drop once aioresponses ships PR #292.
patch.object(ClientResponse, "__init__", _response_init).start()
patch("aioresponses.core.stream_reader_factory", _stream_reader_factory).start()


class CommitFn(Protocol):
    """Protocol for git commit function."""

    def __call__(self, message: str) -> str:
        """Create a commit and return its SHA."""


class CreateScannerFn(Protocol):
    """Protocol for scanner creation function."""

    def __call__(self, scanner_id: str, *, with_tests: bool = False) -> Path:
        """Create a scanner directory and return its path."""


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    """Create an initialized git repository."""
    subprocess.run(
        ["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    return tmp_path


@pytest.fixture
def git_commit(git_repo: Path) -> CommitFn:
    """Return a function to create commits in the test repo."""

    def _commit(message: str) -> str:
        subprocess.run(
            ["git", "add", "-A"],
            cwd=git_repo,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "commit", "--allow-empty", "-m", message],
            cwd=git_repo,
            check=True,
            capture_output=True,
        )
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=git_repo,
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout.strip()

    return _commit


@pytest.fixture
def create_scanner(git_repo: Path) -> CreateScannerFn:
    """Return a function to create scanner directories."""

    def _create(scanner_id: str, *, with_tests: bool = False) -> Path:
        scanner_dir = git_repo / "scanners" / scanner_id
        scanner_dir.mkdir(parents=True, exist_ok=True)
        (scanner_dir / "module.yaml").write_text("name: test\n")
        if with_tests:
            (scanner_dir / "tests.yaml").write_text("version: '1.0'\n")
        return scanner_dir

    return _create


@pytest.fixture
async def aioresponses() -> AsyncGenerator[aioresponses_cls, None]:
    """Provide aioresponses mock for HTTP calls."""
    with aioresponses_cls() as mocker:
        yield mocker
