"""Tests for docs/supported-devices.json maintenance helpers."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.supported_devices import (
    MARKER_END,
    MARKER_START,
    apply_report,
    dedupe_devices,
    identity_key,
    load_devices,
    natural_key,
    normalize_report,
    render_all,
    render_section,
    upsert_device,
)

ROOT = Path(__file__).resolve().parents[1]


def test_normalize_report_requires_core_fields() -> None:
    """Missing model must fail clearly."""
    try:
        normalize_report(
            {"manufacturer": "PowerWalker", "software_version": "1.2.3"},
            issue=1,
        )
    except SystemExit as err:
        assert "required" in str(err)
    else:
        raise AssertionError("expected SystemExit")


def test_normalize_report_unwraps_dropdown_lists() -> None:
    """issue-ops/parser returns dropdown values as one-element lists."""
    device = normalize_report(
        {
            "manufacturer": "PowerWalker",
            "model": "500R",
            "software_version": "1.2.3",
            "result": ["works-with-limitations"],
            "firmware": ["300W"],
        },
        issue=9,
    )
    assert device["result"] == "works-with-limitations"
    assert device["firmware"] == "300W"


def test_identity_key_collapses_whitespace_and_case() -> None:
    assert identity_key("PowerWalker", "500R") == identity_key("powerwalker", " 500R ")


def test_upsert_and_render_roundtrip(tmp_path: Path, monkeypatch) -> None:
    """Applying a report updates JSON and keeps README markers intact."""
    devices_path = tmp_path / "supported-devices.json"
    readme_en = tmp_path / "README.md"
    readme_de = tmp_path / "README.de.md"
    devices_path.write_text(
        json.dumps(
            {
                "software": {"name": "PowerMaster+ Local", "versions": ["1.2.3"]},
                "devices": [],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    for path in (readme_en, readme_de):
        path.write_text(
            f"## Supported\n\n{MARKER_START}\nold\n{MARKER_END}\n",
            encoding="utf-8",
        )

    import scripts.supported_devices as mod

    monkeypatch.setattr(mod, "DEVICES_PATH", devices_path)
    monkeypatch.setattr(
        mod,
        "README_FILES",
        ((readme_en, "en"), (readme_de, "de")),
    )

    mode, device = apply_report(
        {
            "manufacturer": "PowerWalker",
            "model": "VI 1500",
            "software_version": "1.2.3",
            "result": "works",
            "notes": "Sensors OK",
        },
        issue=42,
    )
    assert mode == "add"
    assert device["issue"] == 42
    data = json.loads(devices_path.read_text(encoding="utf-8"))
    assert data["devices"][0]["model"] == "VI 1500"
    assert "1.2.3" in data["software"]["versions"]
    assert "VI 1500" in readme_en.read_text(encoding="utf-8")
    assert "funktioniert" in readme_de.read_text(encoding="utf-8")
    assert "automatically" in readme_en.read_text(encoding="utf-8")


def test_repo_supported_devices_render_matches_files() -> None:
    """Committed README sections match a fresh render from the SSOT."""
    data = load_devices()
    for path, lang in ((ROOT / "README.md", "en"), (ROOT / "README.de.md", "de")):
        text = path.read_text(encoding="utf-8")
        start = text.index(MARKER_START) + len(MARKER_START)
        end = text.index(MARKER_END)
        current = text[start:end].strip("\n")
        expected = render_section(data, lang)
        assert current == expected


def test_upsert_updates_same_model_ignoring_version() -> None:
    """Same manufacturer/model merges even when the agent version differs."""
    data = {
        "software": {"name": "PowerMaster+ Local", "versions": ["1.2.3"]},
        "devices": [
            {
                "manufacturer": "PowerWalker",
                "model": "500R",
                "software_version": "1.2.3",
                "firmware": None,
                "hw_version": "1.0.2",
                "result": "works",
                "notes": "",
                "issue": None,
            }
        ],
    }
    mode = upsert_device(
        data,
        {
            "manufacturer": "PowerWalker",
            "model": "500R",
            "software_version": "1.2.4",
            "firmware": "300W",
            "hw_version": "1.0.2",
            "result": "works-with-limitations",
            "notes": "Schedule quirks",
            "issue": 7,
        },
    )
    assert mode == "update"
    assert data["devices"][0]["software_version"] == "1.2.4"
    assert data["devices"][0]["notes"] == "Schedule quirks"
    assert len(data["devices"]) == 1


def test_upsert_matches_whitespace_variants() -> None:
    """Whitespace/case variants of the model count as the same device."""
    data = {
        "software": {"name": "PowerMaster+ Local", "versions": []},
        "devices": [
            {
                "manufacturer": "PowerWalker",
                "model": "500R",
                "software_version": "1.2.3",
                "firmware": None,
                "hw_version": "1.0.2",
                "result": "works",
                "notes": "",
                "issue": None,
            }
        ],
    }
    mode = upsert_device(
        data,
        {
            "manufacturer": " powerwalker ",
            "model": " 500R ",
            "software_version": "1.2.3",
            "firmware": "300W",
            "hw_version": "1.0.2",
            "result": "works",
            "notes": "",
            "issue": 3,
        },
    )
    assert mode == "update"
    assert len(data["devices"]) == 1
    assert data["devices"][0]["firmware"] == "300W"


def test_upsert_noop_when_unchanged() -> None:
    """Identical report against an existing row is a no-op."""
    row = {
        "manufacturer": "PowerWalker",
        "model": "500R",
        "software_version": "1.2.3",
        "firmware": None,
        "hw_version": "1.0.2",
        "result": "works",
        "notes": "",
        "issue": None,
    }
    data = {
        "software": {"name": "PowerMaster+ Local", "versions": ["1.2.3"]},
        "devices": [dict(row)],
    }
    assert upsert_device(data, dict(row)) == "noop"
    assert len(data["devices"]) == 1


def test_apply_report_noop_does_not_rewrite_files(
    tmp_path: Path, monkeypatch
) -> None:
    """Unchanged apply leaves the SSOT and README files untouched."""
    devices_path = tmp_path / "supported-devices.json"
    readme_en = tmp_path / "README.md"
    readme_de = tmp_path / "README.de.md"
    payload = {
        "software": {"name": "PowerMaster+ Local", "versions": ["1.2.3"]},
        "devices": [
            {
                "manufacturer": "PowerWalker",
                "model": "500R",
                "software_version": "1.2.3",
                "firmware": None,
                "hw_version": "1.0.2",
                "result": "works",
                "notes": "",
                "issue": None,
            }
        ],
    }
    devices_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    readme_en.write_text(
        f"{MARKER_START}\n{render_section(payload, 'en')}\n{MARKER_END}\n",
        encoding="utf-8",
    )
    readme_de.write_text(
        f"{MARKER_START}\n{render_section(payload, 'de')}\n{MARKER_END}\n",
        encoding="utf-8",
    )

    import scripts.supported_devices as mod

    monkeypatch.setattr(mod, "DEVICES_PATH", devices_path)
    monkeypatch.setattr(
        mod,
        "README_FILES",
        ((readme_en, "en"), (readme_de, "de")),
    )

    before_json = devices_path.read_text(encoding="utf-8")
    mode, _device = apply_report(
        {
            "manufacturer": "PowerWalker",
            "model": "500R",
            "software_version": "1.2.3",
            "result": "works",
            "hw_version": "1.0.2",
        },
        issue=None,
    )
    assert mode == "noop"
    assert devices_path.read_text(encoding="utf-8") == before_json


def test_devices_sort_alphabetically_and_numerically() -> None:
    """Models sort by name, with embedded numbers in numeric order."""
    assert natural_key("VI 500") < natural_key("VI 1500")
    assert natural_key("500R") < natural_key("VI 1500")

    data = {
        "software": {"name": "PowerMaster+ Local", "versions": []},
        "devices": [],
    }
    for model in ("VI 1500", "500R", "VI 500"):
        upsert_device(
            data,
            {
                "manufacturer": "PowerWalker",
                "model": model,
                "software_version": "1.2.3",
                "firmware": None,
                "hw_version": None,
                "result": "works",
                "notes": "",
                "issue": None,
            },
        )
    assert [device["model"] for device in data["devices"]] == [
        "500R",
        "VI 500",
        "VI 1500",
    ]


def test_dedupe_collapses_duplicate_identities() -> None:
    """dedupe keeps one row per manufacturer+model."""
    data = {
        "software": {"name": "PowerMaster+ Local", "versions": []},
        "devices": [
            {
                "manufacturer": "PowerWalker",
                "model": "500R",
                "software_version": "1.2.3",
                "firmware": None,
                "hw_version": "1.0.2",
                "result": "works",
                "notes": "",
                "issue": 1,
            },
            {
                "manufacturer": "PowerWalker",
                "model": "500R",
                "software_version": "1.2.4",
                "firmware": "300W",
                "hw_version": "1.0.2",
                "result": "works",
                "notes": "Later report",
                "issue": 2,
            },
        ],
    }
    assert dedupe_devices(data) == 1
    assert len(data["devices"]) == 1
    assert data["devices"][0]["software_version"] == "1.2.4"
    assert data["devices"][0]["firmware"] == "300W"
    assert data["devices"][0]["notes"] == "Later report"


def test_render_all_is_idempotent() -> None:
    """Running render twice does not rewrite unchanged README files."""
    assert render_all() == []
