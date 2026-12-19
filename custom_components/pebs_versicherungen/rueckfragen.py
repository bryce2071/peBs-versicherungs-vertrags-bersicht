"""Rückfragen an Claude (ohne Home Assistant): Zeitpunkte, Prüfung der Antworten, Zusammenhang für die Claude-Aufgabe.

Zu jedem Befund der Prüfung, zu einem Vertrag, zu einem Dokument, zu einem Eintrag im Tab „Wissen“, zu einer Frist,
zu einem Thema (Freistellungsaufträge, Dokumente, Wissen, Fristen) oder allgemein lässt sich eine Frage oder ein Auftrag
an Claude stellen –
sofort, in 1–48 Stunden, heute Mittag, heute Abend, morgen früh oder mit dem nächsten geplanten Lauf. Beantwortet
werden sie von der geplanten Claude-Aufgabe des peBs Assistenten (``offene_auftraege`` → ``auftrag_speichern``). Eine
Antwort kann Vorschläge enthalten (Befund beantworten, Vertragsangaben ändern, Dokument zuordnen), die man mit einem
Tipp übernimmt – Claude selbst ändert nichts.
"""

from __future__ import annotations

import datetime as dt
import re
import secrets
from typing import Any

from . import freistellung, wissen

WANN = ("sofort", "stunden", "mittag", "abend", "morgen", "lauf")
OFFEN = ("geplant", "faellig", "laeuft")
FERTIG = ("beantwortet", "abgebrochen", "fehler")
BEFUND_ANTWORTEN = ("gewollt", "geaendert", "notiz")
VERTRAG_STATUS = ("aktiv", "beitragsfrei", "gekuendigt", "beendet", "unklar")
ZAHLWEISEN = ("monatlich", "vierteljährlich", "halbjährlich", "jährlich", "einmalig")
# Felder, die ein Vorschlag an einem Vertrag ändern darf (übernommen über vertrag_speichern)
VORSCHLAG_FELDER = ("status", "ende", "beitrag", "zahlweise", "hauptfaelligkeit", "kuendigung_monate", "notiz")
FELD_TEXT = {"status": "Status", "ende": "Ende", "beitrag": "Beitrag je Zahlung", "zahlweise": "Zahlweise",
             "hauptfaelligkeit": "Hauptfälligkeit", "kuendigung_monate": "Kündigungsfrist (Monate)", "notiz": "Notiz"}
ANTWORT_TEXT = {"gewollt": "Ist so gewollt", "geaendert": "Habe ich geändert", "notiz": "Notiz"}
STATUS_TEXT = {"aktiv": "aktiv", "beitragsfrei": "beitragsfrei", "gekuendigt": "gekündigt", "beendet": "beendet",
               "unklar": "unklar"}
# Themen für Rückfragen ohne Befund oder Vertrag (je ein Tab in der Karte)
THEMEN = {"freistellung": "Freistellungsaufträge", "dokumente": "Dokumente", "wissen": "Wissen", "fristen": "Fristen",
          "steuern": "Steuern"}
# Worauf sich eine Rückfrage beziehen kann (sonst: allgemein)
BEZUG_ARTEN = ("befund", "vertrag", "dokument", "wissen", "frist", "steuer", "thema")
# Arten der Fristen (wie die Legende im Tab „Fristen“)
FRIST_ARTEN = {"kuendigung": "Kündigungsfrist", "sonderkuendigung": "Sonderkündigung", "beitrag": "neuer Beitrag",
               "ablauf": "Ablauf", "steuer": "Steuer", "krypto": "Krypto steuerfrei"}
DOKUMENTE_IM_KONTEXT = 100  # Thema „Dokumente“: so viele Dokumente (die neuesten) kurz mitgeben
VOLLE_VERTRAEGE = 3  # Frage zu einem Dokument: bis zu so vielen Verträgen alles, sonst kurz (z. B. Übersichten)
# Befunde, deren Rückfragen die Auswertung der Freistellungsaufträge mitbekommen
FSA_REGELN = ("fsa_", "steuer_fsa")
WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
HINWEIS = ("Sachliche Auskunft mit Quellen – keine Versicherungs-, Anlage- oder Steuerberatung. Claude ändert nichts "
           "selbst; Änderungen nur als Vorschlag, der in der Karte mit einem Tipp übernommen wird (oder nicht).")
# Bei jeder Rückfrage mit Vertrag: immer auch prüfen, seit wann keine Zahlung mehr kam (Wunsch des Nutzers)
ZAHLUNGEN_PRUEFEN = (
    "Bei jedem Vertrag immer auch prüfen, seit wann keine Zahlung mehr kam: vertraege[].zahlung (letzte, betrag, "
    "bezahlt_bis, faellig, verpasst, urteil, indizien, text) bzw. vertraege[].zahlung in der Übersicht. Fehlt eine "
    "Zahlung oder gab es nie eine, mit kontoauszug_suchen nachsehen (Vertragsnummer, frühere Nummern, Versicherer) "
    "und nach eigenem Ermessen beurteilen, ob der Vertrag abgelaufen ist – dann in der Antwort sagen, seit wann keine "
    "Zahlung mehr kam, und mit Beleg vorschlagen: {\"art\": \"vertrag\", \"felder\": {\"status\": \"beendet\", "
    "\"ende\": \"<bezahlt bis>\"}}. Läuft er unter neuer Nummer weiter, den Nachfolger nennen.")

_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){3,7}(?:[ ]?[A-Z0-9]{1,3})?\b")
_LANGE_ZIFFERN = re.compile(r"(?:\d[ -]?){15,}")
_URL = re.compile(r"^https://[^\s<>\"'`]{3,300}$")
_ZAHLWEISE_ALIAS = {"jaehrlich": "jährlich", "halbjaehrlich": "halbjährlich", "vierteljaehrlich": "vierteljährlich",
                    "quartalsweise": "vierteljährlich", "jahr": "jährlich", "monat": "monatlich"}
_STATUS_ALIAS = {"gekündigt": "gekuendigt", "gekuendigt": "gekuendigt", "beitragsfrei gestellt": "beitragsfrei",
                 "ruhend": "beitragsfrei", "beendet": "beendet", "abgelaufen": "beendet"}


# ---------------------------------------------------------------- Grundbausteine

