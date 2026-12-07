"""Sensoren: Jahresbeiträge, Sparpotenzial, offene Befunde, nächste Frist, Vermögen, Krypto, Freistellung, Status."""

from __future__ import annotations

import datetime as dt
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import MATCH_ALL, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import rueckfragen
from .const import DOMAIN, SIGNAL_NEU
from .koordinator import Uebersicht

EURO = "€"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
                            ) -> None:
    u: Uebersicht = entry.runtime_data
    async_add_entities([
        Jahresbeitraege(u), Sparpotenzial(u), OffeneBefunde(u), NaechsteFrist(u), Vermoegen(u), KryptoWert(u),
        Freistellung(u), Status(u),
    ])


class Basis(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _unrecorded_attributes = frozenset({MATCH_ALL})

    def __init__(self, u: Uebersicht, key: str, name: str, icon: str) -> None:
        self.u = u
        self._attr_unique_id = f"{DOMAIN}_{key}"
        self.entity_id = f"sensor.pebs_versicherungen_{key}"
        self._attr_name = name
        self._attr_icon = icon
        self._attr_device_info = u.geraet_info()

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_NEU, self._neu))

    @callback
    def _neu(self) -> None:
        self.async_write_ha_state()

    @property
    def e(self) -> dict[str, Any]:
        return self.u.ergebnis or {}

    @property
    def available(self) -> bool:
        return bool(self.u.ergebnis)


class Geld(Basis):
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = EURO
    _attr_suggested_display_precision = 2


class Jahresbeitraege(Geld):
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, u: Uebersicht) -> None:
        super().__init__(u, "jahresbeitraege", "Beiträge pro Jahr", "mdi:shield-account")

    @property
    def native_value(self) -> float | None:
        return ((self.e.get("diagramme") or {}).get("summen") or {}).get("jahresbeitraege")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        s = (self.e.get("diagramme") or {}).get("summen") or {}
        kat = self.e.get("kategorien") or {}
        return {"monatlich": s.get("monatlich"), "versicherungen": s.get("versicherungen"),
                "vorsorge_sparen": s.get("vorsorge_sparen"),
                "je_kategorie": {kat.get(k, k): v for k, v in (s.get("je_kategorie") or {}).items()},
                "je_person": s.get("je_person"), "vertraege_aktiv": s.get("anzahl_aktiv")}


class Sparpotenzial(Geld):
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, u: Uebersicht) -> None:
        super().__init__(u, "sparpotenzial", "Sparpotenzial pro Jahr", "mdi:piggy-bank-outline")

    @property
    def native_value(self) -> float | None:
        return (self.e.get("pruefung") or {}).get("sparpotenzial")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"posten": [{"titel": p["titel"], "ersparnis": p["ersparnis"]}
                           for p in ((self.e.get("diagramme") or {}).get("sparpotenzial") or [])[:10]],
                "hinweis": "Schätzung aus Richtwerten und Ratenzuschlägen – keine Beratung."}


class OffeneBefunde(Basis):
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, u: Uebersicht) -> None:
        super().__init__(u, "offene_befunde", "Offene Befunde", "mdi:clipboard-alert-outline")

    @property
    def native_value(self) -> int | None:
        a = (self.e.get("pruefung") or {}).get("anzahl")
        return sum(a.values()) if a else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        p = self.e.get("pruefung") or {}
        return {**(p.get("anzahl") or {}),
                "wichtigste": [b["titel"] for b in (p.get("befunde") or []) if b.get("offen")
                               and b["schwere"] in ("hoch", "mittel")][:6]}


class NaechsteFrist(Basis):
    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, u: Uebersicht) -> None:
        super().__init__(u, "naechste_frist", "Nächste Frist", "mdi:calendar-alert")

    def _frist(self) -> dict[str, Any] | None:
        heute = self.u._heute()
        fristen = [f for f in ((self.e.get("diagramme") or {}).get("fristen") or []) if f["datum"] >= heute]
        wichtig = [f for f in fristen if f.get("wichtig")]
        return (wichtig or fristen or [None])[0]

    @property
    def native_value(self) -> dt.date | None:
        f = self._frist()
        return dt.date.fromisoformat(f["datum"]) if f else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        f = self._frist() or {}
        return {"titel": f.get("titel"), "text": f.get("text"), "art": f.get("art")}


