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
        if item.get("type") != EMPTY_TYPE and (item.get("name") or item.get("id", -1) > 0)
    ]


def shutdown_protected_equipment(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Loads marked as shutdown-protected (PowerMaster+ Remote / protected system)."""
    return [item for item in named_equipment(data) if item.get("protectedSystem") is True]


def equipment_names_summary(data: dict[str, Any]) -> str | None:
    """Comma-separated device names for a diagnostic text sensor."""
    names = [str(item.get("name") or "").strip() for item in named_equipment(data)]
    names = [name for name in names if name]
    if not names:
        return None
    # Preserve order, drop duplicates.
    unique: list[str] = []
    for name in names:
        if name not in unique:
            unique.append(name)
    return ", ".join(unique)
