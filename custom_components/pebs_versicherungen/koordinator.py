"""Ablauf in Home Assistant: Dokumente holen, lesen, Verträge zusammenführen, prüfen, speichern, Entitäten melden."""

from __future__ import annotations

import asyncio
import copy
import datetime as dt
import logging
import re
import uuid
from collections import deque
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import assistent as assi
from . import lernen as ln
from . import (
    ablageorte,
    auslesen,
    diagramme,
    finanzguru,
    freistellung,
    hinweise,
    konto,
    krypto,
    pruefung,
    quellen,
    steuern,
    tarife,
    verbindung,
    verbund,
    vertraege,
    wissen,
)
from .auftraege import Rueckfragen
from .const import (
    CONF_DRIVE_ORDNER,
    ZWISCHENSPEICHERN_JE,
    DRIVE_THEMEN,
    CONF_IMAP,
    CONF_INTERVALL,
    CONF_KINDER,
    CONF_KRYPTO_BESTAND,
    CONF_KRYPTO_KURS,
    CONF_KRYPTO_WAEHRUNG,
    CONF_PAPERLESS,
    CONF_PAPERLESS_SUCHE,
    CONF_PERSONEN,
    CONF_SPARPLAN,
    CONF_STEUERBERATER,
    CONF_VERANLAGUNG,
    CONF_VERDIENER,
    CONF_WEBDAV,
    CONF_WOHNEIGENTUM,
    CONF_WOHNFLAECHE,
    DOMAIN,
    KRYPTO_PAUSE_S,
    LESER_VERSION,
    NAME,
    PAPERLESS_SUCHE,
    PAPERLESS_SUCHE_ALT,
    PROBE_TEXT_MAX,
    REPO,
    SIGNAL_NEU,
    SPEICHER_VERSION,
    STANDARD,
    VERBUND_EREIGNIS,
    VERBUND_ZENTRALE,
    START_VERZOEGERUNG_S,
    TEXT_CACHE_MAX,
    TEXT_CACHE_S,
    VERSION,
)
from .nach_start import async_call_later, async_track_time_interval

_LOGGER = logging.getLogger(__name__)

LEER = {
    "belege": {},  # Quelle:ID → {geaendert, leser, meta, relevant, beleg}
    "kaeufe": {},  # Referenz → Krypto-Posten (aus Mails oder von Hand)
    "mail_uids": [],
    "eingaben": {"vertraege": {}, "manuell": [], "zuordnung": {}},
    "antworten": {},
    "lernen": {"wissen": [], "eigene": {}},  # was aus deinen Antworten gelernt wurde (lernen.py)
    "freistellung": {},  # Freistellungsaufträge: Schlüssel → {bank, betrag, seit, fuer}
    "ertraege": {},  # Kapitalerträge von Hand: Jahr → Schlüssel → Betrag bzw. {betrag, steuer, bank, fuer}
    "freistellung_rollen": {},  # Person → paar | eigen | aus (eigene Angabe, sonst automatisch)
    "befund_historie": {},
    "verlauf": {},
    "drive_gefunden": {},
    "auftraege": [],  # Rückfragen an Claude (siehe auftraege.py)
    "sofort": {},  # Sofort-Start der Claude-Aufgabe über den peBs Assistenten
}
HISTORIE_MAX = 400
# peBs Kontoauszüge (falls kein Finanzguru-Export in den Drive-Ordnern liegt): Abfragen für Kapitalerträge
KA_DOMAIN = "pebs_kontoauszuege"
KA_ABFRAGEN = ({"kategorie": "Einnahmen/Kapitalertraege"}, {"kategorie": "Finanzen/Steuern"}, {"suche": "zins"},
               {"suche": "dividende"}, {"suche": "ausschüttung"}, {"suche": "kapitalertragsteuer"})


