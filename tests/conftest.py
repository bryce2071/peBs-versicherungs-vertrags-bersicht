"""Logik-Module ohne Home Assistant laden: das Paket wird ohne __init__.py (HA-Teil) registriert."""

from __future__ import annotations

import sys
import types
from pathlib import Path

PAKET = Path(__file__).resolve().parents[1] / "custom_components" / "pebs_versicherungen"

_cc = sys.modules.get("custom_components") or types.ModuleType("custom_components")
_cc.__path__ = [str(PAKET.parent)]  # type: ignore[attr-defined]
sys.modules["custom_components"] = _cc
_pv = types.ModuleType("custom_components.pebs_versicherungen")
_pv.__path__ = [str(PAKET)]  # type: ignore[attr-defined]
sys.modules["custom_components.pebs_versicherungen"] = _pv

HEUTE = "2026-12-05"
NAMEN = {"Max": "person.max", "Erika": "person.erika", "Lena": "person.lena"}
