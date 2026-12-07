"""Fixtures for integration tests."""

import asyncio
import subprocess
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any, Protocol
from unittest.mock import Mock

import aioresponses as aior
import pytest
from aiohttp import ClientResponse, StreamReader
from aioresponses import aioresponses as aioresponses_cls
from aioresponses.compat import stream_reader_factory


def _install_aiohttp_314_patch() -> None:
    """Make aioresponses work with aiohttp 3.14.

    aioresponses builds ClientResponse without the now-required stream_writer, and
    its StreamReader protocol has no parser, so pausing on a body over 128 KiB fails
    (https://github.com/pnuckowski/aioresponses/pull/292).
    """
    original_init = ClientResponse.__init__

    def init(self: ClientResponse, *args: Any, **kwargs: Any) -> None:
        if "stream_writer" not in kwargs:
            kwargs["stream_writer"] = Mock(output_size=0)
        original_init(self, *args, **kwargs)

    ClientResponse.__init__ = init  # type: ignore[method-assign]
    # core imports the factory by name, so it must be replaced there.
    aior.core.stream_reader_factory = _stream_reader_factory  # type: ignore[attr-defined]


def _stream_reader_factory(
    loop: asyncio.AbstractEventLoop | None = None,
) -> StreamReader:
    reader = stream_reader_factory(loop)
    # resume_reading feeds the parser and unpacks (messages, upgraded, tail).
    reader._protocol._parser = Mock(feed_data=Mock(return_value=([], False, b"")))
    return reader


_install_aiohttp_314_patch()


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
