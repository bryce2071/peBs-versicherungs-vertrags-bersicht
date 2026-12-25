"""Rückfragen an Claude in Home Assistant: Dienste, Zeitpunkte und Sofort-Start über den peBs Assistenten.

Ablauf
1. Karte → Dienst ``auftrag``: Frage oder Auftrag zu einem Befund, einem Vertrag oder allgemein – sofort, in 1–48
   Stunden, heute Mittag/Abend, morgen früh oder mit dem nächsten geplanten Lauf.
2. Beantwortet wird sie von der geplanten Claude-Aufgabe des peBs Assistenten (dieselbe, die dort die Dokumente
   auswertet): ``offene_auftraege`` → bei Bedarf ``dokument_lesen`` → ``auftrag_speichern``.
3. Sofort: Nach einer kurzen Sammelpause bittet Home Assistant den Assistenten, die Aufgabe zu starten
   (``pebs_assistent.claude_starten`` – dort Token, Sammelpause, Stundengrenze und Start nach einem laufenden Lauf;
   vor dem Start fragt er mit ``offene_auftraege``/``nur_anzahl`` nach, ob noch etwas offen ist). Ältere Fassungen
   des Assistenten: Start über ``pebs_assistent.sofort_test``, nicht während ein von hier gestarteter Lauf noch
   unterwegs ist und nicht, solange der Assistent für neue Dokumente ohnehin selbst startet. Ohne Token kommt die
   Rückfrage beim nächsten geplanten Lauf dran.
4. Die Antwort steht in der Karte beim Befund bzw. Vertrag; Vorschläge (Befund beantworten, Vertragsangaben ändern,
   Dokument zuordnen) übernimmt man mit einem Tipp – Claude selbst ändert nichts. Die Antwort lässt sich kopieren,
   teilen oder als Aufgabe in peBs Familienaufgaben anlegen; die Aufgabe merkt sich die Rückfrage (Sprunglink).
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_point_in_time, async_track_state_change_event
from homeassistant.util import dt as dt_util

from . import rueckfragen
from .const import (
    ASSISTENT_DOMAIN,
    ASSISTENT_SENSOR,
    ASSISTENT_START,
    ASSISTENT_STARTEN,
    ASSISTENT_STATUS,
    AUFTRAEGE_AUFHEBEN_TAGE,
    AUFTRAG_LAEUFT_S,
    AUFTRAG_STUNDEN,
    AUFTRAG_UHRZEITEN,
    DOKUMENT_TEXT_ENDE,
    DOKUMENT_TEXT_KOPF,
    DOMAIN,
    MAX_AUFTRAEGE,
    MAX_AUFTRAEGE_JE_ABRUF,
    MAX_AUFTRAEGE_JE_BEZUG,
    MAX_AUFTRAG_VERSUCHE,
    MAX_SOFORT_JE_AUFTRAG,
    RUECKFRAGEN_TAKT_S,
    SIGNAL_NEU,
    SOFORT_FEHLER_PAUSE_S,
    SOFORT_LAEUFT_S,
    SOFORT_MAX_STUNDE,
    SOFORT_NACH_LAUF_S,
    SOFORT_PAUSE_S,
    SOFORT_VORRANG_S,
)
from .nach_start import async_call_later, async_track_time_interval
from .rueckfragen import iso, text, zeit

if TYPE_CHECKING:
    from .koordinator import Uebersicht

_LOGGER = logging.getLogger(__name__)
START_PRUEFEN_S = 60  # nach dem Start von Home Assistant einmal nachsehen, ob etwas offen ist


def _wahr(wert: Any) -> bool:
    return wert is True or str(wert).strip().lower() in ("1", "true", "ja", "yes", "on")


class Rueckfragen:
    """Rückfragen an Claude: gespeichert in ``Uebersicht.daten["auftraege"]``, Start-Stand in ``daten["sofort"]``."""

    def __init__(self, u: Uebersicht) -> None:
        self.u = u
        self.hass: HomeAssistant = u.hass
        self._abmelden: list[Callable[[], None]] = []
        self._pause: Callable[[], None] | None = None
        self._termin: Callable[[], None] | None = None
        self._termin_zeit: dt.datetime | None = None
        self._pruefen_laeuft = False
        self._stopp = False

    @property
    def liste(self) -> list[dict[str, Any]]:
        return self.u.daten["auftraege"]

    @property
    def sofort(self) -> dict[str, Any]:
        return self.u.daten["sofort"]

    # ------------------------------------------------------------ Lebenszyklus

    @callback
    def async_start(self) -> None:
        self._stopp = False
        self._abmelden.append(async_track_time_interval(self.hass, self._takt,
                                                        dt.timedelta(seconds=RUECKFRAGEN_TAKT_S)))
        self._abmelden.append(async_track_state_change_event(self.hass, [ASSISTENT_SENSOR], self._assistent_neu))
        self._abmelden.append(async_call_later(self.hass, START_PRUEFEN_S, self._takt))
        self._termin_planen()

    @callback
    def async_stop(self) -> None:
        self._stopp = True
        for abmelden in self._abmelden:
            abmelden()
        self._abmelden.clear()
        if self._pause is not None:
            self._pause()
            self._pause = None
        if self._termin is not None:
            self._termin()
            self._termin = None
        self._termin_zeit = None

    @callback
    def _geaendert(self, *, stand: bool = True) -> None:
        """Speichern (verzögert) und Karte/Sensoren benachrichtigen; ``stand`` lässt die Karte neu laden."""
        if stand:
            self.u.status["rueckfragen_stand"] = iso(dt_util.now())
        self.u.speicher.async_delay_save(lambda: self.u.daten, 2)
        async_dispatcher_send(self.hass, SIGNAL_NEU)

    def _aufraeumen(self, jetzt: dt.datetime) -> bool:
        vorher = len(self.liste)
        self.u.daten["auftraege"] = rueckfragen.aufraeumen(self.liste, jetzt, je_bezug=MAX_AUFTRAEGE_JE_BEZUG,
                                                           gesamt=MAX_AUFTRAEGE, tage=AUFTRAEGE_AUFHEBEN_TAGE)
        return len(self.liste) != vorher

    async def _takt(self, _jetzt: Any = None) -> None:
        """Alle 5 Minuten: liegengebliebene Rückfragen freigeben, erreichte Zeitpunkte, aufräumen, ggf. starten."""
        if self._stopp:
            return
        jetzt = dt_util.now()
        geaendert = rueckfragen.abgelaufene_freigeben(self.liste, jetzt, AUFTRAG_LAEUFT_S, MAX_AUFTRAG_VERSUCHE)
        geaendert = rueckfragen.termine_erreicht(self.liste, jetzt) or geaendert
        geaendert = self._aufraeumen(jetzt) or geaendert
        if geaendert:
            self._geaendert()
        self._termin_planen()
        await self._sofort_pruefen()

    @callback
    def _assistent_neu(self, event: Event) -> None:
        """Der peBs Assistent hat einen Lauf gemeldet oder den Sofort-Start ein-/ausgeschaltet: offene Rückfragen
        (z. B. während des Laufs gestellt) kurz danach starten."""
        alt, neu = event.data.get("old_state"), event.data.get("new_state")

        def wert(zustand: Any, schluessel: str) -> Any:
            return zustand.attributes.get(schluessel) if zustand is not None else None

        if any(wert(alt, k) != wert(neu, k) for k in ("letzte_auswertung", "sofort_start")):
            self._pause_planen(SOFORT_NACH_LAUF_S)

    @callback
    def _pause_planen(self, sekunden: float) -> None:
        if self._stopp or self._pause is not None:
            return
        self._pause = async_call_later(self.hass, sekunden, self._pause_ende)

    async def _pause_ende(self, _jetzt: Any = None) -> None:
        self._pause = None
        await self._sofort_pruefen()

    @callback
    def _termin_planen(self) -> None:
        """Zum Zeitpunkt der nächsten geplanten Rückfrage (z. B. „heute Abend“) genau dann prüfen."""
        if self._stopp:
            return
        t = rueckfragen.naechster_termin(self.liste, dt_util.now())
        if t == self._termin_zeit and (t is None or self._termin is not None):
            return
        if self._termin is not None:
            self._termin()
            self._termin = None
        self._termin_zeit = t
        if t is not None:
            self._termin = async_track_point_in_time(self.hass, self._termin_erreicht, t)

    async def _termin_erreicht(self, _jetzt: Any = None) -> None:
        self._termin = None
        self._termin_zeit = None
        if rueckfragen.termine_erreicht(self.liste, dt_util.now()):
            self._geaendert()
        self._termin_planen()
        self._pause_planen(5)

    # ------------------------------------------------------------ peBs Assistent

    def _plan(self) -> list[str]:
        """Uhrzeiten der geplanten Läufe aus den Einstellungen des peBs Assistenten."""
        for eintrag in self.hass.config_entries.async_entries(ASSISTENT_DOMAIN):
            plan = rueckfragen.plan_liste((eintrag.options or {}).get("plan"))
            if plan:
                return plan
        return []

    def assistent(self) -> dict[str, Any]:
        """Stand des peBs Assistenten: da, Sofort-Start möglich, nächster geplanter Lauf, letzte Meldung."""
        jetzt = dt_util.now()
        da = self.hass.services.has_service(ASSISTENT_DOMAIN, ASSISTENT_STARTEN) or \
            self.hass.services.has_service(ASSISTENT_DOMAIN, ASSISTENT_START)
        zustand = self.hass.states.get(ASSISTENT_SENSOR)
        attr = dict(zustand.attributes) if zustand is not None else {}
        plan = self._plan()
        lauf = rueckfragen.naechster_lauf(plan, jetzt) if plan else None
        if lauf is None:
            t = zeit(attr.get("naechster_lauf"), jetzt.tzinfo)
            lauf = t if t is not None and t > jetzt else None
        try:
            wartet = int(attr.get("wartet_auf_auswertung") or 0)
        except (TypeError, ValueError):
            wartet = 0
        return {
            "da": da, "aktiv": da and attr.get("sofort_start") is True, "fehler": text(attr.get("sofort_fehler"), 300),
            "letzte_auswertung": str(attr.get("letzte_auswertung") or ""), "wartet": wartet,
            "naechster_lauf": iso(lauf) if lauf else "", "plan": plan,
        }

    async def _sofort_pruefen(self) -> None:
        if self._stopp or self._pruefen_laeuft:
            return
        self._pruefen_laeuft = True
        try:
            await self._sofort_pruefen_jetzt()
        finally:
            self._pruefen_laeuft = False

    async def _sofort_pruefen_jetzt(self) -> None:
        jetzt = dt_util.now()
        if rueckfragen.termine_erreicht(self.liste, jetzt):
            self._geaendert()
        kandidaten = rueckfragen.sofort_kandidaten(self.liste, jetzt, MAX_SOFORT_JE_AUFTRAG)
        if not kandidaten:
            return
        st = self.assistent()
        tz = jetzt.tzinfo
        gefeuert = zeit(self.sofort.get("gefeuert"), tz)
        gemeldet = zeit(st["letzte_auswertung"], tz)
        wartet = st["wartet"]
        if self.hass.services.has_service(ASSISTENT_DOMAIN, ASSISTENT_STARTEN) and \
                self.hass.services.has_service(ASSISTENT_DOMAIN, ASSISTENT_STATUS):
            stand = await self._assistent_status()
            if stand.get("ok"):
                if DOMAIN in (stand.get("wartet") or {}):
                    return  # die Bitte wartet schon beim Assistenten (Sammelpause oder bis der laufende Lauf fertig ist)
                letzter = zeit(stand.get("letzter_start"), tz)
                if stand.get("laeuft") and gefeuert is not None and letzter is not None and letzter >= gefeuert:
                    return  # der Lauf für diese Rückfragen ist unterwegs – nach seiner Meldung wird neu geprüft
                # Sammelpause, Start nach einem laufenden Lauf und Vorrang neuer Dokumente regelt der Assistent selbst
                st["aktiv"] = bool(stand.get("aktiv"))
                gefeuert = gemeldet = None
                wartet = 0
        feuern, grund = rueckfragen.sofort_entscheiden(
            jetzt=jetzt, faellig_seit=[rueckfragen.faellig_seit(a, jetzt) for a in kandidaten], aktiv=st["aktiv"],
            gefeuert=gefeuert, gemeldet=gemeldet, wartet=wartet, fehler_stand=zeit(self.sofort.get("fehler_stand"), tz),
            starts=self.sofort.get("starts") or [], laeuft_s=SOFORT_LAEUFT_S, max_stunde=SOFORT_MAX_STUNDE,
            fehler_pause_s=SOFORT_FEHLER_PAUSE_S, vorrang_s=SOFORT_VORRANG_S)
        if not feuern:
            if grund == "grenze":
                self.sofort.update(fehler=f"Schon {SOFORT_MAX_STUNDE} Sofort-Starts in der letzten Stunde – die "
                                          "Rückfragen kommen beim nächsten Lauf dran.", fehler_stand=iso(jetzt))
                self._geaendert()
            return
        antwort = await self._starten([a["id"] for a in kandidaten])
        starts = rueckfragen.starts_stunde(self.sofort.get("starts"), jetzt)
        if antwort.get("ok") and antwort.get("start") == "aus":
            return  # kein Token im Assistenten – die Rückfragen kommen beim nächsten geplanten Lauf dran
        if antwort.get("ok"):
            starts.append(iso(jetzt))
            self.sofort.update(gefeuert=iso(jetzt), starts=starts, fehler="", fehler_stand="",
                               session_url=text(antwort.get("session_url"), 300))
            for a in kandidaten:
                a["starts"] = int(a.get("starts") or 0) + 1
            _LOGGER.info("Claude-Aufgabe für %s Rückfrage(n) gestartet", len(kandidaten))
        else:
            self.sofort.update(starts=starts, fehler=text(antwort.get("fehler") or "Start fehlgeschlagen.", 300),
                               fehler_stand=iso(jetzt))
            _LOGGER.warning("Sofort-Start der Claude-Aufgabe fehlgeschlagen: %s", self.sofort["fehler"])
        self._geaendert()

    async def _starten(self, ids: list[str]) -> dict[str, Any]:
        """Den peBs Assistenten bitten, die Claude-Aufgabe zu starten (claude_starten; ältere Fassungen: sofort_test).
        Der Token bleibt dort."""
        if self.hass.services.has_service(ASSISTENT_DOMAIN, ASSISTENT_STARTEN):
            dienst, daten = ASSISTENT_STARTEN, {"quelle": DOMAIN, "ids": ids[:12]}
        else:
            dienst, daten = ASSISTENT_START, {}
        try:
            erg = await self.hass.services.async_call(ASSISTENT_DOMAIN, dienst, daten, blocking=True,
                                                      return_response=True)
        except Exception as err:  # noqa: BLE001 – Fehler des Assistenten nur weitergeben
            return {"ok": False, "fehler": f"peBs Assistent: {err}"}
        return erg if isinstance(erg, dict) else {"ok": False, "fehler": "peBs Assistent: keine Antwort."}

    async def _assistent_status(self) -> dict[str, Any]:
        """Stand beim Assistenten (claude_status): Sofort-Start möglich, Lauf unterwegs, wartende Start-Bitten."""
        try:
            erg = await self.hass.services.async_call(ASSISTENT_DOMAIN, ASSISTENT_STATUS, {}, blocking=True,
                                                      return_response=True)
        except Exception:  # noqa: BLE001 – dann wie bisher entscheiden
            return {}
        return erg if isinstance(erg, dict) else {}

    # ------------------------------------------------------------ Karte

    def _finden(self, kennung: Any) -> dict[str, Any] | None:
        k = str(kennung or "").strip()
        return next((a for a in self.liste if a.get("id") == k), None) if k else None

    def hinweis(self, a: dict[str, Any]) -> str:
        """Was mit der neuen Rückfrage passiert – als Meldung in der Karte."""
        jetzt = dt_util.now()
        st = self.assistent()
        bezug = a.get("bezug") or {}
        ort = {"befund": "beim Befund", "vertrag": "beim Vertrag", "dokument": "beim Dokument",
               "wissen": "beim Eintrag im Tab „Wissen“", "frist": "bei der Frist im Tab „Fristen“",
               "steuer": "bei der Aufgabe im Tab „Steuern“"}.get(bezug.get("art"), "hier")
        if bezug.get("art") == "thema":
            ort = f"im Tab „{rueckfragen.THEMEN.get(str(bezug.get('id') or ''), 'Prüfung')}“"
        if not st["da"]:
            return ("Gespeichert. Beantwortet wird die Rückfrage von der Claude-Aufgabe des peBs Assistenten – der ist "
                    "in Home Assistant gerade nicht eingerichtet oder nicht geladen.")
        lauf = zeit(st["naechster_lauf"], jetzt.tzinfo)
        zeitpunkt = zeit(a.get("faellig"), jetzt.tzinfo)
        if a["wann"] != "sofort" and zeitpunkt is not None and st["plan"]:
            lauf = rueckfragen.naechster_lauf(st["plan"], max(zeitpunkt, jetzt)) or lauf
        beim_lauf = f"beim nächsten geplanten Lauf ({rueckfragen.zeit_text(lauf, jetzt)})" if lauf else \
            "beim nächsten geplanten Lauf"
        if a["wann"] == "lauf":
            return f"Claude beantwortet die Frage {beim_lauf} – die Antwort erscheint {ort}."
        if not st["aktiv"]:
            if a["wann"] != "sofort" and zeitpunkt is not None:
                beim_lauf = (f"beim ersten geplanten Lauf ab {rueckfragen.zeit_text(zeitpunkt, jetzt)}"
                             + (f" ({rueckfragen.zeit_text(lauf, jetzt)})" if lauf else ""))
            return f"Ohne Sofort-Start (Token im peBs Assistenten) beantwortet Claude die Frage {beim_lauf}."
        if a["wann"] == "sofort":
            return f"Claude kümmert sich gleich darum – die Antwort erscheint {ort}."
        return f"Geplant für {rueckfragen.zeit_text(zeitpunkt, jetzt)} – die Antwort erscheint {ort}."

    async def async_auftrag(self, daten: dict[str, Any]) -> dict[str, Any]:
        """Karte: Rückfrage stellen (aktion neu) oder eine vorhandene abbrechen, entfernen, als gelesen markieren,
        einen Vorschlag daraus übernehmen oder die daraus angelegte Aufgabe (peBs Familienaufgaben) merken."""
        aktion = str(daten.get("aktion") or "neu").strip().lower()
        jetzt = dt_util.now()
        if aktion == "neu":
            return self._neu(daten, jetzt)
        a = self._finden(daten.get("auftrag"))
        if a is None:
            raise ServiceValidationError("Unbekannte Rückfrage.")
        if aktion == "abbrechen":
            if a.get("status") not in rueckfragen.OFFEN:
                raise ServiceValidationError("Die Rückfrage ist schon erledigt.")
            a.update(status="abgebrochen", beendet=iso(jetzt))
        elif aktion == "entfernen":
            self.u.daten["auftraege"] = [x for x in self.liste if x is not a]
        elif aktion == "gelesen":
            if not a.get("gelesen"):
                a["gelesen"] = iso(jetzt)
                self._geaendert(stand=False)
            return {"ok": True}
        elif aktion == "uebernehmen":
            await self._uebernehmen(a, daten.get("vorschlag"), jetzt)
        elif aktion == "aufgabe":
            fehler = rueckfragen.aufgabe_merken(a, daten.get("aufgabe_id"), daten.get("aufgabe_titel"), jetzt)
            if fehler:
                raise ServiceValidationError(fehler)
            self._geaendert()
            return {"ok": True}
        else:
            raise ServiceValidationError(f"Unbekannte Aktion „{aktion}“.")
        self._geaendert()
        self._termin_planen()
        return {"ok": True}

    def _neu(self, daten: dict[str, Any], jetzt: dt.datetime) -> dict[str, Any]:
        erg = self.u.ergebnis or {}
        bezug = rueckfragen.bezug_aus(daten.get("befund_id"), daten.get("vertrag_id"), daten.get("thema"),
                                      daten.get("dokument"), daten.get("wissen"), daten.get("frist"),
                                      daten.get("steuer"))
        if bezug["art"] == "allgemein":
            bezug["titel"] = "Allgemeine Frage"
        elif bezug["art"] == "thema":
            bezug["titel"] = rueckfragen.bezug_titel(bezug, erg)
        else:
            if not erg.get("vertraege"):
                raise ServiceValidationError("Die Übersicht wird gerade berechnet – bitte gleich noch einmal senden.")
            bezug["titel"] = rueckfragen.bezug_titel(bezug, erg)
            if not bezug["titel"]:
                raise ServiceValidationError({"befund": "Unbekannter Befund.", "vertrag": "Unbekannter Vertrag.",
                                              "dokument": "Unbekanntes Dokument.",
                                              "wissen": "Unbekannter Eintrag im Tab „Wissen“.",
                                              "frist": "Diese Frist gibt es im Tab „Fristen“ nicht (mehr).",
                                              "steuer": "Diese Aufgabe gibt es im Tab „Steuern“ nicht (mehr)."
                                              }[bezug["art"]])
        frage = rueckfragen.mehrzeilig(daten.get("text"), 1000)
        if not frage:
            raise ServiceValidationError("Bitte eine Frage oder einen Auftrag eingeben.")
        wann, zeitpunkt, fehler = rueckfragen.faellig_ab(daten.get("wann"), daten.get("stunden"), jetzt,
                                                        AUFTRAG_UHRZEITEN)
        if fehler:
            raise ServiceValidationError(fehler)
        a: dict[str, Any] = {
            "id": rueckfragen.neue_id(), "bezug": bezug, "text": frage, "wann": wann,
            "faellig": iso(zeitpunkt) if zeitpunkt else "",
            "status": "faellig" if wann in ("sofort", "lauf") else "geplant", "erstellt": iso(jetzt),
            "starts": 0, "versuche": 0,
        }
        self.liste.append(a)
        self._aufraeumen(jetzt)
        self._geaendert()
        self._termin_planen()
        if wann == "sofort":
            self._pause_planen(SOFORT_PAUSE_S)
        return {"ok": True, "auftrag": a["id"], "hinweis": self.hinweis(a)}

    async def _uebernehmen(self, a: dict[str, Any], nr_roh: Any, jetzt: dt.datetime) -> None:
        vorschlaege = a.get("vorschlaege") or []
        try:
            nr = int(nr_roh)
        except (TypeError, ValueError):
            nr = -1
        if not 0 <= nr < len(vorschlaege):
            raise ServiceValidationError("Unbekannter Vorschlag.")
        v = vorschlaege[nr]
        if v.get("uebernommen"):
            raise ServiceValidationError("Der Vorschlag ist schon übernommen.")
        erg = self.u.ergebnis or {}
        if v["art"] == "befund":
            if v["befund"] not in {b["id"] for b in (erg.get("pruefung") or {}).get("befunde") or []}:
                raise ServiceValidationError("Diesen Befund gibt es inzwischen nicht mehr.")
            await self.u.async_beantworten(v["befund"], v["antwort"], v.get("notiz") or None)
        elif v["art"] == "vertrag":
            vertrag = next((x for x in erg.get("vertraege") or [] if x["id"] == v["vertrag"]), None)
            if vertrag is None:
                raise ServiceValidationError("Diesen Vertrag gibt es inzwischen nicht mehr.")
            felder = dict(v.get("felder") or {})
            if felder.get("notiz"):  # eigene Notiz nicht überschreiben – anhängen
                alt = str((vertrag.get("eingabe") or {}).get("notiz") or vertrag.get("notiz") or "").strip()
                if alt and felder["notiz"] not in alt:
                    felder["notiz"] = f"{alt}\n{felder['notiz']}"
            await self.u.async_vertrag_speichern(v["vertrag"], felder)
        elif v["art"] == "dokument":
            await self.u.async_dokument_zuordnen(v["dokument"], v.get("vertrag") or None)
        else:
            raise ServiceValidationError("Unbekannte Art von Vorschlag.")
        v["uebernommen"] = iso(jetzt)
        a["gelesen"] = a.get("gelesen") or iso(jetzt)

    def anzeige(self) -> dict[str, Any]:
        """Alles für die Karte (Teil der Antwort von ``daten``)."""
        return {
            "auftraege": [dict(a) for a in self.liste],
            "assistent": self.assistent(),
            "uhrzeiten": dict(AUFTRAG_UHRZEITEN),
            "stunden": list(AUFTRAG_STUNDEN),
            "sofort": {k: self.sofort.get(k) or "" for k in ("gefeuert", "fehler", "fehler_stand")},
            "zaehler": rueckfragen.zaehler(self.liste),
        }

    # ------------------------------------------------------------ Claude-Aufgabe

    async def async_offene(self, daten: dict[str, Any]) -> dict[str, Any]:
        """Fällige Rückfragen mit Befund, Verträgen (Preisverlauf, Abbuchungen, Dokumente) und früheren Antworten. Die
        abgeholten gelten als „in Arbeit“; ohne Antwort sind sie nach einer Stunde wieder fällig. Mit ``nur_anzahl``
        nur die Zahl – ohne etwas zu verändern."""
        jetzt = dt_util.now()
        faellig = sorted((a for a in self.liste if rueckfragen.ist_faellig(a, jetzt)),
                         key=lambda a: rueckfragen.faellig_seit(a, jetzt))
        if _wahr(daten.get("nur_anzahl")):
            return {"anzahl_offen": len(faellig)}
        try:
            maximal = max(1, min(5, int(daten.get("max") or MAX_AUFTRAEGE_JE_ABRUF)))
        except (TypeError, ValueError):
            maximal = MAX_AUFTRAEGE_JE_ABRUF
        erg = self.u.ergebnis or {}
        antwort: dict[str, Any] = {
            "heute": jetzt.date().isoformat(), "jetzt": iso(jetzt),
            "wochentag": rueckfragen.WOCHENTAGE[jetzt.weekday()], "anzahl_offen": len(faellig),
            "hinweis": rueckfragen.HINWEIS, "zahlungen_pruefen": rueckfragen.ZAHLUNGEN_PRUEFEN, "auftraege": [],
            "fehler": [],
        }
        if not faellig:
            return antwort
        if not erg.get("vertraege"):
            antwort["fehler"].append("Die Übersicht wird gerade neu berechnet – bitte in ein paar Minuten noch einmal "
                                     "holen.")
            return antwort
        antwort["haushalt"] = rueckfragen.haushalt_kontext(erg)
        antwort["befunde"] = rueckfragen.befunde_liste(erg)
        for a in faellig[:maximal]:
            k = rueckfragen.frage_kontext(a, erg, self.liste)
            if (k.get("bezug") or {}).get("art") == "dokument" and (k.get("dokument") or {}).get("titel"):
                await self._dokument_text(k["dokument"])
            antwort["auftraege"].append(k)
            a.update(status="laeuft", gestartet=iso(jetzt), versuche=int(a.get("versuche") or 0) + 1)
        self._geaendert()
        return antwort

    @callback
    def async_antwort_speichern(self, daten: dict[str, Any]) -> dict[str, Any]:
        """Antwort der Claude-Aufgabe auf eine Rückfrage speichern (mit Vorschlägen und Quellen)."""
        a = self._finden(daten.get("auftrag") or daten.get("id"))
        if a is None:
            return {"ok": False, "fehler": "Unbekannte Rückfrage – die Kennung v… aus offene_auftraege nehmen."}
        if a.get("status") == "abgebrochen":
            return {"ok": False, "fehler": "Die Rückfrage wurde inzwischen abgebrochen."}
        erlaubt = rueckfragen.erlaubte(self.u.ergebnis or {}, self.u.daten.get("belege") or {})
        sauber, fehler = rueckfragen.antwort_pruefen(daten, **erlaubt)
        if fehler:
            return {"ok": False, "fehler": " ".join(fehler)}
        a.update(sauber, status="beantwortet", beantwortet=iso(dt_util.now()), gelesen=None, fehler="")
        self._geaendert()
        self._termin_planen()
        return {"ok": True}

    async def _dokument_text(self, dok: dict[str, Any]) -> None:
        """Frage zu einem Dokument: dessen Text gleich mitgeben (wie bei dokument_lesen)."""
        schluessel = dok.get("schluessel") or ""
        if schluessel not in (self.u.daten.get("belege") or {}):
            dok["text_fehler"] = "Text nicht vorhanden."
            return
        try:
            inhalt = await self.u.async_text_holen(schluessel)
        except Exception as err:  # noqa: BLE001 – der Grund geht an die Aufgabe
            dok["text_fehler"] = f"Dokument nicht lesbar: {err}"
            return
        inhalt = rueckfragen.maskieren(str(inhalt or ""))
        dok["text"], dok["text_gekuerzt"] = rueckfragen.text_kuerzen(inhalt, DOKUMENT_TEXT_KOPF, DOKUMENT_TEXT_ENDE)
        dok["zeichen"] = len(inhalt)

    async def async_dokument_lesen(self, daten: dict[str, Any]) -> dict[str, Any]:
        """Text eines Dokuments, das die Integration kennt (Paperless oder Synology Drive) – nur lesen, IBAN und lange
        Nummern unkenntlich."""
        schluessel = text(daten.get("dokument"), 400)
        eintrag = (self.u.daten.get("belege") or {}).get(schluessel)
        if eintrag is None:
            return {"ok": False, "fehler": "Unbekanntes Dokument – den schluessel aus vertraege[].dokumente nehmen "
                                           "(z. B. „paperless:123“ oder „drive:/…“)."}
        try:
            inhalt = await self.u.async_text_holen(schluessel)
        except Exception as err:  # noqa: BLE001 – der Grund geht an die Aufgabe zurück
            return {"ok": False, "fehler": f"Dokument nicht lesbar: {err}"}
        inhalt = rueckfragen.maskieren(str(inhalt or ""))
        kurz, gekuerzt = rueckfragen.text_kuerzen(inhalt, DOKUMENT_TEXT_KOPF, DOKUMENT_TEXT_ENDE)
        meta = eintrag.get("meta") or {}
        return {"ok": True, "dokument": schluessel, "titel": meta.get("titel") or "", "datum": meta.get("datum") or "",
                "quelle": meta.get("quelle") or schluessel.split(":", 1)[0], "zeichen": len(inhalt), "text": kurz,
                "text_gekuerzt": gekuerzt}
