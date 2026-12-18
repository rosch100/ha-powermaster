"""PowerMaster+ REST client: AES challenge login, reads and explicit control writes.

Logs in the same way as the PowerMaster+ web UI and reads the endpoints listed
in ENDPOINTS. Writes happen through shutdown settings, the command test, and the
diagnostic start/stop calls (battery test, alarm test, runtime estimation).
"""

from __future__ import annotations

import asyncio
import functools
import ipaddress
import json
import random
import string
from collections.abc import Awaitable, Callable
from typing import Any, Concatenate
from urllib.parse import urlparse

import aiohttp
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from homeassistant.exceptions import ServiceValidationError

from .shutdown_settings import ShutdownValues, build_payload, check_stored

SHUTDOWN_SETTINGS_PATH = "rest/v1/shutdown/settings"
COMMAND_TEST_PATH = "rest/v1/advanced/command/test"
BATTERY_TEST_PATH = "rest/v1/diagnostic/battery_test"
ALARM_TEST_PATH = "rest/v1/diagnostic/alarm_test"
RUNTIME_CALIBRATION_PATH = "rest/v1/diagnostic/runtime_calibration"
STOP_RUNTIME_CALIBRATION_PATH = "rest/v1/diagnostic/stop_runtime_calibration"
DIAGNOSTIC_STATE_PATH = "rest/v1/diagnostic/state"
CONNECTED_EQUIPMENT_PATH = "rest/v1/connected/equipment/all"
SCHEDULED_SHUTDOWN_PATH = "rest/v1/scheduled/shutdown"
SCHEDULED_SHUTDOWN_EDIT_PATH = "rest/v1/scheduled/shutdown/edit"
# Value of "eventStage" in the command test request. Taken from the request the
# PowerMaster+ web UI sends; this integration has not verified its meaning on a device.
COMMAND_TEST_EVENT_STAGE = 0
# Body the web UI sends for diagnostic start/stop POSTs (`http.post(path, null)`).
JSON_NULL = b"null"

# Endpoints read on every update. Keys are the names used inside the coordinator data.
ENDPOINTS: dict[str, str] = {
    "status": "rest/v1/ups/status",
    "spec": "rest/v1/ups/spec",
    "summary": "rest/v1/ups/summary",
    "configuration": "rest/v1/ups/configuration/all",
    "energy": "rest/v1/energyuse/metrics",
    "events": "rest/v1/eventlogs/report/recent",
    "calibration": RUNTIME_CALIBRATION_PATH,
    "battery_test": BATTERY_TEST_PATH,
    "alarm_test": ALARM_TEST_PATH,
    "diagnostic_state": DIAGNOSTIC_STATE_PATH,
    "equipment": CONNECTED_EQUIPMENT_PATH,
    "schedules": SCHEDULED_SHUTDOWN_PATH,
    "shutdown": SHUTDOWN_SETTINGS_PATH,
}

ALPHABET = string.ascii_letters + string.digits


class PowerMasterError(Exception):
    """PowerMaster+ could not be read (connection or protocol problem)."""


class PowerMasterAuthError(PowerMasterError):
    """PowerMaster+ rejected the login."""


class PowerMasterUnverifiedError(PowerMasterError):
    """Settings were sent, but reading them back failed, so the result is unknown."""


class PowerMasterSelftestFailed(PowerMasterError):
    """Battery self-test finished with a failed or non-success result."""


def validate_command_file_name(command_file: str) -> str:
    """Return a plain command file name, or raise ServiceValidationError.

    Rejects empty values, path separators, and parent-directory references so the
    name cannot escape PowerMaster+'s command-file directory.
    """
    cleaned = command_file.strip() if isinstance(command_file, str) else ""
    if not cleaned:
        raise ServiceValidationError("Command file name must not be empty")
    if "/" in cleaned or "\\" in cleaned or ".." in cleaned:
        raise ServiceValidationError(
            "Command file must be a plain file name without path separators or '..'"
        )
    return cleaned


