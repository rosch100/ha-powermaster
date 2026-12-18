"""Prefill helpers for the GitHub tested-device issue form."""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from custom_components.powermaster.tested_device_report import (
    build_issue_url,
    build_report_url,
    notification_message,
)
from homeassistant.exceptions import ServiceValidationError

_ISSUES_NEW = "https://github.com/rosch100/ha-powermaster/issues/new"
_INTEGRATION_VERSION = "0.9.1"


def test_build_issue_url_prefills_known_fields() -> None:
    url = build_issue_url(
        issues_new_url=_ISSUES_NEW,
        manufacturer="PowerWalker",
        model="500R",
        firmware="500 VA / 300 W",
        hw_version="1.0.2",
        ha_version="2026.12.0",
        integration_version_value="0.8.4",
    )

    parsed = urlparse(url)
    assert parsed.path == "/rosch100/ha-powermaster/issues/new"
    query = {key: values[0] for key, values in parse_qs(parsed.query).items()}
    assert query["template"] == "tested_device.yml"
    assert query["title"] == "[Device]: 500R"
    assert query["manufacturer"] == "PowerWalker"
    assert query["model"] == "500R"
    assert query["firmware"] == "500 VA / 300 W"
    assert query["hw_version"] == "1.0.2"
    assert query["result"] == "works"
    assert "software_version" not in query


def test_notification_message_mentions_manual_agent_version() -> None:
    message = notification_message("https://example.test/issue", "500R")
    assert "PowerMaster+ Local version" in message
    assert "does not upload" in message


def test_build_report_url_from_coordinator_data() -> None:
    data: dict[str, Any] = {
        "spec": {
            "upsModel": "500R",
            "ratingPower": "500 VA / 300 W",
            "hardwareVersion": "1.0.2",
        }
    }
    url, model = build_report_url(
        data,
        integration_version_value=_INTEGRATION_VERSION,
        issues_new_url=_ISSUES_NEW,
    )
    assert model == "500R"
    query = parse_qs(urlparse(url).query)
    assert query["firmware"] == ["500 VA / 300 W"]
    assert query["hw_version"] == ["1.0.2"]
    assert query["integration-version"] == [_INTEGRATION_VERSION]


def test_build_report_url_requires_spec_and_model() -> None:
    with pytest.raises(ServiceValidationError, match="specification"):
        build_report_url(
            {},
            integration_version_value=_INTEGRATION_VERSION,
            issues_new_url=_ISSUES_NEW,
        )
    with pytest.raises(ServiceValidationError, match="UPS model"):
        build_report_url(
            {"spec": {"upsModel": "---"}},
            integration_version_value=_INTEGRATION_VERSION,
            issues_new_url=_ISSUES_NEW,
        )
