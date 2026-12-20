"""peBs Versicherungen & Verträge – Übersicht über Versicherungen, Vorsorge- und Sparverträge mit Prüfung.

Liest Dokumente aus Paperless-ngx und Synology Drive (WebDAV), Kaufbestätigungen von Coinbase per Mail (IMAP) und
den Krypto-Bestand aus der Coinbase-Integration. Daraus entstehen je Vertrag Beitrag, Preisverlauf, Personen,
Werte und Fristen; die Prüfung meldet Befunde (doppelt, teuer, verzichtbar, Preissprünge, Lücken, Steuern) mit
Quelle und Ersparnis. Die Karte ``custom:pebs-versicherungen-karte`` wird automatisch auf allen Dashboards geladen.
Zu Befunden, Verträgen oder allgemein lassen sich Rückfragen an Claude stellen (``auftrag``); beantwortet werden sie
von der geplanten Claude-Aufgabe des peBs Assistenten (``offene_auftraege`` → ``dokument_lesen`` →
``auftrag_speichern``).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import (
    ANTWORTEN,
    AUFTRAG_AKTIONEN,
    DIENST_AKTUALISIEREN,
    DIENST_ANTWORT,
    DIENST_AUFTRAG,
    DIENST_AUFTRAG_SPEICHERN,
    DIENST_DATEN,
    DIENST_DOKUMENT,
    DIENST_DOKUMENT_LESEN,
    DIENST_ERTRAG,
    DIENST_FREISTELLUNG,
    DIENST_KAUF,
    DIENST_OFFENE_AUFTRAEGE,
    DIENST_PROBELAUF,
    DIENST_ROLLE,
    DIENST_TARIF_TEXT,
    DIENST_VERBUND_EINTRAEGE,
    DIENST_VERBUND_STATUS,
    DIENST_VERBUND_SUCHEN,
    DIENST_VERTRAG,
    DIENST_VERTRAG_ANLEGEN,
    DIENST_VERTRAG_LOESCHEN,
    DOMAIN,
    KARTE_URL,
    STATIC_URL,
    VERBUND_STATUS,
    VERSION,
)
from .datei import DateiAnsicht
from .koordinator import Uebersicht
from .rueckfragen import THEMEN
from .vertraege import EINGABE_FELDER

PLATFORMS = [Platform.SENSOR, Platform.BUTTON, Platform.CALENDAR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type VersicherungenConfigEntry = ConfigEntry[Uebersicht]

_FELDER = {vol.Optional(f): vol.Any(None, str, int, float, bool, list, dict) for f in EINGABE_FELDER}
SCHEMA_VERTRAG = vol.Schema({vol.Required("vertrag_id"): cv.string, **_FELDER})
SCHEMA_ANLEGEN = vol.Schema({vol.Required("name"): cv.string, vol.Optional("nummer"): cv.string,
                             vol.Optional("stand"): cv.string,
                             **{k: v for k, v in _FELDER.items() if str(k) != "name"}})
SCHEMA_ID = vol.Schema({vol.Required("vertrag_id"): cv.string})
SCHEMA_DOKUMENT = vol.Schema({vol.Required("dokument"): cv.string, vol.Optional("vertrag_id", default=""): cv.string})
SCHEMA_ANTWORT = vol.Schema({vol.Required("befund_id"): cv.string, vol.Required("antwort"): vol.In(ANTWORTEN),
                             vol.Optional("notiz"): cv.string})
SCHEMA_FREISTELLUNG = vol.Schema({
    vol.Required("bank"): cv.string,
    vol.Optional("betrag", default=0): vol.All(vol.Coerce(float), vol.Range(min=0, max=2000)),
    vol.Optional("seit"): cv.string, vol.Optional("fuer"): cv.string,
    vol.Optional("loeschen", default=False): cv.boolean,
    vol.Optional("schluessel"): cv.string,  # vorhandener Eintrag (zum Ändern von Bank/Person bzw. Löschen)
})
SCHEMA_ROLLE = vol.Schema({vol.Required("person"): cv.entity_id,
                           vol.Optional("rolle", default=""): vol.In(("paar", "eigen", "aus", ""))})
SCHEMA_ERTRAG = vol.Schema({
    vol.Required("bank"): cv.string, vol.Required("jahr"): vol.All(vol.Coerce(int), vol.Range(min=2000, max=2100)),
    vol.Optional("betrag"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=-1_000_000, max=1_000_000))),
    vol.Optional("steuer"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=-1_000_000, max=1_000_000))),
    vol.Optional("fuer"): cv.string,
})
SCHEMA_KAUF = vol.Schema({
    vol.Optional("datum"): cv.string, vol.Optional("menge"): vol.All(vol.Coerce(float), vol.Range(min=0)),
    vol.Optional("gesamt_eur"): vol.Coerce(float), vol.Optional("gebuehr_eur"): vol.Coerce(float),
    vol.Optional("wert_eur"): vol.Coerce(float), vol.Optional("waehrung", default="BTC"): cv.string,
    vol.Optional("art", default="kauf"): vol.In(("kauf", "verkauf", "reward", "staking")),
    vol.Optional("referenz"): cv.string, vol.Optional("loeschen"): cv.string,
})
SCHEMA_DATEN = vol.Schema({vol.Optional("teile"): vol.All(cv.ensure_list, [cv.string]),
                           vol.Optional("felder"): vol.All(cv.ensure_list, [cv.string])})
# Rückfragen an Claude: Karte (auftrag) und Claude-Aufgabe (offene_auftraege, auftrag_speichern, dokument_lesen)
SCHEMA_AUFTRAG = vol.Schema({
    vol.Optional("aktion", default="neu"): vol.In(AUFTRAG_AKTIONEN),
    vol.Optional("befund_id"): cv.string, vol.Optional("vertrag_id"): cv.string, vol.Optional("text"): cv.string,
    vol.Optional("thema"): vol.In(tuple(THEMEN)),
    vol.Optional("dokument"): cv.string, vol.Optional("wissen"): cv.string, vol.Optional("frist"): cv.string, vol.Optional("steuer"): cv.string,
    vol.Optional("wann", default="sofort"): cv.string,
    vol.Optional("stunden"): vol.All(vol.Coerce(float), vol.Range(min=0, max=48)),
    vol.Optional("auftrag"): cv.string, vol.Optional("vorschlag"): vol.Coerce(int),
    vol.Optional("aufgabe_id"): cv.string, vol.Optional("aufgabe_titel"): cv.string,
})
SCHEMA_OFFENE_AUFTRAEGE = vol.Schema({
    vol.Optional("max"): vol.All(vol.Coerce(int), vol.Range(min=1, max=5)),
    vol.Optional("nur_anzahl", default=False): cv.boolean,
})
# Antworten der Claude-Aufgabe prüft die Integration selbst (verschachtelte Vorschläge, verständliche Fehler)
SCHEMA_AUFTRAG_SPEICHERN = vol.Schema({
    vol.Required("auftrag"): cv.string, vol.Optional("antwort"): vol.Any(None, str),
    vol.Optional("vorschlaege"): vol.Any(None, list), vol.Optional("quellen"): vol.Any(None, list),
}, extra=vol.REMOVE_EXTRA)
SCHEMA_DOKUMENT_LESEN = vol.Schema({vol.Required("dokument"): cv.string})
SCHEMA_VERBUND_STATUS = vol.Schema({
    vol.Required("id"): cv.string, vol.Required("status"): vol.In(VERBUND_STATUS),
    vol.Optional("von", default=""): cv.string, vol.Optional("von_name"): cv.string, vol.Optional("notiz"): cv.string,
})
SCHEMA_VERBUND_SUCHEN = vol.Schema({vol.Required("bezuege"): vol.All(cv.ensure_list, [cv.string], vol.Length(max=300))})
SCHEMA_PROBE = vol.All(
    cv.has_at_least_one_key("text", "dokument"),
    vol.Schema({vol.Optional("text"): cv.string, vol.Optional("titel", default=""): cv.string,
                vol.Optional("dokument"): cv.string, vol.Optional("ab", default=0): vol.All(vol.Coerce(int),
                                                                                             vol.Range(min=0))}),
)
SCHEMA_TARIF_TEXT = vol.Schema({vol.Required("vertrag_id"): cv.string,
                                vol.Optional("tarif"): vol.All(vol.Coerce(int), vol.Range(min=0))})


def _auswahl(erg: dict[str, Any], teile: list[str] | None, felder: list[str] | None) -> dict[str, Any]:
    """Nur bestimmte Teile des Ergebnisses („vertraege“, „pruefung.befunde“), bei Listen nur bestimmte Felder."""
    if teile:
        aus: dict[str, Any] = {}
        for teil in teile:
            wert: Any = erg
            for k in teil.split("."):
                wert = wert.get(k) if isinstance(wert, dict) else None
            aus[teil] = wert
        erg = aus
    if felder:
        def kurz(x: Any) -> Any:
            return {f: x[f] for f in felder if f in x} if isinstance(x, dict) else x

        erg = {k: [kurz(x) for x in v] if isinstance(v, list) else v for k, v in erg.items()}
    return erg


def _uebersicht(hass: HomeAssistant) -> Uebersicht:
    for eintrag in hass.config_entries.async_entries(DOMAIN):
        if eintrag.state is ConfigEntryState.LOADED:
            return eintrag.runtime_data
    raise ServiceValidationError("peBs Versicherungen & Verträge ist nicht eingerichtet oder noch nicht geladen.")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Dienste einmalig anmelden (sie greifen auf den geladenen Eintrag zu)."""

    async def _aktualisieren(call: ServiceCall) -> ServiceResponse:
        return await _uebersicht(hass).async_aktualisieren("Dienst", holen=True)

    async def _daten(call: ServiceCall) -> ServiceResponse:
        u = _uebersicht(hass)
        erg = {**u.ergebnis, "status": u.status, "version": VERSION, "datei_abrufe": list(u.datei_abrufe),
               "rueckfragen": u.rueckfragen.anzeige()}
        return _auswahl(erg, call.data.get("teile"), call.data.get("felder"))

    async def _vertrag(call: ServiceCall) -> ServiceResponse:
        felder = {k: v for k, v in call.data.items() if k != "vertrag_id"}
        return await _uebersicht(hass).async_vertrag_speichern(call.data["vertrag_id"], felder)

    async def _anlegen(call: ServiceCall) -> ServiceResponse:
        return await _uebersicht(hass).async_vertrag_anlegen(dict(call.data))

    async def _loeschen(call: ServiceCall) -> ServiceResponse:
        return await _uebersicht(hass).async_vertrag_loeschen(call.data["vertrag_id"])

    async def _dokument(call: ServiceCall) -> ServiceResponse:
        return await _uebersicht(hass).async_dokument_zuordnen(call.data["dokument"], call.data.get("vertrag_id") or None)

    async def _antwort(call: ServiceCall) -> ServiceResponse:
        return await _uebersicht(hass).async_beantworten(call.data["befund_id"], call.data["antwort"],
                                                        call.data.get("notiz"))

    async def _freistellung(call: ServiceCall) -> ServiceResponse:
        d = call.data
        return await _uebersicht(hass).async_freistellung(d["bank"], d.get("betrag"), d.get("seit"), d.get("fuer"),
                                                          bool(d.get("loeschen")), d.get("schluessel"))

    async def _rolle(call: ServiceCall) -> ServiceResponse:
        return await _uebersicht(hass).async_freistellung_rolle(call.data["person"], call.data.get("rolle") or None)

    async def _ertrag(call: ServiceCall) -> ServiceResponse:
        d = call.data
        return await _uebersicht(hass).async_ertrag(d["bank"], d["jahr"], d.get("betrag"), d.get("steuer"),
                                                    d.get("fuer") or None)

    async def _kauf(call: ServiceCall) -> ServiceResponse:
        d = dict(call.data)
        loeschen = d.pop("loeschen", None)
        if not loeschen and (not d.get("datum") or not d.get("menge")):
            raise ServiceValidationError("Bitte Datum und Menge angeben.")
        if d.get("datum"):
            d["zeit"] = d.pop("datum")
        return await _uebersicht(hass).async_kauf(d, loeschen)

    async def _probelauf(call: ServiceCall) -> ServiceResponse:
        return await _uebersicht(hass).async_probelauf(call.data.get("text") or "", call.data.get("titel") or "",
                                                       call.data.get("dokument") or None, call.data.get("ab") or 0)

    async def _tarif_text(call: ServiceCall) -> ServiceResponse:
        return await _uebersicht(hass).async_tarif_text(call.data["vertrag_id"], call.data.get("tarif"))

    async def _auftrag(call: ServiceCall) -> ServiceResponse:
        return await _uebersicht(hass).rueckfragen.async_auftrag(dict(call.data))

    async def _offene_auftraege(call: ServiceCall) -> ServiceResponse:
        return await _uebersicht(hass).rueckfragen.async_offene(dict(call.data))

    async def _auftrag_speichern(call: ServiceCall) -> ServiceResponse:
        return _uebersicht(hass).rueckfragen.async_antwort_speichern(dict(call.data))

    async def _dokument_lesen(call: ServiceCall) -> ServiceResponse:
        return await _uebersicht(hass).rueckfragen.async_dokument_lesen(dict(call.data))

    async def _verbund_eintraege(call: ServiceCall) -> ServiceResponse:
        return _uebersicht(hass).verbund_eintraege()

    async def _verbund_status(call: ServiceCall) -> ServiceResponse:
        d = call.data
        return await _uebersicht(hass).async_verbund_status(d["id"], d["status"], d.get("von") or "",
                                                            d.get("von_name"), d.get("notiz"))

    async def _verbund_suchen(call: ServiceCall) -> ServiceResponse:
        return _uebersicht(hass).verbund_suchen(list(call.data["bezuege"]))

    def anmelden(name: str, funktion: Any, schema: vol.Schema | None, antwort: SupportsResponse) -> None:
        hass.services.async_register(DOMAIN, name, funktion, schema=schema, supports_response=antwort)

    optional = SupportsResponse.OPTIONAL
    anmelden(DIENST_AKTUALISIEREN, _aktualisieren, None, optional)
    anmelden(DIENST_DATEN, _daten, SCHEMA_DATEN, SupportsResponse.ONLY)
    anmelden(DIENST_VERTRAG, _vertrag, SCHEMA_VERTRAG, optional)
    anmelden(DIENST_VERTRAG_ANLEGEN, _anlegen, SCHEMA_ANLEGEN, optional)
    anmelden(DIENST_VERTRAG_LOESCHEN, _loeschen, SCHEMA_ID, optional)
    anmelden(DIENST_DOKUMENT, _dokument, SCHEMA_DOKUMENT, optional)
    anmelden(DIENST_ANTWORT, _antwort, SCHEMA_ANTWORT, optional)
    anmelden(DIENST_FREISTELLUNG, _freistellung, SCHEMA_FREISTELLUNG, optional)
    anmelden(DIENST_ROLLE, _rolle, SCHEMA_ROLLE, optional)
    anmelden(DIENST_ERTRAG, _ertrag, SCHEMA_ERTRAG, optional)
    anmelden(DIENST_KAUF, _kauf, SCHEMA_KAUF, optional)
    anmelden(DIENST_PROBELAUF, _probelauf, SCHEMA_PROBE, SupportsResponse.ONLY)
    anmelden(DIENST_AUFTRAG, _auftrag, SCHEMA_AUFTRAG, optional)
    anmelden(DIENST_OFFENE_AUFTRAEGE, _offene_auftraege, SCHEMA_OFFENE_AUFTRAEGE, SupportsResponse.ONLY)
    anmelden(DIENST_AUFTRAG_SPEICHERN, _auftrag_speichern, SCHEMA_AUFTRAG_SPEICHERN, optional)
    anmelden(DIENST_DOKUMENT_LESEN, _dokument_lesen, SCHEMA_DOKUMENT_LESEN, SupportsResponse.ONLY)
    anmelden(DIENST_TARIF_TEXT, _tarif_text, SCHEMA_TARIF_TEXT, SupportsResponse.ONLY)
    anmelden(DIENST_VERBUND_EINTRAEGE, _verbund_eintraege, None, SupportsResponse.ONLY)
    anmelden(DIENST_VERBUND_STATUS, _verbund_status, SCHEMA_VERBUND_STATUS, optional)
    anmelden(DIENST_VERBUND_SUCHEN, _verbund_suchen, SCHEMA_VERBUND_SUCHEN, SupportsResponse.ONLY)
    # Dateien aus Synology Drive per Link öffnen
    hass.http.register_view(DateiAnsicht())
    return True


async def async_setup_entry(hass: HomeAssistant, entry: VersicherungenConfigEntry) -> bool:
    u = Uebersicht(hass, entry)
    entry.runtime_data = u
    await u.async_laden()
    entry.async_on_unload(u.async_stop)
    await _karte_anmelden(hass)
    entry.async_on_unload(lambda: _karte_abmelden(hass))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await u.async_start()
    entry.async_on_unload(entry.add_update_listener(_optionen_geaendert))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: VersicherungenConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _optionen_geaendert(hass: HomeAssistant, entry: VersicherungenConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def _karte_anmelden(hass: HomeAssistant) -> None:
    """Karte ausliefern und auf allen Dashboards laden (keine Dashboard-Ressource nötig)."""
    merker = hass.data.setdefault(DOMAIN, {})
    if not merker.get("statisch"):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), True)]
        )
        merker["statisch"] = True
    frontend.add_extra_js_url(hass, KARTE_URL)
    merker["karte"] = True


def _karte_abmelden(hass: HomeAssistant) -> None:
    merker = hass.data.setdefault(DOMAIN, {})
    if merker.pop("karte", False):
        frontend.remove_extra_js_url(hass, KARTE_URL)
