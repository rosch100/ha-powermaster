"""Connected Equipment helpers (UPS SETTING → Connected Equipment).

PowerMaster+ tracks which loads and PowerMaster+ Remote agents hang on which
outlet/bank. Empty outlet slots use type EMPTY and are ignored for counts.
"""

from __future__ import annotations

from typing import Any, Final

EMPTY_TYPE: Final = "EMPTY"


def _walk(node: dict[str, Any]) -> list[dict[str, Any]]:
    """Depth-first list of this node and every nested childEquipmentDatas entry."""
    items = [node]
    for child in node.get("childEquipmentDatas") or []:
        if isinstance(child, dict):
            items.extend(_walk(child))
    return items


def equipment_entries(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Outlet/load entries under the Local agent (not the agent wrapper itself)."""
    root = data.get("equipment")
    if not isinstance(root, dict):
        return []
    agent = root.get("agent")
    if not isinstance(agent, dict):
        return []
    items: list[dict[str, Any]] = []
    for child in agent.get("childEquipmentDatas") or []:
        if isinstance(child, dict):
            items.extend(_walk(child))
    return items


def named_equipment(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Equipment that is not an empty outlet placeholder."""
    return [
        item
        for item in equipment_entries(data)
        if item.get("type") != EMPTY_TYPE
        and (item.get("name") or item.get("id", -1) > 0)
    ]


def shutdown_protected_equipment(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Loads marked as shutdown-protected (PowerMaster+ Remote / protected system)."""
    return [
        item for item in named_equipment(data) if item.get("protectedSystem") is True
    ]


def _unique_names(items: list[dict[str, Any]]) -> list[str]:
    """Ordered unique non-empty equipment names."""
    unique: list[str] = []
    for item in items:
        name = str(item.get("name") or "").strip()
        if name and name not in unique:
            unique.append(name)
    return unique


def equipment_names_summary(data: dict[str, Any]) -> str | None:
    """Comma-separated device names for a diagnostic text sensor."""
    names = _unique_names(named_equipment(data))
    return ", ".join(names) if names else None


def shutdown_protected_summary(data: dict[str, Any]) -> str | None:
    """Comma-separated names of shutdown-protected loads only."""
    names = _unique_names(shutdown_protected_equipment(data))
    return ", ".join(names) if names else None


def equipment_public_fields(item: dict[str, Any]) -> dict[str, Any]:
    """Stable subset of Connected Equipment fields for entity attributes."""
    fields: dict[str, Any] = {
        "name": str(item.get("name") or "").strip() or None,
        "type": item.get("type"),
        "address": (str(item.get("address") or "").strip() or None),
        "outlet": item.get("outletId"),
        "bank": item.get("bankType"),
        "protected": item.get("protectedSystem") is True,
    }
    location = str(item.get("location") or "").strip()
    if location:
        fields["location"] = location
    contact = str(item.get("contact") or "").strip()
    if contact:
        fields["contact"] = contact
    return fields


def equipment_attribute_list(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Named loads as attribute-friendly dicts (empty outlets omitted)."""
    return [equipment_public_fields(item) for item in named_equipment(data)]


def shutdown_protected_attribute_list(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Shutdown-protected loads as attribute-friendly dicts."""
    return [
        equipment_public_fields(item) for item in shutdown_protected_equipment(data)
    ]