class Vermoegen(Geld):
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, u: Uebersicht) -> None:
        super().__init__(u, "vorsorgevermoegen", "Vorsorge- und Sparvermögen", "mdi:bank-outline")

    @property
    def native_value(self) -> float | None:
        return ((self.e.get("diagramme") or {}).get("vermoegen") or {}).get("summe")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"posten": [{"name": p["name"], "wert": p["netto"], "art": p["art"], "stand": p["stand"]}
                           for p in ((self.e.get("diagramme") or {}).get("vermoegen") or {}).get("posten") or []]}


class KryptoWert(Geld):
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, u: Uebersicht) -> None:
        super().__init__(u, "krypto_wert", "Krypto-Wert", "mdi:bitcoin")

    @property
    def native_value(self) -> float | None:
        return (self.e.get("krypto") or {}).get("wert_eur")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        k = self.e.get("krypto") or {}
        return {"bestand": k.get("bestand"), "waehrung": k.get("waehrung"), "investiert": k.get("investiert_eur"),
                "gewinn": k.get("gewinn_eur"), "gewinn_prozent": k.get("gewinn_prozent"),
                "gebuehren": k.get("gebuehren_eur"), "gebuehren_prozent": k.get("gebuehren_prozent"),
                "steuerfrei_menge": k.get("steuerfrei_menge"), "naechste_steuerfrei": k.get("naechste_steuerfrei")}


class Freistellung(Geld):
    """Noch nicht verteilter Sparer-Pauschbetrag (Ehepaar bzw. Haushalt); Attribute: alle Töpfe und Prüfstand."""

    def __init__(self, u: Uebersicht) -> None:
        super().__init__(u, "freistellung_frei", "Freistellungsauftrag nicht verteilt", "mdi:cash-check")

    @property
    def native_value(self) -> float | None:
        return ((self.e.get("steuern") or {}).get("freistellung") or {}).get("frei")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        f = (self.e.get("steuern") or {}).get("freistellung") or {}
        fs = self.e.get("freistellung") or {}
        jahr = str(fs.get("jahr") or "")
        eingetragen = [{"bank": e["bank"], "betrag": e["betrag"], "genutzt": e.get("genutzt"), "fuer": e.get("fuer")}
                       for e in f.get("eingetragen") or []]
        return {"grenze": f.get("grenze"), "eingetragen": eingetragen, "bewertung": fs.get("bewertung"),
                "offene_punkte": f.get("offen"),
                "personen": [{"name": i["name"], "pauschbetrag": i["grenze"], "verteilt": i["summe"], "frei": i["frei"],
                              "ertraege_jahr": i["brutto"].get(jahr), "steuer_jahr": i["steuer"].get(jahr),
                              "erwartet_12_monate": i["erwartet"], "bewertung": i["bewertung"]}
                             for i in fs.get("inhaber") or []]}


class Status(Basis):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["startet", "holt", "ok", "fehler"]

    def __init__(self, u: Uebersicht) -> None:
        super().__init__(u, "status", "Status", "mdi:information-outline")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> str | None:
        return self.u.status.get("zustand")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        s = self.u.status
        z = rueckfragen.zaehler(self.u.daten.get("auftraege") or [])
        return {"letzter_lauf": s.get("letzter_lauf"), "letzter_abruf": s.get("letzter_abruf"),
                "meldungen": s.get("meldungen"), "quellen": s.get("quellen"),
                "vertraege": len(self.e.get("vertraege") or []), "dokumente": len(self.e.get("dokumente") or []),
                "rueckfragen_offen": z["offen"], "antworten_neu": z["neu"],
                "rueckfragen_stand": s.get("rueckfragen_stand")}