def text(wert: Any, laenge: int = 200) -> str:
    """Einzeilig, ohne Steuerzeichen, gekürzt."""
    s = re.sub(r"\s+", " ", str(wert if wert is not None else "")).strip()
    return s[:laenge].rstrip()


def mehrzeilig(wert: Any, laenge: int = 1500) -> str:
    """Absätze bleiben, Steuerzeichen und überzählige Leerzeilen fallen weg."""
    s = str(wert if wert is not None else "").replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    return s[:laenge].rstrip()


def maskieren(t: str) -> str:
    """IBAN und lange Ziffernfolgen (Konto-, Kartennummern) unkenntlich machen – Vertragsnummern bleiben."""
    t = _IBAN.sub("[IBAN]", t or "")
    return _LANGE_ZIFFERN.sub("[Nummer]", t)


def neue_id() -> str:
    return "v" + secrets.token_hex(5)


def iso(zeit: dt.datetime) -> str:
    return zeit.isoformat(timespec="seconds")


def zeit(wert: Any, tz: dt.tzinfo | None = None) -> dt.datetime | None:
    """ISO-Zeitpunkt lesen; ohne Zeitzone gilt ``tz``."""
    try:
        t = dt.datetime.fromisoformat(str(wert))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo or tz is None else t.replace(tzinfo=tz)


def datum_sauber(wert: Any) -> str | None:
    """„2026-10-01“ oder „01.10.2026“ → ISO-Datum, sonst None."""
    s = str(wert or "").strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s) or None
    if m:
        j, mo, t = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
        if not m:
            return None
        t, mo, j = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        return dt.date(j, mo, t).isoformat()
    except ValueError:
        return None


def _zahl(wert: Any) -> float | None:
    if isinstance(wert, bool):
        return None
    if isinstance(wert, int | float):
        return float(wert)
    s = str(wert or "").strip().replace("€", "").replace(" ", "")
    if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+,\d{1,2}|-?\d+,\d{1,2}", s):
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _eur(x: float) -> str:
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def _de(iso_datum: str) -> str:
    return f"{iso_datum[8:10]}.{iso_datum[5:7]}.{iso_datum[:4]}" if len(iso_datum) == 10 else iso_datum


# ---------------------------------------------------------------- Zeitpunkte

def plan_liste(x: Any) -> list[str] | None:
    """Uhrzeiten der planmäßigen Läufe aus „06:33, 19:33“ – sortiert, ohne Doppelte; ungültig → None."""
    teile = x if isinstance(x, list) else re.split(r"[\s,;]+", str(x or "").strip())
    aus: list[str] = []
    for teil in teile:
        s = str(teil or "").strip()
        if not s:
            continue
        m = re.match(r"^(\d{1,2})[:.](\d{2})$", s)
        if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
            return None
        z = f"{int(m.group(1)):02d}:{m.group(2)}"
        if z not in aus:
            aus.append(z)
    return sorted(aus)


def naechster_lauf(plan: Any, jetzt: dt.datetime) -> dt.datetime | None:
    """Nächster geplanter Lauf aus den Uhrzeiten in der Zeitzone von ``jetzt``."""
    zeiten = plan_liste(plan) or []
    for tage in (0, 1):
        tag = jetzt.date() + dt.timedelta(days=tage)
        for z in zeiten:
            stunde, minute = (int(x) for x in z.split(":"))
            t = dt.datetime(tag.year, tag.month, tag.day, stunde, minute, tzinfo=jetzt.tzinfo)
            if t > jetzt:
                return t
    return None


def faellig_ab(wann: Any, stunden: Any, jetzt: dt.datetime, uhrzeiten: dict[str, str]
               ) -> tuple[str, dt.datetime | None, str]:
    """Zeitpunkt einer Rückfrage: (wann, fällig ab, Fehler). sofort → jetzt; stunden → in n Stunden (1–48);
    mittag/abend → heute zur Uhrzeit (Fehler, wenn vorbei); morgen → der nächste Morgen; lauf → None (mit dem nächsten
    geplanten Lauf, ohne eigenen Start)."""
    w = str(wann or "sofort").strip().lower()
    if w not in WANN:
        return w, None, f"Unbekannter Zeitpunkt „{w}“."
    if w == "sofort":
        return w, jetzt, ""
    if w == "lauf":
        return w, None, ""
    if w == "stunden":
        n = _zahl(stunden)
        if n is None or not 0 < n <= 48:
            return w, None, "Bitte 1 bis 48 Stunden angeben."
        return w, jetzt + dt.timedelta(hours=n), ""
    stunde, minute = (int(x) for x in uhrzeiten[w].split(":"))
    tag = jetzt.date()
    t = dt.datetime(tag.year, tag.month, tag.day, stunde, minute, tzinfo=jetzt.tzinfo)
    if w == "morgen":
        return w, t if t > jetzt else t + dt.timedelta(days=1), ""
    if t <= jetzt:
        return w, None, (f"Heute {'Mittag' if w == 'mittag' else 'Abend'} ist schon vorbei – bitte einen anderen "
                         "Zeitpunkt wählen.")
    return w, t, ""


def zeit_text(t: dt.datetime | None, jetzt: dt.datetime) -> str:
    """„heute 19:33“, „morgen 07:00“ oder „09.12. 07:00“."""
    if t is None:
        return ""
    if t.tzinfo and jetzt.tzinfo:
        t = t.astimezone(jetzt.tzinfo)
    tage = (t.date() - jetzt.date()).days
    tag = "heute" if tage == 0 else "morgen" if tage == 1 else f"{t:%d.%m.}"
    return f"{tag} {t:%H:%M}"


def starts_stunde(starts: Any, jetzt: dt.datetime) -> list[str]:
    """Startzeitpunkte der letzten Stunde (ISO), älteste zuerst."""
    grenze = jetzt - dt.timedelta(hours=1)
    aus = []
    for s in starts or []:
        t = zeit(s, jetzt.tzinfo)
        if t is not None and t > grenze:
            aus.append(iso(t))
    return sorted(aus)


# ---------------------------------------------------------------- Rückfragen: Bezug, Zustand, Aufräumen

