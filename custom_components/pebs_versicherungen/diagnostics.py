"""Diagnose: Einstellungen, Status der Quellen, Zahl der Belege und Verträge (ohne Zugangsdaten und Inhalte)."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import VERSION


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    u = entry.runtime_data
    belege = u.daten.get("belege") or {}
    return {
        "version": VERSION,
        "optionen": dict(entry.options or {}),
        "status": u.status,
        "datei_abrufe": list(u.datei_abrufe),
        "belege": {"gesamt": len(belege), "relevant": sum(1 for b in belege.values() if b.get("relevant"))},
        "vertraege": [{"id": v["id"], "status": v.get("status"), "sparten": v.get("sparten"),
                       "dokumente": len(v.get("dokumente") or [])} for v in (u.ergebnis or {}).get("vertraege") or []],
        "befunde": [{"id": b["id"], "schwere": b["schwere"], "offen": b.get("offen")}
                    for b in ((u.ergebnis or {}).get("pruefung") or {}).get("befunde") or []],
    }
