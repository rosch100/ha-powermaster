"""Failure handling of the PowerMaster+ client on the write paths (fake device, no network)."""

from __future__ import annotations

import asyncio
import copy
from typing import Any

import aiohttp
import pytest
from custom_components.powermaster.client import (
    COMMAND_TEST_PATH,
    SHUTDOWN_SETTINGS_PATH,
    PowerMasterError,
    PowerMasterUnverifiedError,
)
from custom_components.powermaster.shutdown_settings import ShutdownValues

from test_client import FakeResponse, _client
from test_shutdown import WritableServer


async def test_rejected_login_during_command_test_is_not_retried() -> None:
    """A retry could run the command script a second time."""

    class RejectingCommandTest(WritableServer):
        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith(COMMAND_TEST_PATH):
                self.posts.append((COMMAND_TEST_PATH, kwargs["json"]))
                return FakeResponse(401)
            return super().post(url, **kwargs)

    server = RejectingCommandTest()

    with pytest.raises(PowerMasterError, match="HTTP 401"):
        await _client(server).async_run_command_test("host-shutdown.cmd")
    assert [path for path, _ in server.posts] == [COMMAND_TEST_PATH]


async def test_settings_sent_but_not_readable_back_are_reported_as_unverified() -> None:
    class ReadBackFails(WritableServer):
        def get(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith(SHUTDOWN_SETTINGS_PATH) and self.posts:
                return FakeResponse(500)
            return super().get(url, **kwargs)

    values = ShutdownValues(shutdown_time_seconds=600, turn_off_ups=True)

    with pytest.raises(PowerMasterUnverifiedError, match="reading them back failed"):
        await _client(ReadBackFails()).async_apply_shutdown_settings(values)


async def test_settings_page_without_json_is_a_protocol_error() -> None:
    class HtmlSettings(WritableServer):
        def get(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith(SHUTDOWN_SETTINGS_PATH):
                return FakeResponse(200, text="<html>login</html>")
            return super().get(url, **kwargs)

    values = ShutdownValues(shutdown_time_seconds=600, turn_off_ups=True)

    with pytest.raises(PowerMasterError, match="returned no valid JSON"):
        await _client(HtmlSettings()).async_apply_shutdown_settings(values)


async def test_connection_error_is_reported_as_powermaster_error() -> None:
    class Unreachable(WritableServer):
        def get(self, url: str, **kwargs: Any) -> FakeResponse:
            raise aiohttp.ClientConnectionError("connection refused")

    with pytest.raises(PowerMasterError, match="not reachable"):
        await _client(Unreachable()).get_data()


async def test_command_test_logs_in_again_before_running() -> None:
    server = WritableServer()
    client = _client(server)
    await client.async_validate()
    assert len(server.login_payloads) == 1

    await client.async_run_command_test("host-shutdown.cmd")

    assert len(server.login_payloads) == 2


async def test_command_test_connection_error_says_the_script_may_have_run() -> None:
    class DroppedCommandTest(WritableServer):
        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith(COMMAND_TEST_PATH):
                raise aiohttp.ServerDisconnectedError()
            return super().post(url, **kwargs)

    with pytest.raises(PowerMasterError, match="may have run"):
        await _client(DroppedCommandTest()).async_run_command_test("host-shutdown.cmd")


async def test_write_without_answer_is_unverified_when_the_device_stored_it() -> None:
    """The write reached the device, but the answer was lost; the read-back decides."""

    class DroppedWrite(WritableServer):
        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith(SHUTDOWN_SETTINGS_PATH):
                self.settings = copy.deepcopy(kwargs["json"])
                raise aiohttp.ServerDisconnectedError()
            return super().post(url, **kwargs)

    values = ShutdownValues(shutdown_time_seconds=600, turn_off_ups=True)

    with pytest.raises(PowerMasterUnverifiedError, match="did not confirm"):
        await _client(DroppedWrite()).async_apply_shutdown_settings(values)


async def test_write_error_status_with_stored_settings_is_unverified() -> None:
    class StoredButRejected(WritableServer):
        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith(SHUTDOWN_SETTINGS_PATH):
                self.settings = copy.deepcopy(kwargs["json"])
                return FakeResponse(500)
            return super().post(url, **kwargs)

    values = ShutdownValues(shutdown_time_seconds=600, turn_off_ups=True)

    with pytest.raises(PowerMasterUnverifiedError, match="HTTP 500"):
        await _client(StoredButRejected()).async_apply_shutdown_settings(values)


async def test_command_test_error_status_says_the_script_may_have_run() -> None:
    class ErrorCommandTest(WritableServer):
        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith(COMMAND_TEST_PATH):
                return FakeResponse(500)
            return super().post(url, **kwargs)

    with pytest.raises(PowerMasterError, match="may have run.*HTTP 500"):
        await _client(ErrorCommandTest()).async_run_command_test("host-shutdown.cmd")


async def test_settings_that_are_not_an_object_are_a_protocol_error() -> None:
    class ListSettings(WritableServer):
        def get(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith(SHUTDOWN_SETTINGS_PATH):
                return FakeResponse(200, json_body=[1, 2])
            return super().get(url, **kwargs)

    values = ShutdownValues(shutdown_time_seconds=600, turn_off_ups=True)

    with pytest.raises(PowerMasterError, match="unexpected format"):
        await _client(ListSettings()).async_apply_shutdown_settings(values)


class _Tracker:
    """Counts the HTTP exchanges that are open at the same time."""

    def __init__(self) -> None:
        self.open = 0
        self.max_open = 0


class _TrackedResponse:
    def __init__(self, inner: FakeResponse, tracker: _Tracker) -> None:
        self._inner = inner
        self._tracker = tracker

    @property
    def status(self) -> int:
        return self._inner.status

    @property
    def headers(self) -> dict[str, str]:
        return self._inner.headers

    async def __aenter__(self) -> _TrackedResponse:
        await asyncio.sleep(0)
        self._tracker.open += 1
        self._tracker.max_open = max(self._tracker.max_open, self._tracker.open)
        return self

    async def __aexit__(self, *exc: object) -> None:
        self._tracker.open -= 1

    async def text(self) -> str:
        # Yield while the response is open, so an unlocked client would overlap here.
        await asyncio.sleep(0)
        return await self._inner.text()

    async def json(self) -> Any:
        await asyncio.sleep(0)
        return await self._inner.json()


async def test_poll_and_command_test_never_overlap_on_one_token() -> None:
    """Overlapping logins would invalidate each other's token."""
    tracker = _Tracker()

    class TrackedServer(WritableServer):
        def get(self, url: str, **kwargs: Any) -> _TrackedResponse:  # type: ignore[override]
            return _TrackedResponse(super().get(url, **kwargs), tracker)

        def post(self, url: str, **kwargs: Any) -> _TrackedResponse:  # type: ignore[override]
            return _TrackedResponse(super().post(url, **kwargs), tracker)

    client = _client(TrackedServer())
    values = ShutdownValues(shutdown_time_seconds=600, turn_off_ups=True)

    results = await asyncio.gather(
        client.async_apply_shutdown_settings(values),
        client.async_run_command_test("x"),
    )

    assert results[1] == "Command script finished"
    assert tracker.max_open == 1