def bezug_aus(befund_id: Any, vertrag_id: Any, thema: Any = None, dokument: Any = None,
              wissen_id: Any = None, frist_id: Any = None, steuer_id: Any = None) -> dict[str, str]:
    """Worauf sich eine Rückfrage bezieht: Befund, Vertrag, Dokument (Schlüssel wie „paperless:123“), Eintrag im Tab
    „Wissen“, Frist (Kennung aus dem Tab „Fristen“), Aufgabe für die Steuererklärung (ihr Titel „was“ aus dem Tab
    „Steuern“), Thema (Freistellungsaufträge, Dokumente, Wissen, Fristen, Steuern) oder allgemein."""
    b, v, t = text(befund_id, 200), text(vertrag_id, 120), text(thema, 40)
    d, w, f = text(dokument, 400), text(wissen_id, 60), text(frist_id, 200)
    s = text(steuer_id, 200)
    if b:
        return {"art": "befund", "id": b}
    if v:
        return {"art": "vertrag", "id": v}
    if d:
        return {"art": "dokument", "id": d}
    if w:
        return {"art": "wissen", "id": w}
    if f:
        return {"art": "frist", "id": f}
    if s:
        return {"art": "steuer", "id": s}
    if t in THEMEN:
        return {"art": "thema", "id": t}
    return {"art": "allgemein", "id": ""}


def bezug_schluessel(bezug: dict[str, Any] | None) -> str:
    bezug = bezug or {}
    if bezug.get("art") not in BEZUG_ARTEN:
        return "allgemein"
    return f"{bezug['art']}:{bezug.get('id') or ''}"


def ist_faellig(a: dict[str, Any], jetzt: dt.datetime) -> bool:
    """Für die Claude-Aufgabe fällig: sofort, „mit dem nächsten Lauf“ oder der geplante Zeitpunkt ist erreicht."""
    if a.get("status") == "faellig":
        return True
    t = zeit(a.get("faellig"), jetzt.tzinfo)
    return a.get("status") == "geplant" and t is not None and t <= jetzt


def faellig_seit(a: dict[str, Any], jetzt: dt.datetime) -> dt.datetime:
    return zeit(a.get("faellig"), jetzt.tzinfo) or zeit(a.get("erstellt"), jetzt.tzinfo) or jetzt


def sofort_kandidaten(auftraege: list[dict[str, Any]], jetzt: dt.datetime, max_starts: int) -> list[dict[str, Any]]:
    """Fällige Rückfragen, für die Home Assistant die Aufgabe selbst startet („mit dem nächsten Lauf“ wartet)."""
    return [a for a in auftraege if a.get("wann") != "lauf" and ist_faellig(a, jetzt)
            and int(a.get("starts") or 0) < max_starts]


def termine_erreicht(auftraege: list[dict[str, Any]], jetzt: dt.datetime) -> bool:
    """Geplante Rückfragen, deren Zeitpunkt erreicht ist, als fällig markieren. True, wenn sich etwas geändert hat."""
    geaendert = False
    for a in auftraege:
        if a.get("status") == "geplant" and ist_faellig(a, jetzt):
            a["status"] = "faellig"
            geaendert = True
    return geaendert


def naechster_termin(auftraege: list[dict[str, Any]], jetzt: dt.datetime) -> dt.datetime | None:
    """Frühester künftiger Zeitpunkt einer geplanten Rückfrage."""
    zeiten = [t for a in auftraege if a.get("status") == "geplant"
              and (t := zeit(a.get("faellig"), jetzt.tzinfo)) is not None and t > jetzt]
    return min(zeiten, default=None)


def abgelaufene_freigeben(auftraege: list[dict[str, Any]], jetzt: dt.datetime, laeuft_s: float,
                          max_versuche: int) -> bool:
    """Abgeholte Rückfragen ohne Antwort wieder freigeben – nach ``max_versuche`` Abholungen gelten sie als
    gescheitert."""
    geaendert = False
    for a in auftraege:
        if a.get("status") != "laeuft":
            continue
        gestartet = zeit(a.get("gestartet"), jetzt.tzinfo)
        if gestartet is not None and (jetzt - gestartet).total_seconds() <= laeuft_s:
            continue
        if int(a.get("versuche") or 0) >= max_versuche:
            a.update(status="fehler", fehler="Claude hat die Rückfrage nicht beantwortet – bitte noch einmal stellen.",
                     beendet=iso(jetzt))
        else:
            a["status"] = "faellig"
        geaendert = True
    return geaendert


def aufraeumen(auftraege: list[dict[str, Any]], jetzt: dt.datetime, *, je_bezug: int, gesamt: int,
               tage: int) -> list[dict[str, Any]]:
    """Alte, erledigte Rückfragen entfernen: höchstens ``je_bezug`` je Befund/Vertrag, ``gesamt`` insgesamt; gelesene
    Antworten nach ``tage`` Tagen. Offene Rückfragen bleiben immer."""
    grenze = jetzt - dt.timedelta(days=tage)
    behalten = []
    for a in auftraege:
        ende = zeit(a.get("beantwortet") or a.get("beendet") or a.get("erstellt"), jetzt.tzinfo)
        if a.get("status") in FERTIG and (a.get("gelesen") or a.get("status") != "beantwortet") and ende and \
                ende < grenze:
            continue
        behalten.append(a)
    zaehler: dict[str, int] = {}
    aus: list[dict[str, Any]] = []
    for a in reversed(behalten):  # die neuesten zuerst zählen
        k = bezug_schluessel(a.get("bezug"))
        zaehler[k] = zaehler.get(k, 0) + 1
        if a.get("status") in FERTIG and (zaehler[k] > je_bezug or len(aus) >= gesamt):
            continue
        aus.append(a)
    return list(reversed(aus))


_AUFGABE_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
MAX_AUFGABEN_JE_AUFTRAG = 5


def aufgabe_merken(a: dict[str, Any], kennung: Any, titel: Any, jetzt: dt.datetime) -> str:
    """Aufgabe aus peBs Familienaufgaben merken, die aus der Antwort angelegt wurde – die Karte zeigt dann den
    Sprunglink. Dieselbe Aufgabe nur einmal (Titel wird aktualisiert), höchstens die letzten fünf. Fehlertext oder ""."""
    k = str(kennung or "").strip()
    if not _AUFGABE_ID.match(k):
        return "Unbekannte Aufgabe."
    if a.get("status") != "beantwortet":
        return "Die Rückfrage ist noch nicht beantwortet."
    liste = [x for x in a.get("aufgaben") or [] if isinstance(x, dict) and x.get("id") != k]
    liste.append({"id": k, "titel": text(titel, 120) or "Aufgabe", "zeit": iso(jetzt)})
    a["aufgaben"] = liste[-MAX_AUFGABEN_JE_AUFTRAG:]
    return ""


