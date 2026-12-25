"""Attrappen der Home-Assistant-Schnittstellen, die ``auftraege.py`` (Rückfragen an Claude) nutzt.

Nachgebildet ist nur, was dieser Teil braucht: Zeit, Zustände mit Änderungs-Ereignissen, Dienste, geplante Aufrufe,
Einträge anderer Integrationen. Ob die echte Home-Assistant-API genau so aussieht, prüfen diese Tests nicht.
"""

from __future__ import annotations

import inspect
import sys
import types
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

ZEITZONE = ZoneInfo("Europe/Berlin")


class Uhr:
    def __init__(self) -> None:
        self.jetzt = datetime(2026, 12, 7, 17, 0, tzinfo=ZEITZONE)

    def now(self) -> datetime:
        return self.jetzt

    def stellen(self, wert: datetime) -> None:
        self.jetzt = wert

    def vor(self, **dauer: float) -> None:
        self.jetzt += timedelta(**dauer)


UHR = Uhr()


def callback(funktion: Callable[..., Any]) -> Callable[..., Any]:
    return funktion


class HomeAssistantError(Exception):
    pass


class ServiceValidationError(HomeAssistantError):
    pass


@dataclass
class State:
    entity_id: str
    state: str
    attributes: dict[str, Any] = field(default_factory=dict)


class Zustaende:
    def __init__(self, hass: FakeHass) -> None:
        self._hass = hass
        self._werte: dict[str, State] = {}

    def get(self, entity_id: str) -> State | None:
        return self._werte.get(entity_id)

    def setzen(self, entity_id: str, wert: Any, attribute: dict[str, Any] | None = None) -> None:
        alt = self._werte.get(entity_id)
        neu = State(entity_id, str(wert), dict(attribute or {}))
        self._werte[entity_id] = neu
        for ids, aktion in list(self._hass.zustand_hoerer):
            if entity_id in ids:
                aktion(SimpleNamespace(data={"entity_id": entity_id, "old_state": alt, "new_state": neu}))


class Dienste:
    def __init__(self) -> None:
        self.registriert: dict[tuple[str, str], Callable[..., Any]] = {}
        self.aufrufe: list[tuple[str, str, dict[str, Any]]] = []

    def has_service(self, domain: str, dienst: str) -> bool:
        return (domain, dienst) in self.registriert

    def async_register(self, domain: str, dienst: str, handler: Callable[..., Any], **_: Any) -> None:
        self.registriert[(domain, dienst)] = handler

    async def async_call(self, domain: str, dienst: str, daten: dict[str, Any], blocking: bool = False,
                         return_response: bool = False) -> Any:
        self.aufrufe.append((domain, dienst, dict(daten)))
        if (domain, dienst) not in self.registriert:
            raise HomeAssistantError(f"Service {domain}.{dienst} not found.")
        ergebnis = self.registriert[(domain, dienst)](dict(daten))
        return await ergebnis if inspect.isawaitable(ergebnis) else ergebnis


@dataclass
class Eintrag:
    domain: str
    options: dict[str, Any] = field(default_factory=dict)


class Eintraege:
    def __init__(self) -> None:
        self.liste: list[Eintrag] = []

    def async_entries(self, domain: str | None = None) -> list[Eintrag]:
        return [e for e in self.liste if domain is None or e.domain == domain]


class FakeHass:
    def __init__(self) -> None:
        self.states = Zustaende(self)
        self.services = Dienste()
        self.config_entries = Eintraege()
        self.spaeter: list[list[Any]] = []  # [fällig um, Aktion]
        self.intervalle: list[Callable[..., Any]] = []
        self.zustand_hoerer: list[tuple[list[str], Callable[..., Any]]] = []
        self.signale: list[str] = []

    async def zeit_vor(self, **dauer: float) -> int:
        """Uhr vorstellen und alles ausführen, was bis dahin geplant ist (auch neu geplantes). Anzahl zurück."""
        ziel = UHR.jetzt + timedelta(**dauer)
        anzahl = 0
        while True:
            faellig = sorted((e for e in self.spaeter if e[0] <= ziel), key=lambda e: e[0])
            if not faellig:
                break
            eintrag = faellig[0]
            self.spaeter.remove(eintrag)
            UHR.stellen(max(UHR.jetzt, eintrag[0]))
            ergebnis = eintrag[1](UHR.jetzt)
            if inspect.isawaitable(ergebnis):
                await ergebnis
            anzahl += 1
        UHR.stellen(ziel)
        return anzahl

    async def takt(self) -> None:
        for aktion in list(self.intervalle):
            ergebnis = aktion(UHR.jetzt)
            if inspect.isawaitable(ergebnis):
                await ergebnis


def _abbrechen(hass: FakeHass, eintrag: list[Any]) -> Callable[[], None]:
    def abbrechen() -> None:
        if eintrag in hass.spaeter:
            hass.spaeter.remove(eintrag)

    return abbrechen


def async_call_later(hass: FakeHass, verzoegerung: float, aktion: Callable[..., Any]) -> Callable[[], None]:
    eintrag = [UHR.jetzt + timedelta(seconds=verzoegerung), aktion]
    hass.spaeter.append(eintrag)
    return _abbrechen(hass, eintrag)


def async_track_point_in_time(hass: FakeHass, aktion: Callable[..., Any], zeitpunkt: datetime) -> Callable[[], None]:
    eintrag = [zeitpunkt, aktion]
    hass.spaeter.append(eintrag)
    return _abbrechen(hass, eintrag)


def async_track_time_interval(hass: FakeHass, aktion: Callable[..., Any], intervall: Any) -> Callable[[], None]:
    hass.intervalle.append(aktion)
    return lambda: hass.intervalle.remove(aktion) if aktion in hass.intervalle else None


def async_track_state_change_event(hass: FakeHass, ids: list[str], aktion: Callable[..., Any]) -> Callable[[], None]:
    eintrag = (list(ids), aktion)
    hass.zustand_hoerer.append(eintrag)
    return lambda: hass.zustand_hoerer.remove(eintrag) if eintrag in hass.zustand_hoerer else None


def async_dispatcher_send(hass: FakeHass, signal: str) -> None:
    hass.signale.append(signal)


def _modul(name: str, **inhalt: Any) -> types.ModuleType:
    modul = sys.modules.get(name) or types.ModuleType(name)
    for schluessel, wert in inhalt.items():
        setattr(modul, schluessel, wert)
    sys.modules[name] = modul
    if "." in name:
        eltern, _, kurz = name.rpartition(".")
        setattr(_modul(eltern), kurz, modul)
    else:
        modul.__path__ = []  # type: ignore[attr-defined]
    return modul


def installieren() -> None:
    """Attrappen als Module registrieren (nur, wenn Home Assistant nicht installiert ist)."""
    _modul("homeassistant")
    _modul("homeassistant.core", callback=callback, HomeAssistant=FakeHass, Event=SimpleNamespace, State=State)
    _modul("homeassistant.exceptions", HomeAssistantError=HomeAssistantError,
           ServiceValidationError=ServiceValidationError)
    _modul("homeassistant.helpers")
    _modul("homeassistant.helpers.dispatcher", async_dispatcher_send=async_dispatcher_send)
    _modul("homeassistant.helpers.start", async_at_started=lambda hass, aktion: (aktion(hass), lambda: None)[1])
    _modul("homeassistant.helpers.event", async_call_later=async_call_later,
           async_track_point_in_time=async_track_point_in_time, async_track_time_interval=async_track_time_interval,
           async_track_state_change_event=async_track_state_change_event)
    _modul("homeassistant.util")
    _modul("homeassistant.util.dt", now=UHR.now)
