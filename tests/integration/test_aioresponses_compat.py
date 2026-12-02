"""Tests for the aioresponses compatibility patch in conftest."""

import aiohttp
from aiohttp.client_proto import ResponseHandler
from aioresponses import aioresponses as aioresponses_cls


async def test_mocked_body_over_128_kib_is_read(
    aioresponses: aioresponses_cls,
) -> None:
    """A mocked body large enough to pause reading is read in full without a protocol error."""
    url = "https://example.com/large"
    body = b"a" * (256 * 1024)
    aioresponses.get(url, body=body)

    async with aiohttp.ClientSession() as session, session.get(url) as response:
        assert await response.read() == body
        protocol = response.content._protocol
        assert isinstance(protocol, ResponseHandler)
        assert protocol.exception() is None