def zaehler(auftraege: list[dict[str, Any]]) -> dict[str, int]:
    return {"offen": sum(1 for a in auftraege if a.get("status") in OFFEN),
            "neu": sum(1 for a in auftraege if a.get("status") == "beantwortet" and not a.get("gelesen"))}


def sofort_entscheiden(*, jetzt: dt.datetime, faellig_seit: list[dt.datetime], aktiv: bool,
                       gefeuert: dt.datetime | None, gemeldet: dt.datetime | None, wartet: int,
                       fehler_stand: dt.datetime | None, starts: list[str], laeuft_s: float, max_stunde: int,
                       fehler_pause_s: float, vorrang_s: float) -> tuple[bool, str]:
    """Soll Home Assistant die Claude-Aufgabe jetzt starten? (ja/nein, Grund).

    - ohne_token: der peBs Assistent kann die Aufgabe nicht sofort starten → nächster geplanter Lauf
    - laeuft: ein von hier gestarteter Lauf hat sich noch nicht gemeldet (nach seiner Meldung wird neu geprüft)
    - assistent: der Assistent startet gerade selbst einen Lauf für neue Dokumente – der beantwortet die Rückfragen mit
    - fehler: der letzte Start ist fehlgeschlagen (Pause)
    - grenze: zu viele Starts in der letzten Stunde
    """
    if not faellig_seit:
        return False, ""
    if not aktiv:
        return False, "ohne_token"
    if gefeuert is not None and (gemeldet is None or gemeldet < gefeuert) and \
            (jetzt - gefeuert).total_seconds() < laeuft_s:
        return False, "laeuft"
    if wartet > 0 and (jetzt - min(faellig_seit)).total_seconds() < vorrang_s:
        return False, "assistent"
    if fehler_stand is not None and (jetzt - fehler_stand).total_seconds() < fehler_pause_s:
        return False, "fehler"
    if len(starts_stunde(starts, jetzt)) >= max_stunde:
        return False, "grenze"
    return True, ""


# ---------------------------------------------------------------- Antwort der Claude-Aufgabe prüfen

def vertrag_felder_pruefen(roh: Any) -> tuple[dict[str, Any], list[str]]:
    """Felder eines Vertrags-Vorschlags: nur erlaubte Felder mit gültigen Werten."""
    if not isinstance(roh, dict):
        return {}, ["felder muss ein Objekt sein, z. B. {\"status\": \"beendet\"}."]
    felder: dict[str, Any] = {}
    fehler: list[str] = []
    for k, w in roh.items():
        if k not in VORSCHLAG_FELDER:
            fehler.append(f"Feld „{k}“ ist nicht erlaubt – erlaubt: {', '.join(VORSCHLAG_FELDER)}.")
        elif k == "status":
            s = str(w or "").strip().lower()
            s = _STATUS_ALIAS.get(s, s)
            if s in VERTRAG_STATUS:
                felder[k] = s
            else:
                fehler.append(f"status „{w}“ – erlaubt: {', '.join(VERTRAG_STATUS)}.")
        elif k == "ende":
            d = datum_sauber(w)
            if d:
                felder[k] = d
            else:
                fehler.append(f"ende „{w}“ – als Datum JJJJ-MM-TT angeben.")
        elif k == "beitrag":
            n = _zahl(w)
            if n is not None and 0 <= n <= 100000:
                felder[k] = round(n, 2)
            else:
                fehler.append(f"beitrag „{w}“ – eine Zahl zwischen 0 und 100000 (Beitrag je Zahlung).")
        elif k == "zahlweise":
            z = str(w or "").strip().lower()
            z = _ZAHLWEISE_ALIAS.get(z, z)
            if z in ZAHLWEISEN:
                felder[k] = z
            else:
                fehler.append(f"zahlweise „{w}“ – erlaubt: {', '.join(ZAHLWEISEN)}.")
        elif k == "hauptfaelligkeit":
            s = str(w or "").strip()
            m = re.fullmatch(r"(\d{2})-(\d{2})", s) or re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.?", s)
            mm_tt = None
            if m:
                a, b = (int(m.group(1)), int(m.group(2))) if "-" in s else (int(m.group(2)), int(m.group(1)))
                try:
                    dt.date(2024, a, b)
                    mm_tt = f"{a:02d}-{b:02d}"
                except ValueError:
                    mm_tt = None
            if mm_tt:
                felder[k] = mm_tt
            else:
                fehler.append(f"hauptfaelligkeit „{w}“ – als MM-TT angeben, z. B. 10-01 für den 1. Oktober.")
        elif k == "kuendigung_monate":
            n = _zahl(w)
            if n is not None and n == int(n) and 0 <= n <= 24:
                felder[k] = int(n)
            else:
                fehler.append(f"kuendigung_monate „{w}“ – ganze Zahl von 0 bis 24.")
        elif k == "notiz":
            t = maskieren(text(w, 500))
            if t:
                felder[k] = t
    return felder, fehler


def _wert_text(k: str, w: Any) -> str:
    if k == "status":
        return STATUS_TEXT.get(w, str(w))
    if k == "ende":
        return _de(str(w))
    if k == "beitrag":
        return _eur(float(w))
    if k == "hauptfaelligkeit":
        return f"{str(w)[3:5]}.{str(w)[:2]}."
    return str(w)