def _json_body(path: str, text: str) -> Any:
    """Parse the JSON body of one response; a body that is not JSON is a protocol error."""
    try:
        return json.loads(text)
    except ValueError as err:
        raise PowerMasterError(f"{path} returned no valid JSON") from err


def _settings_object(body: Any) -> dict[str, Any]:
    """Return the shutdown settings object; anything else is a protocol error."""
    if not isinstance(body, dict):
        raise PowerMasterError("shutdown settings have an unexpected format")
    return body


def _serialized[**P, T](
    method: Callable[Concatenate[PowerMasterClient, P], Awaitable[T]],
) -> Callable[Concatenate[PowerMasterClient, P], Awaitable[T]]:
    """Run one client operation at a time and report transport errors as PowerMasterError.

    Polls and the services share one login token. Overlapping
    logins would invalidate each other's token.
    """

    @functools.wraps(method)
    async def wrapper(self: PowerMasterClient, *args: P.args, **kwargs: P.kwargs) -> T:
        async with self._lock:
            try:
                return await method(self, *args, **kwargs)
            except (aiohttp.ClientError, TimeoutError) as err:
                raise PowerMasterError(f"PowerMaster+ not reachable: {err}") from err

    return wrapper


def normalize_host(host: str) -> str:
    """Strip scheme/path/port from user input; bracket IPv6 for URLs."""
    value = host.strip()
    if not value:
        return value
    if "://" in value:
        parsed = urlparse(value)
        if parsed.hostname:
            value = parsed.hostname
        else:
            value = value.split("://", 1)[1]
    if "/" in value.split("]")[-1]:
        value = value.split("/")[0]
    if value.startswith("["):
        close = value.find("]")
        if close != -1:
            rest = value[close + 1 :]
            if not rest or (rest.startswith(":") and rest[1:].isdigit()):
                value = value[1:close]
    elif value.count(":") == 1:
        host_part, _, port_part = value.rpartition(":")
        if port_part.isdigit():
            value = host_part
    candidate = value.strip().strip("[]")
    try:
        parsed_ip = ipaddress.ip_address(candidate)
    except ValueError:
        return candidate
    if parsed_ip.version == 6:
        return f"[{parsed_ip.compressed}]"
    return str(parsed_ip)


def host_unique_id(host: str) -> str:
    """Config-entry unique_id for a host after normalization."""
    return normalize_host(host).lower()


def base_url(host: str, port: int) -> str:
    """Base URL of the local PowerMaster+ web service."""
    return f"http://{normalize_host(host)}:{port}/local/"


def _aes_encrypt(text: str, key: str) -> str:
    """AES-CBC, key == iv, PKCS7, uppercase hex (matches the web UI)."""
    k = key.encode("utf-8")
    padder = padding.PKCS7(128).padder()
    data = padder.update(text.encode("utf-8")) + padder.finalize()
    encryptor = Cipher(algorithms.AES(k), modes.CBC(k)).encryptor()
    return (encryptor.update(data) + encryptor.finalize()).hex().upper()


def _aes_decrypt(hex_text: str, key: str) -> str:
    k = key.encode("utf-8")
    decryptor = Cipher(algorithms.AES(k), modes.CBC(k)).decryptor()
    padded = decryptor.update(bytes.fromhex(hex_text)) + decryptor.finalize()
    unpadder = padding.PKCS7(128).unpadder()
    return (unpadder.update(padded) + unpadder.finalize()).decode("utf-8")


