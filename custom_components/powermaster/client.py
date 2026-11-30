"""PowerMaster+ REST client: AES challenge login and read-only GET requests.

Logs in the same way as the PowerMaster+ web UI and reads the endpoints listed
in ENDPOINTS. No write requests are sent.
"""

from __future__ import annotations

import random
import string
from typing import Any

import aiohttp
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

# Read-only endpoints. Keys are the names used inside the coordinator data.
ENDPOINTS: dict[str, str] = {
    "status": "rest/v1/ups/status",
    "spec": "rest/v1/ups/spec",
    "summary": "rest/v1/ups/summary",
    "configuration": "rest/v1/ups/configuration/all",
    "energy": "rest/v1/energyuse/metrics",
    "events": "rest/v1/eventlogs/report/recent",
    "calibration": "rest/v1/diagnostic/runtime_calibration",
}

ALPHABET = string.ascii_letters + string.digits


class PowerMasterError(Exception):
    """PowerMaster+ could not be read (connection or protocol problem)."""


class PowerMasterAuthError(PowerMasterError):
    """PowerMaster+ rejected the login."""


def base_url(host: str, port: int) -> str:
    """Base URL of the local PowerMaster+ web service."""
    return f"http://{host}:{port}/local/"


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
            return resp.status, await resp.json()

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

    async def get_data(self) -> dict[str, Any]:
        """Return all endpoints in ENDPOINTS, keyed by their names."""
        return {name: await self._get(path) for name, path in ENDPOINTS.items()}