def vorschlag_text(v: dict[str, Any], *, befunde: dict[str, str], vertraege: dict[str, str],
                   dokumente: dict[str, str]) -> str:
    """Lesbarer Text eines Vorschlags für die Karte."""
    notiz = f" – {v['notiz']}" if v.get("notiz") and v.get("art") != "vertrag" else ""
    if v["art"] == "befund":
        return f"Befund „{befunde.get(v['befund'], v['befund'])}“: {ANTWORT_TEXT[v['antwort']]}{notiz}"
    if v["art"] == "vertrag":
        aenderungen = ", ".join(f"{FELD_TEXT[k]} → {_wert_text(k, w)}" for k, w in v["felder"].items()
                                if k != "notiz")
        teile = [aenderungen] if aenderungen else []
        if v["felder"].get("notiz"):
            teile.append(f"Notiz: {v['felder']['notiz']}")
        grund = f" ({v['notiz']})" if v.get("notiz") else ""
        return f"Vertrag „{vertraege.get(v['vertrag'], v['vertrag'])}“: {'; '.join(teile)}{grund}"
    titel = dokumente.get(v["dokument"], v["dokument"])
    if v["vertrag"] == "ignorieren":
        return f"Dokument „{titel}“ ignorieren{notiz}"
    return f"Dokument „{titel}“ dem Vertrag „{vertraege.get(v['vertrag'], v['vertrag'])}“ zuordnen{notiz}"


def antwort_pruefen(roh: Any, *, befunde: dict[str, str], vertraege: dict[str, str],
                    dokumente: dict[str, str]) -> tuple[dict[str, Any], list[str]]:
    """Antwort der Claude-Aufgabe prüfen. befunde/vertraege/dokumente: Kennung → Titel der vorhandenen."""
    roh = roh if isinstance(roh, dict) else {}
    fehler: list[str] = []
    antwort = maskieren(mehrzeilig(roh.get("antwort"), 4000))
    if not antwort:
        fehler.append("antwort fehlt.")
    liste = roh.get("vorschlaege")
    if liste not in (None, "") and not isinstance(liste, list):
        fehler.append("vorschlaege muss eine Liste sein.")
    vorschlaege: list[dict[str, Any]] = []
    for i, v in enumerate((liste if isinstance(liste, list) else [])[:5]):
        wo = f"vorschlaege[{i}]"
        if not isinstance(v, dict):
            fehler.append(f"{wo}: Objekt erwartet.")
            continue
        art = str(v.get("art") or "").strip().lower()
        notiz = maskieren(text(v.get("notiz"), 300))
        if art == "befund":
            bid = text(v.get("befund"), 200)
            antw = str(v.get("antwort") or "").strip().lower()
            if bid not in befunde:
                fehler.append(f"{wo}: unbekannter Befund „{bid}“ – nur Kennungen aus befunde nehmen.")
            elif antw not in BEFUND_ANTWORTEN:
                fehler.append(f"{wo}: antwort „{antw}“ – erlaubt: {', '.join(BEFUND_ANTWORTEN)}.")
            elif antw == "notiz" and not notiz:
                fehler.append(f"{wo}: bei antwort „notiz“ fehlt der Text in notiz.")
            else:
                vorschlaege.append({"art": "befund", "befund": bid, "antwort": antw, "notiz": notiz})
        elif art == "vertrag":
            vid = text(v.get("vertrag"), 120)
            felder, f_fehler = vertrag_felder_pruefen(v.get("felder"))
            if vid not in vertraege:
                fehler.append(f"{wo}: unbekannter Vertrag „{vid}“ – nur Kennungen aus vertraege bzw. uebersicht "
                              "nehmen.")
            elif f_fehler:
                fehler.extend(f"{wo}: {x}" for x in f_fehler)
            elif not felder:
                fehler.append(f"{wo}: felder ist leer – was soll sich am Vertrag ändern?")
            else:
                vorschlaege.append({"art": "vertrag", "vertrag": vid, "felder": felder, "notiz": notiz})
        elif art == "dokument":
            dk = text(v.get("dokument"), 400)
            ziel = text(v.get("vertrag"), 120)
            if dk not in dokumente:
                fehler.append(f"{wo}: unbekanntes Dokument „{dk}“ – den schluessel aus den Dokumenten nehmen.")
            elif ziel != "ignorieren" and ziel not in vertraege:
                fehler.append(f"{wo}: vertrag „{ziel}“ – eine Vertragskennung oder „ignorieren“.")
            else:
                vorschlaege.append({"art": "dokument", "dokument": dk, "vertrag": ziel, "notiz": notiz})
        else:
            fehler.append(f"{wo}: art muss befund, vertrag oder dokument sein.")
    for v in vorschlaege:
        v["text"] = vorschlag_text(v, befunde=befunde, vertraege=vertraege, dokumente=dokumente)
        v["uebernommen"] = None
    quellen: list[dict[str, Any]] = []
    for q in (roh.get("quellen") if isinstance(roh.get("quellen"), list) else [])[:10]:
        if not isinstance(q, dict):
            continue
        titel = text(q.get("titel"), 120)
        url = str(q.get("url") or "").strip()
        if url:
            if _URL.match(url):
                quellen.append({"titel": titel or url[:120], "url": url})
        elif q.get("dokument"):
            dk = text(q.get("dokument"), 400)
            if dk in dokumente:
                quellen.append({"titel": titel or dokumente[dk], "dokument": dk})
        elif q.get("paperless_id") not in (None, ""):
            nr = _zahl(q.get("paperless_id"))
            if nr is not None and nr == int(nr) and nr > 0:
                quellen.append({"titel": titel or f"Paperless #{int(nr)}", "paperless_id": int(nr)})
    return {"antwort": antwort, "vorschlaege": vorschlaege, "quellen": quellen}, fehler


# ---------------------------------------------------------------- Zusammenhang für die Claude-Aufgabe

_VERTRAG_FELDER = (
    "id", "name", "versicherer", "vermittler", "produkt", "nummer", "sparten", "kategorie", "art", "status",
    "personen_namen", "objekt", "beitrag", "zahlweise", "jahresbeitrag", "beitrag_stand", "kuenftig", "teile",
    "teile_alt", "bausteine", "umfang", "sb", "summe", "wohnflaeche", "werte", "fonds", "arbeitgeber", "beginn",
    "ablauf", "ende", "hauptfaelligkeit", "naechste_faelligkeit", "kuendigen_bis", "kuendigung_monate",
    "mindestlaufzeit", "sonderkuendigung", "ratenzuschlag", "bank", "zins", "guthaben", "notiz", "vorgaenger",
    "nachfolger", "vermutlich_zu", "abbuchung_hinweis", "hinweis_status", "zuletzt_gesehen", "zahlung",
)
_KURZ_FELDER = ("id", "name", "versicherer", "nummer", "kategorie", "status", "beitrag", "zahlweise", "jahresbeitrag",
                "personen_namen", "objekt", "beginn", "ablauf", "ende", "naechste_faelligkeit", "kuendigen_bis")