class PowerMasterClient:
    """Login and read access for PowerMaster+."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        base: str,
        username: str,
        password: str,
    ) -> None:
        self._session = session
        self._base = base
        self._username = username
        self._password = password
        self._auth: str | None = None
        self._lock = asyncio.Lock()

    async def _login(self) -> None:
        challenge = "".join(random.choice(ALPHABET) for _ in range(16))
        async with self._session.post(
            f"{self._base}rest/v1/assets/rnd",
            data=challenge,
            headers={"Content-Type": "text/plain"},
        ) as resp:
            if resp.status != 200:
                raise PowerMasterError(f"challenge request failed: HTTP {resp.status}")
            encrypted_key = (await resp.text()).strip()
        session_key = _aes_decrypt(encrypted_key, challenge)

        payload = {
            "userName": _aes_encrypt(self._username, session_key),
            "password": _aes_encrypt(self._password, session_key),
        }
        async with self._session.post(
            f"{self._base}rest/v1/login/verify",
            json=payload,
        ) as resp:
            if resp.status in (401, 403):
                raise PowerMasterAuthError(f"login failed: HTTP {resp.status}")
            if resp.status != 200:
                raise PowerMasterError(f"login failed: HTTP {resp.status}")
            auth = resp.headers.get("Authorization")
        if not auth:
            raise PowerMasterError("login returned no Authorization header")
        self._auth = auth

    @_serialized
    async def async_validate(self) -> None:
        """Check that the credentials work (used by the config flow)."""
        await self._login()

    async def _fetch(self, path: str) -> tuple[int, Any]:
        """Return the HTTP status and, on success, the JSON body of one endpoint."""
        async with self._session.get(
            f"{self._base}{path}",
            headers={"Authorization": self._auth or ""},
        ) as resp:
            if resp.status != 200:
                return resp.status, None
            return resp.status, _json_body(path, await resp.text())

    async def _get(self, path: str) -> Any:
        """GET a JSON endpoint, logging in again once if the token expired."""
        if self._auth is None:
            await self._login()
        status, body = await self._fetch(path)
        if status in (401, 403):
            self._auth = None
            await self._login()
            status, body = await self._fetch(path)
        if status != 200:
            raise PowerMasterError(f"{path} failed: HTTP {status}")
        return body

    async def _post_once(self, path: str, body: Any) -> tuple[int, Any]:
        """Return the HTTP status and, on success, the JSON reply (None when empty).

        `body is None` sends JSON `null`, matching the PowerMaster+ web UI for
        diagnostic start/stop calls.
        """
        headers = {"Authorization": self._auth or ""}
        if body is None:
            headers["Content-Type"] = "application/json"
            request = self._session.post(
                f"{self._base}{path}", data=JSON_NULL, headers=headers
            )
        else:
            request = self._session.post(
                f"{self._base}{path}", json=body, headers=headers
            )
        async with request as resp:
            if resp.status != 200:
                return resp.status, None
            text = await resp.text()
            return resp.status, _json_body(path, text) if text.strip() else None

    async def _post(self, path: str, body: Any) -> Any:
        """POST a JSON body, logging in again once if the token expired.

        Callers read a value first, which logs in; a missing token is a rejected
        request and triggers the same single re-login.
        """
        status, reply = await self._post_once(path, body)
        if status in (401, 403):
            self._auth = None
            await self._login()
            status, reply = await self._post_once(path, body)
        if status != 200:
            raise PowerMasterError(f"{path} failed: HTTP {status}")
        return reply

    async def _post_diagnostic(self, path: str) -> None:
        """Start or stop a diagnostic action (POST with JSON null), once."""
        await self._login()
        status, _reply = await self._post_once(path, None)
        if status != 200:
            raise PowerMasterError(f"{path} failed: HTTP {status}")

    @_serialized
    async def async_apply_shutdown_settings(self, values: ShutdownValues) -> None:
        """Write the shutdown settings and check that PowerMaster+ stored them.

        Sends the complete settings object as the web UI does, with only the given
        values changed, and reads it again afterwards.
        """
        current = _settings_object(await self._get(SHUTDOWN_SETTINGS_PATH))
        # A failed request does not show whether PowerMaster+ stored the values, so the
        # settings are read in every case below and decide.
        post_failure: PowerMasterError | None = None
        try:
            await self._post(SHUTDOWN_SETTINGS_PATH, build_payload(current, values))
        except (PowerMasterError, aiohttp.ClientError, TimeoutError) as err:
            post_failure = err
        try:
            stored = _settings_object(await self._get(SHUTDOWN_SETTINGS_PATH))
        except (PowerMasterError, aiohttp.ClientError, TimeoutError) as err:
            raise PowerMasterUnverifiedError(
                f"the settings were sent, but reading them back failed: {err}"
            ) from err
        mismatched = check_stored(stored, values)
        if mismatched:
            if post_failure is not None:
                raise PowerMasterError(
                    f"PowerMaster+ did not accept the settings ({post_failure}); "
                    f"did not store: {', '.join(mismatched)}"
                ) from post_failure
            raise PowerMasterError(
                f"PowerMaster+ did not store: {', '.join(mismatched)}"
            )
        if post_failure is not None:
            raise PowerMasterUnverifiedError(
                f"PowerMaster+ did not confirm the request ({post_failure}), but the "
                "stored settings match; check them in the web UI"
            )

    @_serialized
    async def async_run_command_test(self, command_file: str) -> str:
        """Run a command script of PowerMaster+ once and return the name it reports.

        The script can shut the host down. Only call this on purpose. Logging in first
        is not a retry: the script is started only once, by one request.
        """
        command_file = validate_command_file_name(command_file)
        await self._login()
        try:
            status, reply = await self._post_once(
                COMMAND_TEST_PATH,
                {
                    "commandFileName": command_file,
                    "eventStage": COMMAND_TEST_EVENT_STAGE,
                },
            )
            if status != 200:
                raise PowerMasterError(f"{COMMAND_TEST_PATH} failed: HTTP {status}")
            result = reply.get("result") if isinstance(reply, dict) else None
            if not result:
                raise PowerMasterError("command test returned no result")
        except (PowerMasterError, aiohttp.ClientError, TimeoutError) as err:
            # The request was sent, so the script may have run.
            raise PowerMasterError(
                f"no clean answer to the command test; the script may have run: {err}"
            ) from err
        return str(result)

    @_serialized
    async def async_get_battery_test(self) -> dict[str, Any]:
        """Return the battery self-test status from PowerMaster+."""
        body = await self._get(BATTERY_TEST_PATH)
        if not isinstance(body, dict):
            raise PowerMasterError("battery test status has an unexpected format")
        return body

    @_serialized
    async def async_start_battery_test(self) -> None:
        """Start the UPS battery self-test (same as Diagnostics → Battery Test)."""
        await self._post_diagnostic(BATTERY_TEST_PATH)

    @_serialized
    async def async_start_alarm_test(self) -> None:
        """Start the UPS alarm/buzzer test (same as Diagnostics → Alarm Test)."""
        await self._post_diagnostic(ALARM_TEST_PATH)

    @_serialized
    async def async_start_runtime_calibration(self) -> None:
        """Start runtime estimation; discharges the battery under load until stopped."""
        await self._post_diagnostic(RUNTIME_CALIBRATION_PATH)

    @_serialized
    async def async_stop_runtime_calibration(self) -> None:
        """Stop a running runtime estimation."""
        await self._post_diagnostic(STOP_RUNTIME_CALIBRATION_PATH)

    @_serialized
    async def async_update_schedule(self, schedule: dict[str, Any]) -> None:
        """Write one scheduled-shutdown row (same payload shape as the web UI edit)."""
        await self._post(SCHEDULED_SHUTDOWN_EDIT_PATH, schedule)

    @_serialized
    async def get_data(self) -> dict[str, Any]:
        """Return all endpoints in ENDPOINTS, keyed by their names."""
        return {name: await self._get(path) for name, path in ENDPOINTS.items()}
