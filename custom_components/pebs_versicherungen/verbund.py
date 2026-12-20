"""peBs-Verbund (ab 1.25.0): Befunde für die Zentrale im peBs Assistenten (ab 1.69.0) – ohne Home Assistant.

Beschreibung des Verbunds: ``docs/verbund.md`` im Repo peBs-Assistent. Die Zentrale holt die Befunde über den Dienst
``verbund_eintraege``, meldet Antworten aus anderen Integrationen über ``verbund_status`` und sucht über
``verbund_suchen`` Verträge zu Bezügen anderer Integrationen (Vertragsnummer, Paperless-Dokument).

Bezüge eines Befunds: ``vertragsnr:<Nummer>`` (nur Buchstaben und Ziffern, groß – so schreiben sie alle peBs-
Integrationen), ``paperless:<Kennung>`` der Dokumente seiner Verträge und schwach ``haendler:<Versicherer>``.
Thema = Regel des Befunds; „preis“ heißt im Verbund „preiserhoehung“ wie der Hinweis „Teurer: …“ in peBs
Kontoauszüge – dieselbe Beitragserhöhung wird so an beiden Stellen gemeinsam erledigt.
"""

from __future__ import annotations

import re
from typing import Any

QUELLE_NAME = "peBs Versicherungen & Verträge"
KARTE = "custom:pebs-versicherungen-karte"
# Regel → Thema im Verbund (sonst die Regel selbst)
THEMA = {"preis": "preiserhoehung"}
STATUS = ("offen", "erledigt", "ignoriert", "spaeter")
MAX_TREFFER = 25


def wg_schluessel(quelle: str, eintrag_id: str) -> str:
    """Schlüssel wie PebsWeitergeben.schluessel in den Karten (FNV-1a über UTF-16, Basis 36)."""
    h = 0x811C9DC5
    roh = f"{quelle}|{eintrag_id}".encode("utf-16-le")
    for i in range(0, len(roh), 2):
        h ^= roh[i] | (roh[i + 1] << 8)
        h = (h * 0x01000193) & 0xFFFFFFFF
    ziffern = "0123456789abcdefghijklmnopqrstuvwxyz"
    aus = ""
    while True:
        h, r = divmod(h, 36)
        aus = ziffern[r] + aus
        if not h:
            return f"w{aus}"


def nummer(t: Any) -> str:
    """Vertragsnummer für den Verbund: nur Buchstaben und Ziffern, groß; zu kurze zählen nicht."""
    n = re.sub(r"[^A-Za-z0-9]", "", str(t or "")).upper()
    return n if len(n) >= 5 else ""


def vertrag_bezuege(v: dict[str, Any]) -> list[str]:
    aus: list[str] = []
    for n in [v.get("nummer"), *(v.get("nummern") or [])]:
        if (k := nummer(n)) and f"vertragsnr:{k}" not in aus:
            aus.append(f"vertragsnr:{k}")
    for d in v.get("dokumente") or []:
        s = str(d.get("schluessel") or "")
        if s.startswith("paperless:") and s not in aus:
            aus.append(s)
    vers = re.sub(r"\s+", " ", str(v.get("versicherer") or v.get("anbieter") or "")).strip().lower()
    if vers:
        aus.append(f"haendler:{vers[:60]}")
    return aus[:40]


def befund_bezuege(b: dict[str, Any], je_id: dict[str, dict[str, Any]]) -> list[str]:
    aus: list[str] = []
    for vid in b.get("vertraege") or []:
        for x in vertrag_bezuege(je_id.get(vid) or {}):
            if x not in aus:
                aus.append(x)
    return aus[:60]


def status(b: dict[str, Any]) -> str:
    """offen | erledigt | ignoriert – „Ist so gewollt“ und „Habe ich geändert“ gelten als erledigt; aus der Zentrale
    gesetzte Antworten behalten deren Stand (z. B. ignoriert)."""
    a = b.get("antwort") or {}
    if not a or a.get("art") == "notiz":
        return "offen"
    v = a.get("verbund") or {}
    return v.get("status") if v.get("status") in ("erledigt", "ignoriert") else "erledigt"


def eintraege(befunde: list[dict[str, Any]], je_id: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    aus = []
    for b in befunde:
        a = b.get("antwort") or {}
        aus.append({
            "id": b["id"], "art": "befund", "thema": THEMA.get(b.get("regel") or "", b.get("regel") or ""),
            "titel": str(b.get("titel") or "")[:200], "text": str(b.get("text") or "")[:400],
            "status": status(b), "schwere": b.get("schwere") or "",
            "datum": (b.get("aenderung") or {}).get("bis") or b.get("erstmals"),
            "zeit": a.get("zeit"), "bezuege": b.get("bezuege") or befund_bezuege(b, je_id),
            "schluessel": wg_schluessel(QUELLE_NAME, f"befund:{b['id']}"), "verbund": a.get("verbund"),
            "link": {"karte": KARTE, "parameter": {"pebs_befund": b["id"]}}})
    return aus


def suchen(vertraege: list[dict[str, Any]], bezuege: list[str]) -> list[dict[str, Any]]:
    """Verträge zu Bezügen anderer Integrationen (Vertragsnummer, Paperless-Dokument)."""
    wunsch: list[tuple[str, str, str]] = []
    for t in bezuege or []:
        art, _, wert = str(t or "").partition(":")
        art = art.strip().lower()
        if art == "vertragsnr" and (n := nummer(wert)):
            wunsch.append((art, n, str(t)))
        elif art == "paperless" and wert.strip():
            wunsch.append((art, wert.strip(), str(t)))
    treffer: list[dict[str, Any]] = []
    gesehen: set[str] = set()
    for art, wert, bezug in wunsch:
        for v in vertraege:
            if v["id"] in gesehen or len(treffer) >= MAX_TREFFER:
                continue
            eigene = vertrag_bezuege(v)
            if f"{art}:{wert}" not in eigene:
                continue
            gesehen.add(v["id"])
            beitrag = v.get("jahresbeitrag")
            teile = [v.get("versicherer") or v.get("anbieter") or "",
                     f"{beitrag:.2f} € im Jahr".replace(".", ",") if isinstance(beitrag, (int, float)) else "",
                     {"aktiv": "läuft", "beendet": "beendet", "gekuendigt": "gekündigt", "unklar": "Status unklar"}.get(
                         v.get("status") or "", v.get("status") or "")]
            treffer.append({"art": "vertrag", "id": v["id"], "titel": f"Vertrag: {v.get('name') or v['id']}",
                            "text": " · ".join(t for t in teile if t), "bezug": bezug, "stark": True,
                            "link": {"karte": KARTE, "parameter": {"pebs_vertrag": v["id"]}}})
    return treffer
