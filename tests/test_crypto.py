"""AES helpers must match the PowerMaster+ web UI (AES-CBC, key == iv, PKCS7)."""

import pytest
from custom_components.powermaster.client import _aes_decrypt, _aes_encrypt
from custom_components.powermaster.values import number_from_text

# Known answer, produced with Node.js crypto (aes-128-cbc, key == iv).
KEY = "0123456789abcdef"
KNOWN_CIPHERTEXT = "D1B7CF0BAF2F741EBDBCAE75EB37FF22"


def test_encrypt_matches_reference_vector() -> None:
    assert _aes_encrypt("admin", KEY) == KNOWN_CIPHERTEXT


@pytest.mark.parametrize("text", ["a", "admin", "admin1!", "x" * 40, "ÄÖÜ-äöü"])
def test_decrypt_inverts_encrypt(text: str) -> None:
    assert _aes_decrypt(_aes_encrypt(text, KEY), KEY) == text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("231.5 V", 231.5),
        ("50.10 Hz", 50.10),
        ("12 %", 12.0),
        ("-3.2 V", -3.2),
        (None, None),
        ("no number", None),
    ],
)
def test_number_extracts_first_value(raw: str | None, expected: float | None) -> None:
    assert number_from_text(raw) == expected
