"""Login and status flow of PowerMasterClient, against a fake PowerMaster+ server."""

from __future__ import annotations

import json
from typing import Any

import pytest
from custom_components.powermaster.client import (
    ENDPOINTS,
    PowerMasterAuthError,
    PowerMasterClient,
    PowerMasterError,
    _aes_decrypt,
    _aes_encrypt,
)

SESSION_KEY = "fedcba9876543210"
TOKEN = "Bearer test-token"
STATUS = {"communicationAvaiable": True, "battery": {"stateText": "Not Present"}}


class FakeResponse:
    def __init__(
        self,
        status: int,
        text: str = "",
        json_body: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status = status
        self._text = text
        self._json = json_body
        self.headers = headers or {}

    async def __aenter__(self) -> FakeResponse:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def text(self) -> str:
        # Like a real server: a JSON body is sent as text.
        if self._json is not None:
            return json.dumps(self._json)
        return self._text

    async def json(self) -> Any:
        return self._json


class FakePowerMaster:
    """Behaves like the PowerMaster+ REST API: challenge, login, status."""

    def __init__(self, status_codes: list[int]) -> None:
        self._status_codes = status_codes
        self.login_payloads: list[dict[str, str]] = []
        self.status_calls = 0

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        if url.endswith("rest/v1/assets/rnd"):
            challenge = kwargs["data"]
            return FakeResponse(200, text=_aes_encrypt(SESSION_KEY, challenge))
        if url.endswith("rest/v1/login/verify"):
            payload = kwargs["json"]
            self.login_payloads.append(payload)
            return FakeResponse(200, headers={"Authorization": TOKEN})
        raise AssertionError(f"unexpected POST {url}")

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        assert kwargs["headers"]["Authorization"] == TOKEN
        path = url.split("/local/", 1)[1]
        if path == ENDPOINTS["status"]:
            code = self._status_codes[self.status_calls]
            self.status_calls += 1
            return FakeResponse(code, json_body=STATUS)
        assert path in ENDPOINTS.values(), f"unexpected GET {path}"
        return FakeResponse(200, json_body={})


def _client(server: FakePowerMaster) -> PowerMasterClient:
    return PowerMasterClient(server, "http://ups.local:3052/local/", "admin", "s3cret!")


async def test_login_encrypts_credentials_with_session_key() -> None:
    server = FakePowerMaster(status_codes=[200])
    data = await _client(server).get_data()

    assert data["status"] == STATUS
    assert set(data) == set(ENDPOINTS)
    payload = server.login_payloads[0]
    assert _aes_decrypt(payload["userName"], SESSION_KEY) == "admin"
    assert _aes_decrypt(payload["password"], SESSION_KEY) == "s3cret!"


async def test_relogin_after_expired_token() -> None:
    server = FakePowerMaster(status_codes=[403, 200])
    client = _client(server)

    assert (await client.get_data())["status"] == STATUS
    assert len(server.login_payloads) == 2
    assert server.status_calls == 2


async def test_login_failure_raises_auth_error() -> None:
    class RejectingServer(FakePowerMaster):
        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith("rest/v1/login/verify"):
                return FakeResponse(401)
            return super().post(url, **kwargs)

    with pytest.raises(PowerMasterAuthError, match="login failed: HTTP 401"):
        await _client(RejectingServer(status_codes=[])).get_data()


async def test_other_login_error_is_not_an_auth_error() -> None:
    class BrokenServer(FakePowerMaster):
        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith("rest/v1/login/verify"):
                return FakeResponse(500)
            return super().post(url, **kwargs)

    with pytest.raises(PowerMasterError) as err:
        await _client(BrokenServer(status_codes=[])).get_data()
    assert not isinstance(err.value, PowerMasterAuthError)


async def test_challenge_failure_raises_error() -> None:
    class BrokenChallenge(FakePowerMaster):
        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith("rest/v1/assets/rnd"):
                return FakeResponse(500)
            return super().post(url, **kwargs)

    with pytest.raises(PowerMasterError, match="challenge request failed: HTTP 500"):
        await _client(BrokenChallenge(status_codes=[])).get_data()


async def test_login_without_authorization_header_raises_error() -> None:
    class NoToken(FakePowerMaster):
        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith("rest/v1/login/verify"):
                return FakeResponse(200)
            return super().post(url, **kwargs)

    with pytest.raises(PowerMasterError, match="no Authorization header"):
        await _client(NoToken(status_codes=[])).get_data()


async def test_validate_logs_in_without_fetching_data() -> None:
    server = FakePowerMaster(status_codes=[])
    await _client(server).async_validate()

    assert len(server.login_payloads) == 1
    assert server.status_calls == 0


async def test_endpoint_error_status_raises_error() -> None:
    server = FakePowerMaster(status_codes=[500])
    with pytest.raises(PowerMasterError, match="HTTP 500"):
        await _client(server).get_data()


async def test_second_forbidden_after_relogin_raises_error() -> None:
    server = FakePowerMaster(status_codes=[403, 403])
    with pytest.raises(PowerMasterError, match="HTTP 403"):
        await _client(server).get_data()
    assert len(server.login_payloads) == 2


async def test_battery_test_status_must_be_an_object() -> None:
    class BatteryStatusServer(FakePowerMaster):
        def get(self, url: str, **kwargs: Any) -> FakeResponse:
            path = url.split("/local/", 1)[1]
            if path == ENDPOINTS["battery_test"]:
                return FakeResponse(200, json_body=["not", "a", "dict"])
            return super().get(url, **kwargs)

    server = BatteryStatusServer(status_codes=[200])
    client = _client(server)
    await client.async_validate()
    with pytest.raises(PowerMasterError, match="unexpected format"):
        await client.async_get_battery_test()


async def test_update_schedule_posts_the_schedule_row() -> None:
    class ScheduleServer(FakePowerMaster):
        def __init__(self) -> None:
            super().__init__(status_codes=[200])
            self.schedule_posts: list[Any] = []

        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if "scheduled/shutdown/edit" in url:
                self.schedule_posts.append(kwargs.get("json"))
                return FakeResponse(200, json_body={"ok": True})
            return super().post(url, **kwargs)

    server = ScheduleServer()
    client = _client(server)
    await client.async_validate()
    payload = {"id": 7, "active": False}
    await client.async_update_schedule(payload)
    assert server.schedule_posts == [payload]