_BEFUND_FELDER = ("id", "regel", "titel", "text", "tipp", "schwere", "ersparnis", "ersparnis_art", "mehrkosten",
                  "frist", "erstmals", "vertraege", "quellen", "antwort", "offen")


def _leer(w: Any) -> bool:
    return w is None or w == "" or w == [] or w == {}


def vertrag_kontext(v: dict[str, Any]) -> dict[str, Any]:
    """Alles Wichtige zu einem Vertrag (Preisverlauf, Abbuchungen, Dokumente mit Schlüssel zum Nachlesen)."""
    k = {f: v[f] for f in _VERTRAG_FELDER if not _leer(v.get(f))}
    k["sparten_namen"] = [wissen.sparte_name(s) for s in v.get("sparten") or []]
    # versicherte Personen mit Alter (Beiträge für Zahn, Kranken, Unfall hängen davon ab) – ohne Geburtsdatum
    if v.get("versicherte"):
        k["versicherte_personen"] = [{f: p[f] for f in ("name", "alter", "tarife") if not _leer(p.get(f))}
                                     for p in v["versicherte"]]
    if (v.get("versicherungsnehmer") or {}).get("name"):
        k["versicherungsnehmer"] = v["versicherungsnehmer"]["name"]
    if (v.get("bewertung") or {}).get("text"):
        k["bewertung"] = v["bewertung"]["text"]
    if v.get("verlauf"):
        k["verlauf"] = [{f: p.get(f) for f in ("datum", "jahresbeitrag", "beitrag", "zahlweise", "art", "dokument",
                                               "bestaetigt_bis") if not _leer(p.get(f))} for p in v["verlauf"][-12:]]
    if v.get("aenderungen"):
        k["aenderungen"] = [{f: a.get(f) for f in ("von", "bis", "alt", "neu", "prozent", "prozent_pa", "kuenftig")}
                            for a in v["aenderungen"][-6:]]
    if v.get("abbuchungen"):
        k["abbuchungen"] = list(v["abbuchungen"][-24:])
        k["abbuchungen_anzahl"] = len(v["abbuchungen"])
    if v.get("dokumente"):
        k["dokumente"] = [{f: d.get(f) for f in ("schluessel", "titel", "datum", "art") if not _leer(d.get(f))}
                          for d in v["dokumente"][-15:]]
    if v.get("eingabe"):
        k["eigene_angaben"] = dict(v["eingabe"])
    return k


def vertrag_kurz(v: dict[str, Any]) -> dict[str, Any]:
    k = {f: v[f] for f in _KURZ_FELDER if not _leer(v.get(f))}
    k["sparten"] = [wissen.sparte_name(s) for s in v.get("sparten") or []]
    z = v.get("zahlung") or {}
    if z.get("kurz"):
        k["zahlung"] = f"{z['kurz']} ({z.get('urteil')})"
    if v.get("befunde"):
        k["befunde"] = list(v["befunde"])
    return k


def befund_kontext(b: dict[str, Any]) -> dict[str, Any]:
    return {f: b[f] for f in _BEFUND_FELDER if not _leer(b.get(f))}


def haushalt_kontext(ergebnis: dict[str, Any]) -> dict[str, Any]:
    namen = {p["id"]: p["name"] for p in ergebnis.get("personen") or []}
    h = dict(ergebnis.get("haushalt") or {})
    if h.get("verdiener"):
        h["verdiener"] = [namen.get(p, str(p).split(".")[-1]) for p in h["verdiener"]]
    return {"personen": list(namen.values()), **h}


def befunde_liste(ergebnis: dict[str, Any]) -> list[dict[str, Any]]:
    """Kennung, Titel und Stand aller Befunde – für Vorschläge („Befund beantworten“) zu jeder Rückfrage."""
    return [{"id": b["id"], "titel": b.get("titel"), "schwere": b.get("schwere"), "offen": bool(b.get("offen")),
             "vertraege": list(b.get("vertraege") or [])}
            for b in (ergebnis.get("pruefung") or {}).get("befunde") or []]


def uebersicht_kontext(ergebnis: dict[str, Any]) -> dict[str, Any]:
    """Für allgemeine Rückfragen: alle Verträge kurz, offene Befunde, Dokumente ohne Vertrag, Summen."""
    pr = ergebnis.get("pruefung") or {}
    summen = (ergebnis.get("diagramme") or {}).get("summen") or {}
    return {
        "vertraege": [vertrag_kurz(v) for v in ergebnis.get("vertraege") or [] if not v.get("ausgeblendet")],
        "befunde_offen": [befund_kontext(b) for b in pr.get("befunde") or [] if b.get("offen")],
        "sparpotenzial": pr.get("sparpotenzial"),
        "jahresbeitraege": summen.get("jahresbeitraege"),
        "dokumente_ohne_vertrag": [{f: d.get(f) for f in ("schluessel", "titel", "datum", "art", "versicherer")
                                    if not _leer(d.get(f))}
                                   for d in ergebnis.get("dokumente") or []
                                   if not d.get("vertraege") and not d.get("ignoriert")][:30],
    }


def dokument_finden(ergebnis: dict[str, Any], schluessel: Any) -> dict[str, Any] | None:
    return next((d for d in ergebnis.get("dokumente") or [] if d.get("schluessel") == schluessel), None)


def dokument_kontext(d: dict[str, Any], ergebnis: dict[str, Any]) -> dict[str, Any]:
    """Ein Dokument kurz: Schlüssel (für dokument_lesen), Titel, Datum, Art, Versicherer, Quelle, Verträge."""
    namen = {v["id"]: v.get("name") for v in ergebnis.get("vertraege") or []}
    k = {f: d[f] for f in ("schluessel", "titel", "datum", "art", "versicherer", "quelle") if not _leer(d.get(f))}
    if d.get("vertraege"):
        k["vertraege"] = [namen.get(x) or x for x in d["vertraege"]]
    if d.get("ignoriert"):
        k["ignoriert"] = True
    return k


