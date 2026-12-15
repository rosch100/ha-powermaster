"""Host normalization for PowerMaster+ config input."""

from custom_components.powermaster.client import (
    base_url,
    host_unique_id,
    normalize_host,
)


def test_normalize_host() -> None:
    assert normalize_host("http://ups.example/local/") == "ups.example"
    assert normalize_host("ups.example:8080") == "ups.example"
    assert normalize_host("http://192.168.1.10:8080/local/") == "192.168.1.10"
    assert normalize_host("fd00::20") == "[fd00::20]"
    assert normalize_host("[2001:db8::1]:3052") == "[2001:db8::1]"
    assert normalize_host("http://[2001:db8::1]:3052/local/") == "[2001:db8::1]"
    assert host_unique_id("[2001:0db8::1]") == "[2001:db8::1]"
    assert host_unique_id("[2001:0db8::1]") == host_unique_id("[2001:db8::1]")


def test_base_url_uses_normalize_host() -> None:
    assert (
        base_url("http://ups.example/local/", 8080) == "http://ups.example:8080/local/"
    )
    assert base_url("[2001:db8::1]:3052", 3052) == "http://[2001:db8::1]:3052/local/"