class Uebersicht:
    """Hält Daten und Ergebnis der Integration und führt die Läufe aus."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.opt: dict[str, Any] = {**STANDARD, **(entry.data or {}), **(entry.options or {})}
        if self.opt.get(CONF_PAPERLESS_SUCHE) == PAPERLESS_SUCHE_ALT:
            self.opt[CONF_PAPERLESS_SUCHE] = PAPERLESS_SUCHE
        self.speicher: Store[dict[str, Any]] = Store(hass, SPEICHER_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self.daten: dict[str, Any] = _leer()
        self.ergebnis: dict[str, Any] = {}
        self.status: dict[str, Any] = {"zustand": "startet", "letzter_lauf": None, "letzter_abruf": None,
                                       "meldungen": [], "quellen": {}, "rueckfragen_stand": None}
        # Letzte Abrufe von Dateien aus Synology Drive (Zeit, Programm, Ergebnis – ohne Dateinamen), siehe datei.py
        self.datei_abrufe: deque[dict[str, Any]] = deque(maxlen=20)
        self._sperre = asyncio.Lock()
        self._abmelden: list[Any] = []
        self.lernen = ln.Lernen(hass, DOMAIN, NAME, lambda: self.daten, lambda hid, wert: self.async_beantworten(hid, wert, None),
                                lambda: self.async_speichern(), stufen={"schwere": {"mittel": "info"}})
        self._nachholen_ab: Any = None  # Abruf nach einem Verbindungsabbruch (verbindung.py)
        self._nachgeholt = 0
        self._krypto_timer: Any = None
        # Finanzguru-Export: nur im Speicher (Buchungen landen nicht im .storage), nach einem Neustart neu gelesen
        self.finanzguru: dict[str, Any] | None = None
        # Ohne Export: Zinsen, Dividenden und Steuern aus peBs Kontoauszüge (ebenfalls nur im Speicher)
        self.kapital_ka: dict[str, Any] | None = None
        # Rückfragen an Claude (beantwortet von der Claude-Aufgabe des peBs Assistenten)
        self.rueckfragen = Rueckfragen(self)
        # Dokumenttexte für den Originalwortlaut der Tarife – nur im Arbeitsspeicher, kurz
        self._texte: dict[str, tuple[float, str]] = {}

    # ------------------------------------------------------------------ Grundlagen

    def geraet_info(self) -> DeviceInfo:
        return DeviceInfo(identifiers={(DOMAIN, self.entry.entry_id)}, name=NAME, manufacturer="peBs",
                          model="Versicherungen, Vorsorge, Steuern", sw_version=VERSION,
                          entry_type=DeviceEntryType.SERVICE, configuration_url=REPO)

    def _heute(self) -> str:
        return dt_util.now().date().isoformat()

    async def async_laden(self) -> None:
        gespeichert = await self.speicher.async_load() or {}
        daten = _leer()
        for k, v in gespeichert.items():
            if k in daten and isinstance(v, type(daten[k])):
                daten[k] = v
        for k, v in _leer()["eingaben"].items():
            daten["eingaben"].setdefault(k, v)
        hinweise.umstellen(daten["antworten"])  # Antworten bis 1.29 (art) → Zustände von „Zu tun“ (ab 1.30.0)
        self.daten = daten

    async def async_speichern(self) -> None:
        await self.speicher.async_save(self.daten)

    async def _zwischenspeichern(self, neu: int) -> None:
        """Lange Läufe (erstes Lesen vieler Dokumente): alle ZWISCHENSPEICHERN_JE neu gelesenen sichern – ein Neustart
        von Home Assistant mitten im Lauf verliert sonst alles bis dahin Gelesene und fängt von vorn an."""
        if neu and neu % ZWISCHENSPEICHERN_JE == 0:
            await self.async_speichern()

    async def async_start(self) -> None:
        self._abmelden.append(self.lernen.start())
        # Sofort aus den gespeicherten Belegen rechnen, Dokumente erst nach dem Start holen
        await self.async_aktualisieren("Start", holen=False)
        self._abmelden.append(async_call_later(self.hass, START_VERZOEGERUNG_S, self._zeitplan))
        stunden = max(1, int(self.opt.get(CONF_INTERVALL) or 12))
        self._abmelden.append(async_track_time_interval(self.hass, self._zeitplan, dt.timedelta(hours=stunden)))
        krypto_entitaeten = [e for e in (self.opt.get(CONF_KRYPTO_BESTAND), self.opt.get(CONF_KRYPTO_KURS),
                                         self.opt.get(CONF_KRYPTO_WAEHRUNG)) if e]
        if krypto_entitaeten:
            self._abmelden.append(async_track_state_change_event(self.hass, krypto_entitaeten, self._krypto_neu))
        self.rueckfragen.async_start()

    async def async_stop(self) -> None:
        self.rueckfragen.async_stop()
        for ab in self._abmelden:
            ab()
        self._abmelden.clear()
        self._nachholen_weg()
        if self._krypto_timer:
            self._krypto_timer()
            self._krypto_timer = None
        await self.async_speichern()

    async def _zeitplan(self, _jetzt: Any = None) -> None:
        self._nachholen_weg()
        self._nachgeholt = 0
        await self._alles_holen("Zeitplan")

    async def _alles_holen(self, grund: str) -> None:
        """Quellen abrufen. War die NAS oder Paperless dabei nicht zu erreichen, in zehn Minuten noch einmal –
        sonst bliebe es bis zum nächsten Zeitplan beim alten Stand."""
        vorher = verbindung.ausfaelle()
        await self.async_aktualisieren(grund, holen=True)
        if verbindung.ausfaelle() == vorher or self._nachgeholt >= verbindung.NACHHOLEN_MAX:
            return
        if not self._abmelden:  # inzwischen beendet
            return
        self._nachgeholt += 1
        self._nachholen_weg()
        self._nachholen_ab = async_call_later(self.hass, verbindung.NACHHOLEN_S, self._nachholen)

    async def _nachholen(self, _jetzt: Any = None) -> None:
        self._nachholen_ab = None
        await self._alles_holen("Nachgeholt nach Verbindungsabbruch")

    def _nachholen_weg(self) -> None:
        if self._nachholen_ab:
            self._nachholen_ab()
            self._nachholen_ab = None

    @callback
    def _krypto_neu(self, _event: Event) -> None:
        """Neuer Krypto-Kurs/Bestand: gesammelt nach kurzer Pause neu rechnen (ohne Dokumente zu holen)."""
        if self._krypto_timer:
            return

        async def _los(_jetzt: Any) -> None:
            self._krypto_timer = None
            await self.async_aktualisieren("Krypto-Kurs", holen=False, speichern=False)

        self._krypto_timer = async_call_later(self.hass, KRYPTO_PAUSE_S, _los)

    # ------------------------------------------------------------------ Lauf

    async def async_aktualisieren(self, grund: str, holen: bool = True, speichern: bool = True) -> dict[str, Any]:
        async with self._sperre:
            meldungen: list[str] = []
            if holen:
                self.status["zustand"] = "holt"
                async_dispatcher_send(self.hass, SIGNAL_NEU)
                await self._holen(meldungen)
                self.status["letzter_abruf"] = dt_util.now().isoformat(timespec="seconds")
            else:
                meldungen = list(self.status.get("meldungen") or [])
            kontext = self._kontext()
            # Schnappschuss: die Berechnung läuft im Executor, Dienste ändern die Daten im Event-Loop
            schnappschuss = copy.deepcopy({k: self.daten[k] for k in ("belege", "kaeufe", "eingaben", "antworten",
                                                                      "freistellung", "ertraege", "verlauf",
                                                                      "freistellung_rollen")})
            try:
                ergebnis = await self.hass.async_add_executor_job(self._berechnen, kontext, schnappschuss)
            except Exception as err:  # noqa: BLE001 – ein Fehler in einer Regel soll die Integration nicht stoppen
                _LOGGER.exception("Auswertung fehlgeschlagen")
                meldungen.append(f"Auswertung fehlgeschlagen: {err}")
                self.status.update({"zustand": "fehler", "meldungen": meldungen})
                async_dispatcher_send(self.hass, SIGNAL_NEU)
                return {"status": "fehler", "meldungen": meldungen}
            self._historie(ergebnis)
            self.ergebnis = ergebnis
            befunde = ergebnis["pruefung"]["befunde"]
            self.lernen.anwenden(befunde)  # kann „Prüfen“ zur Info machen – deshalb neu zählen
            for s in ergebnis["pruefung"]["anzahl"]:
                ergebnis["pruefung"]["anzahl"][s] = sum(1 for b in befunde if b["offen"] and b["schwere"] == s)
            self.status.update({"zustand": "fehler" if meldungen and not ergebnis["vertraege"] else "ok",
                                "letzter_lauf": dt_util.now().isoformat(timespec="seconds"), "grund": grund,
                                "meldungen": meldungen})
            ergebnis["status"] = dict(self.status)
            if speichern:
                await self.async_speichern()
            async_dispatcher_send(self.hass, SIGNAL_NEU)
            self.hass.bus.async_fire(VERBUND_EREIGNIS, {"herkunft": DOMAIN})  # ab 1.25.0: Zentrale holt neu
            return {"status": self.status["zustand"], "meldungen": meldungen,
                    "vertraege": len(ergebnis["vertraege"]), "befunde_offen": sum(ergebnis["pruefung"]["anzahl"].values())}

    def _namen(self) -> tuple[dict[str, str], dict[str, str]]:
        """{Vorname: person.x} fürs Lesen und {person.x: Anzeigename}."""
        lesen: dict[str, str] = {}
        anzeige: dict[str, str] = {}
        for pid in self.opt.get(CONF_PERSONEN) or []:
            zustand = self.hass.states.get(pid)
            name = str((zustand.attributes.get("friendly_name") if zustand else None) or pid.split(".")[-1])
            anzeige[pid] = name
            vorname = re.split(r"[\s_]+", name.strip())[0]
            if len(vorname) >= 3:
                lesen[vorname] = pid
        return lesen, anzeige

    def _zahl(self, entity_id: str | None) -> float | None:
        if not entity_id:
            return None
        z = self.hass.states.get(entity_id)
        if not z:
            return None
        m = re.search(r"-?\d+(?:\.\d+)?", str(z.state))
        return float(m.group(0)) if m else None

    def _kontext(self) -> dict[str, Any]:
        """Alles aus Home Assistant, was die Berechnung braucht (im Event-Loop gelesen)."""
        _lesen, anzeige = self._namen()
        bestand = self._zahl(self.opt.get(CONF_KRYPTO_BESTAND))
        kurs = self._zahl(self.opt.get(CONF_KRYPTO_KURS))
        waehrung = self._zahl(self.opt.get(CONF_KRYPTO_WAEHRUNG))
        kurs_eur = None
        if kurs:
            kurs_eur = kurs / waehrung if waehrung else kurs
        fg = self.finanzguru or {}
        if fg.get("kapital") is not None:
            kapital = fg["kapital"]
            kapital_quelle = {"art": "finanzguru", "stand": fg.get("stand"), "konten": fg.get("konten_liste") or [],
                              "datei": str(fg.get("pfad") or "").rsplit("/", 1)[-1]}
        elif self.kapital_ka:
            kapital = self.kapital_ka.get("kapital") or []
            kapital_quelle = {"art": "kontoauszuege", "stand": self.kapital_ka.get("stand"),
                              "konten": self.kapital_ka.get("konten") or [], "datei": "peBs Kontoauszüge"}
        else:
            kapital = None
            kapital_quelle = {"laedt": not self.status.get("letzter_abruf")}
        return {"heute": self._heute(), "personen": anzeige, "krypto_bestand": bestand, "krypto_kurs_eur": kurs_eur,
                "finanzguru": self.finanzguru, "kapital": kapital, "kapital_quelle": kapital_quelle,
                # vor dem ersten Abruf nach dem Start fehlt der Finanzguru-Export noch: Zahlungen dann nicht beurteilen
                # (ebenso, wenn er nur wegen einer getrennten Verbindung fehlt)
                "konto_laedt": not self.status.get("letzter_abruf") or self._export_fehlt(),
                "haushalt": {"veranlagung": self.opt.get(CONF_VERANLAGUNG) or "zusammen",
                             "steuerberater": bool(self.opt.get(CONF_STEUERBERATER)),
                             "wohnflaeche": float(self.opt.get(CONF_WOHNFLAECHE) or 0) or None,
                             "wohneigentum": bool(self.opt.get(CONF_WOHNEIGENTUM)),
                             "kinder": int(self.opt.get(CONF_KINDER) or 0),
                             "verdiener": list(self.opt.get(CONF_VERDIENER) or [])},
                "sparplan": float(self.opt.get(CONF_SPARPLAN) or 0)}

    # ------------------------------------------------------------------ Holen

    async def _holen(self, meldungen: list[str]) -> None:
        lesen, _anzeige = self._namen()
        for name, schritt in (("Paperless", lambda: self._paperless(lesen, meldungen)),
                              ("Synology Drive", lambda: self._drive(lesen, meldungen)),
                              ("peBs Kontoauszüge", self._kontoauszuege_kapital),
                              ("Mails", lambda: self._mails(meldungen))):
            try:
                await schritt()
            except Exception as err:  # noqa: BLE001 – eine Quelle soll die anderen nicht stoppen (ab 1.32.1)
                _LOGGER.exception("Quelle fehlgeschlagen: %s", name)
                meldungen.append(f"{name}: {err or type(err).__name__}")

    def _export_fehlt(self) -> bool:
        """Der Finanzguru-Export fehlt nur, weil Synology Drive nicht erreichbar war (ab 1.32.1)."""
        q = self.status["quellen"]
        return self.finanzguru is None and any((q.get(k) or {}).get("zustand") == "fehler"
                                               for k in ("drive", "finanzguru"))

    async def _beleg_lesen(self, meta: dict[str, Any], text: str, lesen: dict[str, str]) -> dict[str, Any]:
        dok = {"id": meta["id"], "titel": meta.get("titel"), "datum": meta.get("datum"), "text": text,
               "korrespondent": meta.get("korrespondent")}
        beleg = await self.hass.async_add_executor_job(auslesen.beleg_lesen, dok, lesen)
        relevant = auslesen.relevant(beleg, meta.get("titel") or "", text)
        # Kontoauszüge zählen nicht als Vertragsdokument, ihre Abbuchungen zu Verträgen werden aber gebraucht
        behalten = relevant or beleg.get("art") == "bankauszug"
        return {"geaendert": meta.get("geaendert"), "leser": LESER_VERSION, "meta": meta, "relevant": relevant,
                "beleg": beleg if behalten else None}

    async def _paperless(self, lesen: dict[str, str], meldungen: list[str]) -> None:
        zugang = quellen.paperless_zugang(self.hass, self.opt.get(CONF_PAPERLESS))
        if not zugang:
            self.status["quellen"]["paperless"] = {"zustand": "nicht eingerichtet"}
            return
        try:
            liste = await quellen.paperless_liste(self.hass, zugang, self.opt.get(CONF_PAPERLESS_SUCHE) or "")
        except (quellen.QuellenFehler, TimeoutError, OSError) as err:
            meldungen.append(f"Paperless: {err}")
            self.status["quellen"]["paperless"] = {"zustand": "fehler", "text": str(err)}
            return
        belege = self.daten["belege"]
        neu = 0
        gesehen = set()
        for meta in liste:
            schluessel = f"paperless:{meta['id']}"
            gesehen.add(schluessel)
            alt = belege.get(schluessel)
            if alt and alt.get("geaendert") == meta["geaendert"] and alt.get("leser") == LESER_VERSION:
                alt["meta"] = {**meta, "quelle": "paperless"}
                continue
            try:
                text = await quellen.paperless_inhalt(self.hass, zugang, meta["id"])
            except (quellen.QuellenFehler, TimeoutError, OSError) as err:
                meldungen.append(f"Paperless-Dokument {meta['id']}: {err}")
                continue
            belege[schluessel] = await self._beleg_lesen({**meta, "quelle": "paperless"}, text, lesen)
            neu += 1
            await self._zwischenspeichern(neu)
        for schluessel in [k for k in belege if k.startswith("paperless:") and k not in gesehen]:
            belege.pop(schluessel)
        self.status["quellen"]["paperless"] = {"zustand": "ok", "treffer": len(liste), "neu_gelesen": neu,
                                               "relevant": sum(1 for k, b in belege.items()
                                                               if k.startswith("paperless:") and b.get("relevant")),
                                               "name": zugang.get("titel")}

    async def _drive(self, lesen: dict[str, str], meldungen: list[str]) -> None:
        zugang = quellen.webdav_zugang(self.hass, self.opt.get(CONF_WEBDAV))
        if not zugang:
            self.status["quellen"]["drive"] = {"zustand": "nicht eingerichtet"}
            return
        eingetragen = [o.strip() for o in re.split(r"[,;\n]", str(self.opt.get(CONF_DRIVE_ORDNER) or ""))
                       if o.strip()]
        # Ordner zu den Themen aus peBs Ordnerstruktur (zentral), dazu die selbst eingetragenen
        zentral = await ablageorte.ordner_fuer(self.hass, DRIVE_THEMEN)
        ordner = list(dict.fromkeys([*eingetragen, *(zentral or [])]))
        automatisch = False
        if not ordner:
            # Weder eingetragen noch aus peBs Ordnerstruktur: passende Ordner suchen (wöchentlich neu)
            gemerkt = self.daten.get("drive_gefunden") or {}
            if gemerkt.get("zeit") and gemerkt["zeit"] > (dt_util.now() - dt.timedelta(days=7)).isoformat():
                ordner = list(gemerkt.get("ordner") or [])
            else:
                try:
                    ordner = await quellen.webdav_ordner_finden(self.hass, zugang)
                except Exception as err:  # noqa: BLE001 – Suche ist ein Komfort, kein Muss
                    meldungen.append(f"Synology Drive: Ordnersuche fehlgeschlagen ({err})")
                    ordner = list(gemerkt.get("ordner") or [])  # nicht merken – beim nächsten Abruf neu suchen
                    if not ordner:
                        self.status["quellen"]["drive"] = {"zustand": "fehler", "text": str(err)}
                        return
                else:
                    self.daten["drive_gefunden"] = {"zeit": dt_util.now().isoformat(timespec="seconds"),
                                                    "ordner": ordner}
            automatisch = True
            if not ordner:
                self.status["quellen"]["drive"] = {"zustand": "keine passenden Ordner gefunden",
                                                   "name": zugang.get("titel"), "ordnerstruktur": zentral is not None}
                return
        fehlend: list[str] = []
        try:
            gross: list[str] = []
            dateien = await quellen.webdav_liste(self.hass, zugang, ordner, fehlend, gross)
        except (quellen.QuellenFehler, TimeoutError, OSError) as err:
            meldungen.append(f"Synology Drive: {err}")
            self.status["quellen"]["drive"] = {"zustand": "fehler", "text": str(err)}
            return
        for o in fehlend:
            meldungen.append(f"Synology Drive: Ordner „{o}“ gibt es nicht (mehr)"
                             + (" – in den Einstellungen austragen." if o in eingetragen else "."))
        for p in gross:
            meldungen.append(f"Synology Drive {p}: zu groß zum Lesen")
        exporte = [d for d in dateien if finanzguru.ist_export(d["pfad"])]
        dateien = [d for d in dateien if not finanzguru.ist_export(d["pfad"])]
        await self._finanzguru(zugang, exporte, meldungen)
        belege = self.daten["belege"]
        neu = 0
        gesehen = set()
        for d in dateien:
            schluessel = f"drive:{d['pfad']}"
            gesehen.add(schluessel)
            stand = d.get("etag") or d.get("geaendert")
            alt = belege.get(schluessel)
            if alt and alt.get("geaendert") == stand and alt.get("leser") == LESER_VERSION:
                continue
            try:
                text = await quellen.webdav_text(self.hass, zugang, d["pfad"])
            except (quellen.QuellenFehler, TimeoutError, OSError) as err:
                meldungen.append(f"Synology Drive {d['pfad']}: {err}")
                continue
            if not text.strip():
                belege[schluessel] = {"geaendert": stand, "leser": LESER_VERSION, "relevant": False, "beleg": None,
                                      "meta": {"id": d["pfad"], "titel": d["pfad"].rsplit("/", 1)[-1], "quelle": "drive",
                                               "hinweis": "keine Textebene (Scan ohne Texterkennung)"}}
                continue
            datum = _datum_aus_http(d.get("geaendert"))
            meta = {"id": d["pfad"], "titel": d["pfad"].rsplit("/", 1)[-1], "datum": datum, "geaendert": stand,
                    "quelle": "drive", "url": None}
            belege[schluessel] = await self._beleg_lesen(meta, text, lesen)
            neu += 1
            await self._zwischenspeichern(neu)
        for schluessel in [k for k in belege if k.startswith("drive:") and k not in gesehen]:
            belege.pop(schluessel)
        self.status["quellen"]["drive"] = {"zustand": "ok", "dateien": len(dateien), "neu_gelesen": neu,
                                           "name": zugang.get("titel"), "ordner": ordner, "automatisch": automatisch,
                                           "zentral": zentral or [], "ordnerstruktur": zentral is not None,
                                           "fehlend": fehlend,
                                           "relevant": sum(1 for k, b in belege.items()
                                                           if k.startswith("drive:") and b.get("relevant"))}

    async def _finanzguru(self, zugang: dict[str, Any], exporte: list[dict[str, Any]], meldungen: list[str]) -> None:
        """Neuesten Finanzguru-Export lesen (nur wenn er sich geändert hat)."""
        datei = finanzguru.neuester(exporte)
        if not datei:
            self.finanzguru = None
            self.status["quellen"]["finanzguru"] = {"zustand": "kein Export gefunden"}
            return
        stand = datei.get("etag") or datei.get("geaendert")
        fg = self.finanzguru
        if fg and fg.get("pfad") == datei["pfad"] and fg.get("geaendert") == stand:
            return
        try:
            inhalt = await quellen.webdav_datei(self.hass, zugang, datei["pfad"])
            erg = await self.hass.async_add_executor_job(_finanzguru_lesen, inhalt, datei["pfad"])
        except (quellen.QuellenFehler, finanzguru.ExportFehler, TimeoutError, OSError) as err:
            meldungen.append(f"Finanzguru-Export: {err}")
            self.status["quellen"]["finanzguru"] = {"zustand": "fehler", "text": str(err),
                                                    "datei": datei["pfad"].rsplit("/", 1)[-1]}
            return
        self.finanzguru = {"pfad": datei["pfad"], "geaendert": stand, **erg}
        self.status["quellen"]["finanzguru"] = {"zustand": "ok", "datei": datei["pfad"].rsplit("/", 1)[-1],
                                                "stand": erg["stand"], "buchungen": erg["anzahl"],
                                                "konten": erg["konten"], "nicht_lesbar": erg["nicht_lesbar"]}

    async def _kontoauszuege_kapital(self) -> None:
        """Ohne Finanzguru-Export: Zinsen, Dividenden und einbehaltene Steuern aus peBs Kontoauszüge holen (Dienst
        ``buchungen``, nur lesend) – für den Tab „Freistellungsaufträge“."""
        if self.finanzguru or not self.hass.services.has_service(KA_DOMAIN, "buchungen"):
            self.kapital_ka = None
            return
        gesehen: dict[str, dict[str, Any]] = {}
        konten: list[dict[str, Any]] = []
        try:
            for abfrage in KA_ABFRAGEN:
                seite = 1
                while True:
                    erg = await self.hass.services.async_call(
                        KA_DOMAIN, "buchungen", {**abfrage, "pro_seite": 1000, "seite": seite}, blocking=True,
                        return_response=True)
                    for b in (erg or {}).get("buchungen") or []:
                        schluessel = b.get("id") or f"{b.get('datum')}|{b.get('konto')}|{b.get('betrag')}|{b.get('zweck')}"
                        gesehen[str(schluessel)] = b
                    if seite >= min(int((erg or {}).get("seiten") or 1), 5):
                        break
                    seite += 1
            if self.hass.services.has_service(KA_DOMAIN, "daten"):
                d = await self.hass.services.async_call(KA_DOMAIN, "daten", {"teile": ["konten"]}, blocking=True,
                                                        return_response=True)
                konten = [{f: k.get(f) for f in ("name", "typ", "von", "bis", "kontostand")}
                          for k in (d or {}).get("konten") or [] if isinstance(k, dict)]
        except Exception as err:  # noqa: BLE001 – die andere Integration ist eine Zugabe, kein Muss
            self.status["quellen"]["kontoauszuege"] = {"zustand": "fehler", "text": str(err)}
            return
        typen = {k["name"]: k.get("typ") for k in konten}
        buchungen = [{**b, "typ": typen.get(b.get("konto"))} for b in gesehen.values()]
        kapital = await self.hass.async_add_executor_job(freistellung.kapital_buchungen, buchungen)
        stand = max((str(k.get("bis") or "") for k in konten), default="") or max(
            (str(b.get("datum") or "") for b in buchungen), default="") or None
        self.kapital_ka = {"kapital": kapital, "konten": konten, "stand": stand}
        self.status["quellen"]["kontoauszuege"] = {"zustand": "ok", "buchungen": len(kapital), "stand": stand,
                                                   "name": "peBs Kontoauszüge"}

    async def _mails(self, meldungen: list[str]) -> None:
        zugang = quellen.imap_zugang(self.hass, self.opt.get(CONF_IMAP))
        if not zugang:
            self.status["quellen"]["mail"] = {"zustand": "nicht eingerichtet"}
            return
        try:
            erg = await self.hass.async_add_executor_job(quellen.mails_holen, zugang, self.daten["mail_uids"])
        except Exception as err:  # noqa: BLE001 – IMAP wirft viele Fehlerarten
            meldungen.append(f"Mails: {err}")
            self.status["quellen"]["mail"] = {"zustand": "fehler", "text": str(err)}
            return
        neu = 0
        for uid, m in erg["neu"].items():
            posten = krypto.kaufmail_lesen(m["betreff"], m["text"], m["datum"])
            if posten:
                self.daten["kaeufe"][posten.get("referenz") or f"mail:{uid}"] = posten
                neu += 1
        self.daten["mail_uids"] = sorted(set(self.daten["mail_uids"]) | set(erg["neu"]), key=lambda u: int(u)
                                         if str(u).isdigit() else 0)[-2000:]
        self.status["quellen"]["mail"] = {"zustand": "ok", "treffer": len(erg["uids"]), "neu": neu,
                                          "name": zugang.get("titel")}

    # ------------------------------------------------------------------ Berechnen (Executor)

    @staticmethod
    def _berechnen(k: dict[str, Any], daten: dict[str, Any]) -> dict[str, Any]:
        heute = k["heute"]
        belege = []
        auszuege = []
        for schluessel, eintrag in daten["belege"].items():
            b = eintrag.get("beleg") or {}
            if b.get("art") == "bankauszug":
                auszuege.append({"zeitraum": b.get("zeitraum") or {}, "abbuchungen": b.get("abbuchungen") or [],
                                 "dokument": schluessel,
                                 "konto": konto.konto_aus_titel((eintrag.get("meta") or {}).get("titel"))})
            if not eintrag.get("relevant") or not eintrag.get("beleg"):
                continue
            meta = eintrag.get("meta") or {}
            b = dict(eintrag["beleg"])
            b.update({"quelle": meta.get("quelle") or schluessel.split(":", 1)[0], "id": meta.get("id"),
                      "titel": meta.get("titel"), "url": meta.get("url"),
                      "datum": b.get("datum") or meta.get("datum")})
            belege.append(b)
        fg = k.get("finanzguru") or {}
        for a in fg.get("auszuege") or []:
            # nur Abbuchungen zu Versicherungen, Vorsorge und Sparen – wie beim PDF-Kontoauszug; „versicherung“: mit
            # Bezug zu Versicherung, Bausparen oder Vorsorge (nur die zählen bei „Zahlungen ohne Vertrag“)
            relevant = []
            for ab in a["abbuchungen"]:
                bezug = ab.get("kategorie") == "Versicherungen" or auslesen.ist_vertragszahlung(
                    ab.get("empfaenger"), ab.get("zweck"))
                if bezug or ab.get("kategorie") == "Sparen":
                    relevant.append({**ab, "versicherung": bezug})
            auszuege.append({**a, "abbuchungen": relevant, "dokument": "finanzguru"})
        eingaben = daten["eingaben"]
        erg = vertraege.zusammenfuehren(belege, eingaben, heute, auszuege, daten["antworten"],
                                        zahlungen_pruefen=not k.get("konto_laedt"))
        if fg and erg.get("konto") is not None:
            erg["konto"]["finanzguru"] = {"stand": fg.get("stand"), "buchungen": fg.get("anzahl"),
                                          "konten": fg.get("konten"), "datei": str(fg.get("pfad") or "").rsplit("/", 1)[-1]}
        vs = erg["vertraege"]
        for v in vs:
            v["personen_namen"] = [k["personen"].get(p, p.split(".")[-1]) for p in v.get("personen") or []]

        # Krypto
        kaeufe = list(daten["kaeufe"].values())
        kr = None
        if kaeufe or k["krypto_bestand"]:
            sparplan = None
            zahlungen = fg.get("krypto") or []
            if k["sparplan"]:
                sparplan = {"betrag_eur": k["sparplan"], "rhythmus": "monatlich"}
            else:
                raten = [p for p in kaeufe if p.get("sparplan") and p.get("gesamt_eur")]
                if raten:
                    sparplan = {"betrag_eur": sorted(raten, key=lambda p: str(p.get("zeit")))[-1]["gesamt_eur"],
                                "rhythmus": "monatlich"}
                else:
                    sparplan = krypto.sparplan_aus_zahlungen(zahlungen, heute)
            kr = krypto.auswerten(kaeufe, k["krypto_bestand"], k["krypto_kurs_eur"], heute, sparplan)
            kr["sparplan"] = sparplan
            kr["zahlungen"] = zahlungen[-60:]
            kr["ohne_bestaetigung"] = krypto.ohne_bestaetigung(kaeufe, zahlungen)
            vs.append(_krypto_vertrag(kr, sparplan, eingaben.get("vertraege", {}).get("krypto") or {}))

        fs = freistellung.auswerten(vs, daten["freistellung"], daten["ertraege"], k.get("kapital"),
                                    k.get("kapital_quelle"), k["haushalt"], k["personen"],
                                    daten.get("freistellung_rollen"), kr, heute)
        st = steuern.auswerten(vs, kr, k["haushalt"], daten["freistellung"], daten["ertraege"], heute, fs=fs)
        pr = pruefung.pruefen(vs, k["haushalt"], st, kr, daten["antworten"], heute, konto=erg.get("konto"))
        je_id = {v["id"]: v for v in vs}
        for b in pr["befunde"]:  # peBs-Verbund (ab 1.25.0): Vertragsnummern und Dokumente der Verträge
            b["bezuege"] = verbund.befund_bezuege(b, je_id)
        dg = diagramme.berechnen(vs, kr, st, pr["befunde"], list(k["personen"]), heute)
        return {
            "version": VERSION, "stand": dt_util.now().isoformat(timespec="seconds"), "heute": heute,
            "konto_laedt": bool(k.get("konto_laedt")),
            "personen": [{"id": p, "name": n} for p, n in k["personen"].items()], "haushalt": k["haushalt"],
            "kategorien": wissen.KATEGORIEN, "sparten": {s: w["name"] for s, w in wissen.SPARTEN.items()},
            "vertraege": vs, "dokumente": erg["dokumente"], "konto": erg.get("konto"), "pruefung": pr, "steuern": st,
            "freistellung": fs, "krypto": kr,
            "diagramme": dg, "verlauf": dict(sorted(daten["verlauf"].items())[-60:]),
            "anlage_wissen": wissen.ANLAGE_WISSEN, "krypto_tipps": wissen.KRYPTO_TIPPS,
            "quellen": {s: wissen.quelle(s) for s in wissen.Q}, "stand_wissen": wissen.STAND_WISSEN,
            "eingaben": {"freistellung": daten["freistellung"], "ertraege": daten["ertraege"],
                         "freistellung_rollen": daten.get("freistellung_rollen") or {},
                         "zuordnung": eingaben.get("zuordnung") or {}},
        }

    def _historie(self, ergebnis: dict[str, Any]) -> None:
        """Befunde: erstmals/zuletzt gesehen; Monatsstand der Summen für den langen Verlauf."""
        jetzt = self._heute()
        hist = self.daten["befund_historie"]
        aktuell = set()
        for b in ergebnis["pruefung"]["befunde"]:
            aktuell.add(b["id"])
            h = hist.setdefault(b["id"], {"erstmals": jetzt})
            h.update({"zuletzt": jetzt, "titel": b["titel"], "schwere": b["schwere"], "ersparnis": b.get("ersparnis"),
                      "erledigt": None})
            b["erstmals"] = h["erstmals"]
        # direkt nach dem Neustart fehlen die Kontodaten noch – Befunde zu Freistellungsaufträgen und Zahlungen dann
        # nicht erledigen
        laedt = bool(((ergebnis.get("freistellung") or {}).get("quelle") or {}).get("laedt"))
        konto_laedt = bool(ergebnis.get("konto_laedt"))
        for bid, h in hist.items():
            if bid not in aktuell and not h.get("erledigt"):
                if laedt and bid.startswith(("fsa_", "steuer_fsa")):
                    continue
                if konto_laedt and bid.startswith("zahlung:"):
                    continue
                h["erledigt"] = jetzt
        if len(hist) > HISTORIE_MAX:
            for bid in sorted(hist, key=lambda i: hist[i].get("zuletzt") or "")[: len(hist) - HISTORIE_MAX]:
                hist.pop(bid)
        ergebnis["befund_verlauf"] = sorted(({"id": i, **h} for i, h in hist.items() if h.get("erledigt")),
                                            key=lambda h: h.get("erledigt") or "", reverse=True)[:100]
        s = ergebnis["diagramme"]["summen"]
        self.daten["verlauf"][jetzt[:7]] = {
            "jahresbeitraege": s["jahresbeitraege"], "je_kategorie": s["je_kategorie"],
            "vermoegen": ergebnis["diagramme"]["vermoegen"]["summe"],
            "sparpotenzial": ergebnis["pruefung"]["sparpotenzial"],
            "befunde_offen": sum(ergebnis["pruefung"]["anzahl"].values()),
        }
        ergebnis["verlauf"] = dict(sorted(self.daten["verlauf"].items())[-60:])

    # ------------------------------------------------------------------ Eingaben (Dienste)

    async def async_vertrag_speichern(self, vid: str, felder: dict[str, Any]) -> dict[str, Any]:
        e = self.daten["eingaben"]["vertraege"].setdefault(vid, {})
        for k, v in felder.items():
            if v is None or v == "":
                e.pop(k, None)
            else:
                e[k] = v
        if not e:
            self.daten["eingaben"]["vertraege"].pop(vid, None)
        manuell = next((m for m in self.daten["eingaben"]["manuell"] if m.get("id") == vid), None)
        if manuell is not None:
            manuell.update({k: v for k, v in felder.items() if v not in (None, "")})
        await self.async_aktualisieren("Vertrag geändert", holen=False)
        return {"vertrag": vid, "eingabe": self.daten["eingaben"]["vertraege"].get(vid)}

    async def async_vertrag_anlegen(self, felder: dict[str, Any]) -> dict[str, Any]:
        vid = "m_" + uuid.uuid4().hex[:10]
        self.daten["eingaben"]["manuell"].append({"id": vid, **{k: v for k, v in felder.items() if v not in (None, "")}})
        await self.async_aktualisieren("Vertrag angelegt", holen=False)
        return {"vertrag": vid}

    async def async_vertrag_loeschen(self, vid: str) -> dict[str, Any]:
        manuell = self.daten["eingaben"]["manuell"]
        vorher = len(manuell)
        self.daten["eingaben"]["manuell"] = [m for m in manuell if m.get("id") != vid]
        if len(self.daten["eingaben"]["manuell"]) == vorher:
            # Vertrag aus Dokumenten: nur ausblenden (die Dokumente bleiben)
            self.daten["eingaben"]["vertraege"].setdefault(vid, {})["ausgeblendet"] = True
        else:
            self.daten["eingaben"]["vertraege"].pop(vid, None)
        await self.async_aktualisieren("Vertrag entfernt", holen=False)
        return {"vertrag": vid, "entfernt": True}

    async def async_dokument_zuordnen(self, dokument: str, vid: str | None) -> dict[str, Any]:
        z = self.daten["eingaben"]["zuordnung"]
        if vid:
            z[dokument] = vid
        else:
            z.pop(dokument, None)
        await self.async_aktualisieren("Dokument zugeordnet", holen=False)
        return {"dokument": dokument, "vertrag": z.get(dokument)}

    # ------------------------------------------------------------------ peBs Assistent „Zu entscheiden“ (ab 1.35.0)

    def assistent_offen(self, mit_verworfen: bool = False) -> dict[str, Any]:
        """Befunde und Dokumente ohne Vertrag als Gruppen für „Zu entscheiden“ im peBs Assistenten."""
        return {"ok": True, "name": NAME, "gruppen": self.lernen.gruppen(
            assi.gruppen(self.ergebnis or {}, self._heute(), mit_verworfen, self.rueckfragen.liste),
            ((self.ergebnis or {}).get("pruefung") or {}).get("befunde"))}

    async def async_assistent_entscheiden(self, gruppe: str, eid: str, aktion: str,
                                          werte: dict[str, Any] | None) -> dict[str, Any]:
        """Antwort aus „Zu entscheiden“ – dieselben Wege wie die Karte."""
        werte = werte or {}
        if gruppe == ln.GRUPPE:  # „Was bedeutet deine Antwort …?“ (lernen.py)
            return await self.lernen.entscheiden(eid, aktion)
        if gruppe == assi.GRUPPE_VORSCHLAEGE or aktion.startswith("vorschlag:"):  # ab 1.36.0: Claudes Vorschläge
            vid = aktion.split(":", 1)[1] if aktion.startswith("vorschlag:") else eid
            auftrag, _, nr = vid.rpartition(":")
            was = "vorschlag_ablehnen" if aktion == "nicht" else "uebernehmen"
            try:
                await self.rueckfragen.async_auftrag({"aktion": was, "auftrag": auftrag, "vorschlag": nr})
            except HomeAssistantError as err:
                return {"ok": False, "fehler": str(err)}
            return {"ok": True, "text": "Nicht übernommen." if was == "vorschlag_ablehnen" else "Übernommen."}
        if gruppe == assi.GRUPPE_DOKUMENTE:
            dk = assi.dokument_zu_kennung(self.ergebnis, eid)
            if dk is None:
                return {"ok": False, "fehler": "Dieses Dokument gibt es nicht mehr."}
            if aktion == "ignorieren":
                await self.async_dokument_zuordnen(dk["schluessel"], "ignorieren")
                return {"ok": True, "text": "Ignoriert – ändern im Reiter „Dokumente“."}
            if aktion != "zuordnen":
                return {"ok": False, "fehler": f"Unbekannte Aktion „{aktion}“."}
            vid = str(werte.get("vertrag") or "").strip()
            if not any(v.get("id") == vid for v in (self.ergebnis or {}).get("vertraege") or []):
                return {"ok": False, "fehler": "Bitte einen Vertrag wählen."}
            if dk.get("art") == "uebersicht":
                return {"ok": False, "fehler": "Eine Übersicht lässt sich nur ignorieren."}
            await self.async_dokument_zuordnen(dk["schluessel"], vid)
            return {"ok": True, "text": "Zugeordnet."}
        if gruppe != assi.GRUPPE_PRUEFUNG:
            return {"ok": False, "fehler": f"Unbekannter Bereich „{gruppe}“."}
        b = next((x for x in (self.ergebnis or {}).get("pruefung", {}).get("befunde") or [] if x.get("id") == eid), None)
        if b is None:
            return {"ok": False, "fehler": "Diesen Befund gibt es nicht mehr."}
        if aktion == "beendet":
            sonder = b.get("aktionen") or {}
            vid = (b.get("vertraege") or [""])[0]
            if b.get("regel") != "zahlung" or not sonder.get("laeuft") or not vid:
                return {"ok": False, "fehler": "Zu diesem Befund gehört kein Vertrag, der beendet werden kann."}
            felder: dict[str, Any] = {"status": "beendet"}
            if (sonder.get("beendet") or {}).get("ende"):
                felder["ende"] = sonder["beendet"]["ende"]
            await self.async_vertrag_speichern(vid, felder)
            return {"ok": True, "text": "Beim Vertrag als beendet eingetragen."}
        vid = (b.get("vertraege") or [""])[0]
        if aktion.startswith("person:") and b.get("regel") == "daten_person" and vid:  # ab 1.41.0
            person = aktion.split(":", 1)[1]
            if person not in {p["id"] for p in (self.ergebnis or {}).get("personen") or []}:
                return {"ok": False, "fehler": "Diese Person gibt es nicht."}
            await self.async_vertrag_speichern(vid, {"personen": [person]})
            return {"ok": True, "text": "Person beim Vertrag eingetragen."}
        if aktion in ("status:aktiv", "status:beendet") and vid and \
                b.get("regel") in ("daten_unbestaetigt", "daten_status"):
            await self.async_vertrag_speichern(vid, {"status": aktion.split(":", 1)[1]})
            return {"ok": True, "text": "Beim Vertrag eingetragen."}
        try:
            a = assi.befund_antwort(aktion, werte)
        except ValueError as err:
            return {"ok": False, "fehler": str(err)}
        r = await self.async_beantworten(eid, a["antwort"], a["notiz"], spaeter=a["spaeter"])
        if not r.get("ok", True):
            return {"ok": False, "fehler": r.get("fehler") or "Nicht gespeichert."}
        return {"ok": True, "text": r.get("text") or "Gespeichert."}

    @ln.lernend
    async def async_beantworten(self, befund_id: str, antwort: str, notiz: str | None,
                                verbund_von: dict[str, Any] | None = None, spaeter: str | None = None) -> dict[str, Any]:
        """Antwort auf einen Befund (ab 1.30.0 mit den Zuständen von „Zu tun“ im peBs Assistenten, ``hinweise``):
        antwort = Zustand (offen, zu_pruefen, zu_klaeren, wartet, spaeter mit Tag, erledigt, hat_sich_erledigt,
        abgelehnt, ignoriert; „gewollt“ = nichts zu tun, „geaendert“ = erledigt, „zuruecksetzen“ = offen gelten weiter)
        oder „notiz“ (nur die Notiz). ``verbund_von`` = aus der Zentrale (ab 1.25.0). Antwort {ok, befund_id,
        antwort, status, spaeter, text, vorher} – vorher für „Rückgängig“ in der Karte."""
        antworten = self.daten["antworten"]
        heute = self._heute()
        alt = hinweise.neu_lesen(antworten.get(befund_id))
        vor = hinweise.stand(alt, heute)
        vorher = verbund.status({"antwort": alt}, heute)
        jetzt = dt_util.now().isoformat(timespec="seconds")
        if antwort == "notiz":
            neu: dict[str, Any] | None = {**alt} if alt else {"status": "offen", "zeit": jetzt, "von": "hand"}
            neu["notiz"] = notiz or ""
            if not neu["notiz"] and neu.get("status") == "offen" and not neu.get("spaeter"):
                neu = None
        else:
            try:
                neu = hinweise.antwort_neu(antwort, spaeter, heute, jetzt, "verbund" if verbund_von else "hand")
            except ValueError as err:
                return {"ok": False, "befund_id": befund_id, "fehler": str(err)}
            if neu is not None:
                n = notiz if notiz is not None else alt.get("notiz")
                if n:
                    neu["notiz"] = n
                if verbund_von:  # aus der Zentrale: wer es wo erledigt hat (ab 1.25.0)
                    neu["verbund"] = verbund_von
        if neu is None:
            antworten.pop(befund_id, None)
        else:
            antworten[befund_id] = neu
        await self.async_aktualisieren(f"Antwort {antwort}", holen=False)
        nachher = verbund.status({"antwort": antworten.get(befund_id)}, heute)
        if not verbund_von and nachher != vorher:
            self.hass.async_create_task(self._verbund_melden(befund_id, nachher))
        st = hinweise.stand(antworten.get(befund_id), heute)
        return {"ok": True, "befund_id": befund_id, "antwort": antworten.get(befund_id), "status": st["status"],
                "spaeter": st.get("spaeter", ""),
                "text": hinweise.text(st) if antwort != "notiz" else "Notiz gespeichert.",
                "vorher": {"status": vor["status"], "spaeter": vor.get("spaeter", "")}}

    async def async_antwort_ersetzen(self, befund_id: str, neu: dict[str, Any] | None) -> None:
        """Ab 1.31.0 (Claude hakt ab, ``auftraege._abhaken``): Antwort eines Befunds ersetzen (None = wieder offen), neu
        rechnen und – wie ``async_beantworten`` – den geänderten Stand an die Zentrale melden."""
        antworten = self.daten["antworten"]
        heute = self._heute()
        vorher = verbund.status({"antwort": antworten.get(befund_id)}, heute)
        if neu is None:
            antworten.pop(befund_id, None)
        else:
            antworten[befund_id] = neu
        await self.async_aktualisieren("Antwort von Claude", holen=False)
        nachher = verbund.status({"antwort": antworten.get(befund_id)}, heute)
        if nachher != vorher:
            self.hass.async_create_task(self._verbund_melden(befund_id, nachher))

    # ------------------------------------------------------------------ peBs-Verbund (ab 1.25.0)

    def _befund(self, befund_id: str) -> dict[str, Any] | None:
        return next((b for b in (self.ergebnis or {}).get("pruefung", {}).get("befunde") or []
                     if b.get("id") == befund_id), None)

    def verbund_eintraege(self) -> dict[str, Any]:
        erg = self.ergebnis or {}
        je_id = {v["id"]: v for v in erg.get("vertraege") or []}
        return {"ok": True, "name": verbund.QUELLE_NAME, "karte": verbund.KARTE,
                "eintraege": verbund.eintraege((erg.get("pruefung") or {}).get("befunde") or [], je_id)}

    def verbund_suchen(self, bezuege: list[str]) -> dict[str, Any]:
        return {"ok": True, "name": verbund.QUELLE_NAME, "karte": verbund.KARTE,
                "treffer": verbund.suchen((self.ergebnis or {}).get("vertraege") or [], bezuege)}

    async def async_verbund_korrektur(self, d: dict[str, Any]) -> dict[str, Any]:
        """Dienst ``verbund_korrektur`` (Vertrag in docs/verbund.md des peBs Assistenten): stand, weg (gehört zu keiner
        Versicherung), aendern (anderer Vertrag), zurueck – immer für genau ein Paperless-Dokument (ab 1.28.0)."""
        pid = d.get("paperless_id")
        dk = f"paperless:{pid}" if pid else ""
        e = self.daten["eingaben"]
        z = e["zuordnung"]
        vorher = e.setdefault("zuordnung_vorher", {})
        aktion = d.get("aktion") or "stand"
        vertraege = (self.ergebnis or {}).get("vertraege") or []
        eigene = [v for v in vertraege if any(x.get("schluessel") == dk for x in v.get("dokumente") or [])]
        if aktion == "stand":
            beleg = self.daten["belege"].get(dk) or {}
            weg = z.get(dk) == "ignorieren"
            posten = []
            if dk and (weg or eigene or beleg.get("relevant")):
                posten.append({"id": dk, "titel": "Versicherungsdokument", "weg": weg,
                               "text": "gehört zu keiner Versicherung" if weg else "" if eigene else
                               "gelesen, aber noch keinem Vertrag zugeordnet",
                               "weg_text": "Keine Versicherung", "wahl_titel": "Anderer Vertrag",
                               "wahl": verbund.vertrag_wahl(vertraege), "aktuell": eigene[0]["id"] if eigene else ""})
            return {"ok": True, "name": verbund.QUELLE_NAME, "posten": posten, "annehmen": ""}
        if not dk or dk not in self.daten["belege"]:
            return {"ok": False, "fehler": "Dieses Dokument hat die Versicherungsübersicht nicht eingelesen."}
        if aktion == "weg":
            if z.get(dk) != "ignorieren":
                vorher[dk] = z.get(dk) or ""
            await self.async_dokument_zuordnen(dk, "ignorieren")
            return {"ok": True, "text": "Zählt nicht mehr zu den Versicherungen."}
        if aktion == "zurueck":
            await self.async_dokument_zuordnen(dk, vorher.pop(dk, "") or None)
            return {"ok": True, "text": "Steht wieder bei den Versicherungen."}
        if aktion == "aendern":
            v = next((x for x in vertraege if x["id"] == d.get("wert")), None)
            if v is None:
                return {"ok": False, "fehler": "Diesen Vertrag gibt es nicht mehr."}
            vorher.pop(dk, None)
            await self.async_dokument_zuordnen(dk, v["id"])
            return {"ok": True, "text": f"Dem Vertrag „{v.get('name') or v['id']}“ zugeordnet."}
        return {"ok": False, "fehler": f"Unbekannte Aktion „{aktion}“."}

    async def async_verbund_status(self, befund_id: str, status: str, von: str, von_name: str | None,
                                   notiz: str | None) -> dict[str, Any]:
        """Stand aus der Zentrale: in einer anderen Integration erledigt, ignoriert oder wieder offen."""
        b = self._befund(befund_id)
        a = self.daten["antworten"].get(befund_id) or {}
        if b is None and not a:
            return {"ok": False, "fehler": "Befund nicht gefunden"}
        if verbund.status({"antwort": a}, self._heute()) == status or status == "spaeter":
            return {"ok": True, "unveraendert": True}
        name = von_name or von
        if status == "offen":
            if not a.get("verbund"):  # nur zurücknehmen, was die Zentrale gesetzt hat
                return {"ok": True, "unveraendert": True}
            await self.async_beantworten(befund_id, "offen", None, verbund_von={"von": von})
            return {"ok": True}
        jetzt = dt_util.now().isoformat(timespec="seconds")
        text = notiz or (f"In {name} erledigt" if status == "erledigt" else f"In {name} ignoriert")
        await self.async_beantworten(befund_id, "ignoriert" if status == "ignoriert" else "erledigt", text, verbund_von={
            "von": von, "von_name": name, "status": status, "zeit": jetzt})
        return {"ok": True}

    async def _verbund_melden(self, befund_id: str, status: str) -> None:
        """Eigene Antwort an die Zentrale (peBs Assistent ab 1.69.0) – dort gilt sie für dieselbe Sache überall."""
        if not self.hass.services.has_service(VERBUND_ZENTRALE, "verbund_status"):
            return
        b = self._befund(befund_id) or {"id": befund_id}
        e = next(iter(verbund.eintraege([b], {v["id"]: v for v in (self.ergebnis or {}).get("vertraege") or []})))
        try:
            await self.hass.services.async_call(VERBUND_ZENTRALE, "verbund_status", {
                "herkunft": DOMAIN, "id": befund_id, "status": status, "titel": e["titel"],
                "schluessel": e["schluessel"], "bezuege": e["bezuege"]}, blocking=True)
        except Exception as err:  # noqa: BLE001 – die Zentrale ist Zusatz, die Antwort gilt hier trotzdem
            _LOGGER.debug("Zentrale nicht erreicht: %s", err)

    async def async_freistellung(self, bank: str, betrag: float | None, seit: str | None, fuer: str | None,
                                 loeschen: bool, schluessel: str | None = None) -> dict[str, Any]:
        """Freistellungsauftrag je Bank und Person („gemeinsam“ bzw. leer = Ehepaar/Haushalt, sonst person.x)."""
        fsa = self.daten["freistellung"]
        neu = freistellung.auftrag_schluessel(bank, fuer)
        if schluessel and schluessel in fsa and schluessel != neu:
            fsa.pop(schluessel)  # Bank oder Person geändert: alten Eintrag ersetzen
        if loeschen:
            fsa.pop(schluessel or neu, None)
        else:
            alt = fsa.get(neu) or {}
            fsa[neu] = {"bank": bank, "betrag": float(betrag or 0), "seit": seit or alt.get("seit"),
                        "fuer": fuer or "gemeinsam"}
        await self.async_aktualisieren("Freistellungsauftrag", holen=False)
        return {"freistellung": fsa}

    async def async_ertrag(self, bank: str, jahr: int, betrag: float | None, steuer: float | None = None,
                           fuer: str | None = None) -> dict[str, Any]:
        """Kapitalerträge einer Bank in einem Jahr von Hand (z. B. Jahressteuerbescheinigung) – gehen vor den
        Buchungen. Ohne Betrag wird der Eintrag gelöscht."""
        schluessel = freistellung.auftrag_schluessel(bank, fuer)
        j = self.daten["ertraege"].setdefault(str(jahr), {})
        if betrag is None:
            j.pop(schluessel, None)
            if not j:
                self.daten["ertraege"].pop(str(jahr), None)
        elif steuer is None and not fuer:
            j[schluessel] = float(betrag)
        else:
            j[schluessel] = {"bank": bank, "betrag": float(betrag), "steuer": steuer, "fuer": fuer or "gemeinsam"}
        await self.async_aktualisieren("Kapitalertrag", holen=False)
        return {"ertraege": self.daten["ertraege"]}

    async def async_freistellung_rolle(self, person: str, rolle: str | None) -> dict[str, Any]:
        """Wer gehört zum gemeinsamen Pauschbetrag (paar), wer hat einen eigenen (eigen), wer zählt nicht (aus)?
        Ohne Rolle wieder automatisch."""
        rollen = self.daten.setdefault("freistellung_rollen", {})
        if rolle:
            rollen[person] = rolle
        else:
            rollen.pop(person, None)
        await self.async_aktualisieren("Freistellung: Personen", holen=False)
        return {"freistellung_rollen": rollen}

    async def async_kauf(self, posten: dict[str, Any], loeschen: str | None) -> dict[str, Any]:
        if loeschen:
            self.daten["kaeufe"].pop(loeschen, None)
        else:
            ref = posten.get("referenz") or "hand_" + uuid.uuid4().hex[:8]
            self.daten["kaeufe"][ref] = {**posten, "referenz": ref, "quelle": "hand"}
        await self.async_aktualisieren("Krypto-Posten", holen=False)
        return {"posten": len(self.daten["kaeufe"])}

    async def async_probelauf(self, text: str, titel: str, dokument: str | None = None, ab: int = 0) -> dict[str, Any]:
        """Text wie ein Dokument lesen – oder ein vorhandenes Dokument neu holen und zeigen, was erkannt wird."""
        lesen, _ = self._namen()
        if not dokument:
            beleg = await self.hass.async_add_executor_job(
                auslesen.beleg_lesen, {"id": "probe", "titel": titel, "datum": self._heute(), "text": text}, lesen)
            return {"beleg": beleg, "relevant": auslesen.relevant(beleg, titel, text)}

        treffer = self._belege_suchen(dokument)
        if not treffer:
            raise ServiceValidationError(f"Kein Dokument „{dokument}“ gefunden (Schlüssel oder Teil des Titels).")
        if len(treffer) > 1:
            return {"treffer": [{"dokument": k, "titel": (b.get("meta") or {}).get("titel"),
                                 "relevant": bool(b.get("relevant"))} for k, b in treffer[:20]],
                    "hinweis": "Mehrere Dokumente passen – bitte den Schlüssel angeben."}
        schluessel, eintrag = treffer[0]
        meta = eintrag.get("meta") or {}
        titel = titel or str(meta.get("titel") or "")
        try:
            text = await self.async_text_holen(schluessel)
        except (quellen.QuellenFehler, TimeoutError, OSError) as err:
            raise HomeAssistantError(f"Dokument nicht lesbar: {err}") from err
        dok = {"id": meta.get("id"), "titel": titel, "datum": meta.get("datum") or self._heute(), "text": text,
               "korrespondent": meta.get("korrespondent")}
        beleg = await self.hass.async_add_executor_job(auslesen.beleg_lesen, dok, lesen)
        aktuell = next((d for d in self.ergebnis.get("dokumente") or [] if d.get("schluessel") == schluessel), {})
        namen = {v["id"]: v.get("name") for v in self.ergebnis.get("vertraege") or []}
        return {
            "dokument": schluessel, "titel": titel, "relevant": auslesen.relevant(beleg, titel, text), "beleg": beleg,
            "zugeordnet": [{"id": i, "name": namen.get(i)} for i in aktuell.get("vertraege") or []],
            "verknuepft": aktuell.get("verknuepft"),
            "nummern_im_text": [n for _p, n in auslesen.nummern(auslesen.normalisieren(text))][:10],
            "nummern_im_titel": auslesen.nummern_im_titel(titel),
            "zeichen": len(text), "ab": ab, "text": text[ab:ab + PROBE_TEXT_MAX],
        }

    async def async_tarif_text(self, vid: str, nr: int | None = None) -> dict[str, Any]:
        """Originalwortlaut der Tarife eines Vertrags – auf Abruf aus Paperless bzw. Drive, nicht gespeichert."""
        v = next((x for x in self.ergebnis.get("vertraege") or [] if x.get("id") == vid), None)
        if v is None:
            raise ServiceValidationError(f"Unbekannter Vertrag „{vid}“.")
        aus = []
        for i, t in enumerate(v.get("tarife") or []):
            if nr is not None and i != nr:
                continue
            teile: list[dict[str, Any]] = []
            fehler: list[str] = []
            for art, q in (("abschnitt", t.get("quelle")), ("bedingungen", t.get("bedingungen"))):
                if not q or not q.get("dokument"):
                    continue
                try:
                    roh = await self._text_gecacht(q["dokument"])
                except (HomeAssistantError, quellen.QuellenFehler, TimeoutError, OSError) as err:
                    fehler.append(f"„{q.get('titel') or q['dokument']}“ ist gerade nicht lesbar ({err}).")
                    continue
                if art == "abschnitt":
                    stuecke = await self.hass.async_add_executor_job(tarife.originaltext, roh, t, v.get("nummer"))
                else:
                    stuecke = await self.hass.async_add_executor_job(tarife.bedingungen_text, roh, t.get("teil") or "")
                for st in stuecke:
                    st.update({"dokument": q["dokument"], "dok_titel": q.get("titel"), "dok_datum": q.get("datum"),
                               "dok_art": q.get("art"), "fremd": bool(q.get("fremd"))})
                teile.extend(stuecke)
            aus.append({"nr": i, "name": t.get("name"), "teile": teile, "fehler": fehler})
        return {"ok": True, "vertrag_id": vid, "tarife": aus}

    async def _text_gecacht(self, schluessel: str) -> str:
        jetzt = dt_util.utcnow().timestamp()
        for k in [k for k, (zeit, _t) in self._texte.items() if jetzt - zeit > TEXT_CACHE_S]:
            self._texte.pop(k, None)
        if schluessel in self._texte:
            return self._texte[schluessel][1]
        if schluessel not in (self.daten.get("belege") or {}):
            raise HomeAssistantError("Dokument nicht mehr bekannt")
        text = await self.async_text_holen(schluessel)
        while len(self._texte) >= TEXT_CACHE_MAX:
            self._texte.pop(min(self._texte, key=lambda k: self._texte[k][0]))
        self._texte[schluessel] = (jetzt, text)
        return text

    def _belege_suchen(self, suche: str) -> list[tuple[str, dict[str, Any]]]:
        """Gespeicherte Belege nach Schlüssel („drive:/…“, „paperless:453“) oder Teil des Titels."""
        belege = self.daten["belege"]
        if suche in belege:
            return [(suche, belege[suche])]
        s = suche.strip().lower()
        treffer = [(k, b) for k, b in belege.items() if s and s in str((b.get("meta") or {}).get("titel") or "").lower()]
        return sorted(treffer, key=lambda kb: (not kb[1].get("relevant"), kb[0]))

    async def async_text_holen(self, schluessel: str) -> str:
        quelle, _, ident = schluessel.partition(":")
        if quelle == "paperless":
            zugang = quellen.paperless_zugang(self.hass, self.opt.get(CONF_PAPERLESS))
            if not zugang:
                raise HomeAssistantError("Paperless ist nicht eingerichtet.")
            return await quellen.paperless_inhalt(self.hass, zugang, int(ident))
        if quelle == "drive":
            zugang = quellen.webdav_zugang(self.hass, self.opt.get(CONF_WEBDAV))
            if not zugang:
                raise HomeAssistantError("Synology Drive (WebDAV) ist nicht eingerichtet.")
            return await quellen.webdav_text(self.hass, zugang, ident)
        raise HomeAssistantError(f"Quelle „{quelle}“ lässt sich nicht neu lesen.")


def _leer() -> dict[str, Any]:
    return copy.deepcopy(LEER)


def _datum_aus_http(wert: str | None) -> str | None:
    if not wert:
        return None
    try:
        from email.utils import parsedate_to_datetime  # noqa: PLC0415

        return parsedate_to_datetime(wert).date().isoformat()
    except (TypeError, ValueError):
        return None


def _finanzguru_lesen(inhalt: bytes, pfad: str) -> dict[str, Any]:
    """Export lesen und nur das behalten, was die Berechnung braucht (im Executor)."""
    roh = finanzguru.lesen(inhalt)
    buchungen = roh["buchungen"]
    stand = finanzguru.stand(buchungen, pfad)
    konten = finanzguru.konten(buchungen, stand)
    return {"stand": stand, "anzahl": len(buchungen), "konten": len(konten),
            "nicht_lesbar": roh["nicht_uebernommen"],  # nie still weglassen: die Karte nennt sie, gefragt wird in peBs Kontoauszüge
            "konten_liste": [{f: k.get(f) for f in ("name", "von", "bis", "kontostand", "buchungen")} for k in konten],
            "auszuege": finanzguru.auszuege(buchungen, stand), "krypto": finanzguru.krypto_zahlungen(buchungen),
            "kapital": freistellung.kapital_buchungen(buchungen)}


def _krypto_vertrag(kr: dict[str, Any], sparplan: dict[str, Any] | None, eingabe: dict[str, Any]) -> dict[str, Any]:
    """Krypto als Sparvertrag in der Übersicht (Sparrate, Wert, investiert)."""
    beitrag = sparplan["betrag_eur"] if sparplan else None
    jb = round(beitrag * 12, 2) if beitrag else None
    erster = min((p["datum"] for p in kr.get("posten") or []), default=None)
    v = {
        "id": "krypto", "schluessel": "krypto", "nummer": "", "nummern": [], "versicherer": "Coinbase",
        "vermittler": None, "produkt": f"{kr.get('waehrung', 'BTC')}-Sparplan" if beitrag else kr.get("waehrung", "BTC"),
        "sparten": ["krypto"], "hauptsparte": "krypto", "kategorie": "vorsorge", "art": "sparen",
        "personen": list(eingabe.get("personen") or []), "objekt": None, "quelle": "krypto", "bausteine": [],
        "umfang": [], "sb": None, "summe": None, "wohnflaeche": None, "fonds": [], "arbeitgeber": False,
        "beitrag": beitrag, "zahlweise": "monatlich" if beitrag else None, "jahresbeitrag": jb,
        "jahresbeitrag_laufend": jb or 0.0, "beitrag_stand": None, "verlauf": [], "aenderungen": [],
        "beginn": erster, "ablauf": None, "hauptfaelligkeit": None, "ende": None,
        "werte": {"wert": kr.get("wert_eur"), "investiert": kr.get("investiert_eur"), "gewinn": kr.get("gewinn_eur")},
        "werte_verlauf": {}, "status": "aktiv" if (kr.get("bestand") or 0) > 0 else "beendet", "dokumente": [],
        "name": f"{kr.get('waehrung', 'BTC')} bei Coinbase", "kuendigung_monate": 0, "naechste_faelligkeit": None,
        "kuendigen_bis": None,
    }
    if jb and erster:
        v["verlauf"] = [{"datum": erster, "jahresbeitrag": jb, "beitrag": beitrag, "zahlweise": "monatlich",
                         "dokument": None, "art": "krypto"}]
    if eingabe.get("name"):
        v["name"] = eingabe["name"]
    return v