def wissen_eintrag(ergebnis: dict[str, Any], kennung: Any) -> dict[str, Any] | None:
    return next((w for w in ergebnis.get("anlage_wissen") or [] if w.get("id") == kennung), None)


def wissen_kontext(w: dict[str, Any], ergebnis: dict[str, Any]) -> dict[str, Any]:
    """Ein Eintrag aus dem Tab „Wissen“ mit seiner Quelle."""
    k = {f: w[f] for f in ("id", "titel", "risiko", "verfuegbar", "text") if not _leer(w.get(f))}
    q = (ergebnis.get("quellen") or {}).get(w.get("q")) if w.get("q") else None
    if q:
        k["quellen"] = [{f: q[f] for f in ("name", "url") if not _leer(q.get(f))}]
    return k


def fristen_liste(ergebnis: dict[str, Any]) -> list[dict[str, Any]]:
    return list((ergebnis.get("diagramme") or {}).get("fristen") or [])


def frist_finden(ergebnis: dict[str, Any], kennung: Any) -> dict[str, Any] | None:
    return next((f for f in fristen_liste(ergebnis) if f.get("id") == kennung), None)


def frist_kontext(f: dict[str, Any], ergebnis: dict[str, Any]) -> dict[str, Any]:
    """Eine Frist aus dem Tab „Fristen“: Datum, Art, Titel, Text und der Vertrag (Name)."""
    k = {x: f[x] for x in ("id", "datum", "titel", "text") if not _leer(f.get(x))}
    k["art"] = FRIST_ARTEN.get(f.get("art"), f.get("art"))
    if f.get("wichtig"):
        k["wichtig"] = True
    if f.get("vertrag"):
        v = next((v for v in ergebnis.get("vertraege") or [] if v["id"] == f["vertrag"]), None)
        k["vertrag"] = (v or {}).get("name") or f["vertrag"]
    return k


def steuer_finden(ergebnis: dict[str, Any], kennung: Any) -> dict[str, Any] | None:
    """Eine Aufgabe für die Steuererklärung aus dem Tab „Steuern“ – Kennung ist ihr Titel („was“)."""
    k = str(kennung or "")
    return next((a for a in (ergebnis.get("steuern") or {}).get("aufgaben") or [] if a.get("was") == k), None) if k else None


def steuer_kontext(a: dict[str, Any]) -> dict[str, Any]:
    """Eine Aufgabe für die Steuererklärung: was, wo, wann, warum, Betrag und Positionen."""
    return {x: a[x] for x in ("was", "wo", "wann", "warum", "betrag", "positionen") if not _leer(a.get(x))}


def steuern_kurz(ergebnis: dict[str, Any]) -> dict[str, Any]:
    """Für Fristen zur Steuer: Jahr, Veranlagung und was in die Steuererklärung gehört (wie im Tab „Steuern“)."""
    st = ergebnis.get("steuern") or {}
    return {
        "jahr": st.get("jahr"), "veranlagung": st.get("veranlagung"),
        "aufgaben": [{x: a[x] for x in ("was", "wo", "wann", "warum", "betrag") if not _leer(a.get(x))}
                     for a in (st.get("aufgaben") or [])[:15]],
        "fristen": [{x: f.get(x) for x in ("datum", "titel")} for f in st.get("fristen") or []],
    }


def bezug_titel(bezug: dict[str, Any], ergebnis: dict[str, Any]) -> str:
    """Titel zur Anzeige (Befund- bzw. Vertragsname); bleibt gespeichert, falls der Befund später wegfällt."""
    if bezug.get("art") == "befund":
        b = next((b for b in (ergebnis.get("pruefung") or {}).get("befunde") or [] if b["id"] == bezug.get("id")),
                 None)
        return text((b or {}).get("titel"), 160)
    if bezug.get("art") == "vertrag":
        v = next((v for v in ergebnis.get("vertraege") or [] if v["id"] == bezug.get("id")), None)
        return text((v or {}).get("name"), 160)
    if bezug.get("art") == "dokument":
        return text((dokument_finden(ergebnis, bezug.get("id")) or {}).get("titel"), 160)
    if bezug.get("art") == "wissen":
        return text((wissen_eintrag(ergebnis, bezug.get("id")) or {}).get("titel"), 160)
    if bezug.get("art") == "frist":
        f = frist_finden(ergebnis, bezug.get("id"))
        return text(f"{f['titel']} ({_de(f['datum'])})", 160) if f else ""
    if bezug.get("art") == "steuer":
        a = steuer_finden(ergebnis, bezug.get("id"))
        return text(f"Steuererklärung: {a['was']}", 160) if a else ""
    if bezug.get("art") == "thema":
        return THEMEN.get(str(bezug.get("id") or ""), "")
    return "Allgemeine Frage"


def frage_kontext(a: dict[str, Any], ergebnis: dict[str, Any], auftraege: list[dict[str, Any]]) -> dict[str, Any]:
    """Eine fällige Rückfrage mit allem, was die Claude-Aufgabe zum Beantworten braucht."""
    bezug = a.get("bezug") or {"art": "allgemein", "id": ""}
    befunde = {b["id"]: b for b in (ergebnis.get("pruefung") or {}).get("befunde") or []}
    vertraege = {v["id"]: v for v in ergebnis.get("vertraege") or []}
    k: dict[str, Any] = {"auftrag": a["id"], "frage": a.get("text") or "", "erstellt": a.get("erstellt"),
                         "bezug": {"art": bezug.get("art"), "id": bezug.get("id") or "",
                                   "titel": bezug.get("titel") or ""}}
    vids: list[str] = []
    if bezug.get("art") == "befund":
        b = befunde.get(bezug.get("id") or "")
        if b is not None:
            k["befund"] = befund_kontext(b)
            vids = list(b.get("vertraege") or [])
            if str(b.get("regel") or "").startswith(FSA_REGELN):
                k["freistellung"] = freistellung.kontext(ergebnis.get("freistellung"))
        else:
            k["hinweis"] = "Dieser Befund steht nicht mehr in der Prüfung (inzwischen erledigt oder geändert)."
    elif bezug.get("art") == "thema":
        k["thema"] = THEMEN.get(str(bezug.get("id") or ""), "")
        if bezug.get("id") == "freistellung":
            k["freistellung"] = freistellung.kontext(ergebnis.get("freistellung"))
            k["befunde_zum_thema"] = [befund_kontext(b) for b in befunde.values()
                                      if str(b.get("regel") or "").startswith(FSA_REGELN)]
        elif bezug.get("id") == "dokumente":
            doks = ergebnis.get("dokumente") or []
            k["dokumente"] = [dokument_kontext(d, ergebnis) for d in doks[:DOKUMENTE_IM_KONTEXT]]
            k["dokumente_anzahl"] = len(doks)
        elif bezug.get("id") == "wissen":
            k["wissen"] = [wissen_kontext(w, ergebnis) for w in ergebnis.get("anlage_wissen") or []]
            k["uebersicht"] = uebersicht_kontext(ergebnis)
        elif bezug.get("id") == "fristen":
            k["fristen"] = [frist_kontext(f, ergebnis) for f in fristen_liste(ergebnis)]
            k["uebersicht"] = uebersicht_kontext(ergebnis)
        elif bezug.get("id") == "steuern":
            k["steuern"] = steuern_kurz(ergebnis)
            k["uebersicht"] = uebersicht_kontext(ergebnis)
    elif bezug.get("art") == "steuer":
        a = steuer_finden(ergebnis, bezug.get("id") or "")
        k["steuern"] = steuern_kurz(ergebnis)  # Jahr, Veranlagung und die anderen Aufgaben dazu
        if a is None:
            k["hinweis"] = "Diese Aufgabe steht nicht mehr im Tab „Steuern“ (erledigt oder geändert)."
        else:
            k["steuer"] = steuer_kontext(a)
            vids = [v for v in a.get("vertraege") or [] if v in vertraege]
    elif bezug.get("art") == "frist":
        f = frist_finden(ergebnis, bezug.get("id") or "")
        if f is None:
            k["hinweis"] = "Diese Frist steht nicht mehr im Tab „Fristen“ (vorbei oder geändert)."
            k["uebersicht"] = uebersicht_kontext(ergebnis)
        else:
            k["frist"] = frist_kontext(f, ergebnis)
            if f.get("vertrag"):
                vids = [f["vertrag"]]
                k["befunde_zum_vertrag"] = [befund_kontext(b) for b in befunde.values()
                                            if f["vertrag"] in (b.get("vertraege") or [])]
            elif f.get("art") == "krypto" and "krypto" in vertraege:
                vids = ["krypto"]  # Kaufposten, Bestand und Steuerlage stehen beim Krypto-Vertrag
            elif f.get("q") == "fsa":
                k["freistellung"] = freistellung.kontext(ergebnis.get("freistellung"))
            else:
                k["steuern"] = steuern_kurz(ergebnis)
    elif bezug.get("art") == "dokument":
        d = dokument_finden(ergebnis, bezug.get("id") or "")
        if d is not None:
            k["dokument"] = dokument_kontext(d, ergebnis)
            vids = list(d.get("vertraege") or [])
        else:
            k["dokument"] = {"schluessel": bezug.get("id") or ""}
            k["hinweis"] = "Dieses Dokument steht nicht mehr in der Liste (gelöscht, umbenannt oder verschoben)."
    elif bezug.get("art") == "wissen":
        w = wissen_eintrag(ergebnis, bezug.get("id") or "")
        if w is not None:
            k["wissen"] = wissen_kontext(w, ergebnis)
        else:
            k["hinweis"] = "Diesen Eintrag gibt es im Tab „Wissen“ nicht mehr."
        k["uebersicht"] = uebersicht_kontext(ergebnis)  # was der Eintrag für den Haushalt bedeutet
    elif bezug.get("art") == "vertrag":
        vids = [bezug.get("id") or ""]
        if vids[0] not in vertraege:
            k["hinweis"] = "Diesen Vertrag gibt es in der Übersicht nicht mehr."
        k["befunde_zum_vertrag"] = [befund_kontext(b) for b in befunde.values()
                                    if vids[0] in (b.get("vertraege") or [])]
    else:
        k["uebersicht"] = uebersicht_kontext(ergebnis)
    if bezug.get("art") == "dokument" and len(vids) > VOLLE_VERTRAEGE:  # z. B. Übersicht des Versicherers
        k["vertraege"] = [vertrag_kurz(vertraege[v]) for v in vids if v in vertraege]
        vids = []
    else:
        k["vertraege"] = [vertrag_kontext(vertraege[v]) for v in vids if v in vertraege]
    verwandt = {x for v in k["vertraege"] for x in (v.get("vorgaenger"), v.get("nachfolger"), v.get("vermutlich_zu"))
                if x and x in vertraege and x not in vids}
    if verwandt:
        k["verwandte_vertraege"] = [vertrag_kurz(vertraege[x]) for x in sorted(verwandt)]
    schluessel = bezug_schluessel(bezug)
    k["frueher"] = [{"frage": x.get("text"), "antwort": x.get("antwort"), "beantwortet": x.get("beantwortet")}
                    for x in auftraege if x is not a and x.get("status") == "beantwortet"
                    and bezug_schluessel(x.get("bezug")) == schluessel][-3:]
    return k


def text_kuerzen(t: str, kopf: int, ende: int) -> tuple[str, bool]:
    """Langer Text: Anfang und Ende."""
    t = (t or "").strip()
    if len(t) <= kopf + ende + 200:
        return t, False
    return t[:kopf].rstrip() + "\n\n[… gekürzt …]\n\n" + t[-ende:].lstrip(), True


def erlaubte(ergebnis: dict[str, Any], belege: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Kennungen → Titel, auf die sich Vorschläge und Quellen beziehen dürfen."""
    dokumente = {d["schluessel"]: text(d.get("titel"), 120) for d in ergebnis.get("dokumente") or []
                 if d.get("schluessel")}
    for k, b in (belege or {}).items():
        dokumente.setdefault(k, text(((b or {}).get("meta") or {}).get("titel"), 120))
    return {
        "befunde": {b["id"]: text(b.get("titel"), 160) for b in (ergebnis.get("pruefung") or {}).get("befunde") or []},
        "vertraege": {v["id"]: text(v.get("name"), 160) for v in ergebnis.get("vertraege") or []},
        "dokumente": dokumente,
    }
