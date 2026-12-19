"""Zahlungen je Vertrag (ohne Home Assistant): seit wann keine Zahlung mehr kam – und was daraus folgt.

Für jeden Vertrag, für den Beiträge vom Konto zu erwarten sind, wird nachgesehen, wann er laut Kontoauszügen
(PDF-Auszüge und Finanzguru-Export, zugeordnet in ``konto.py``) zuletzt bezahlt wurde, welche Termine seitdem fällig
gewesen wären und ob die Auszüge diese Termine überhaupt abdecken. Dazu kommen Indizien aus den Dokumenten: Der
Nachfolger wird bezahlt, der Ablauf ist vorbei, es gibt eine Kündigung, die Übersicht des Versicherers nennt ihn nicht
mehr – oder dagegen: Ein neueres Dokument (Übersicht, Beitragsrechnung, Standmitteilung …) nennt ihn noch. Daraus
entsteht nach eigenem Ermessen ein Urteil (``v["zahlung"]["urteil"]``):

- ``laeuft``: bezahlt wie erwartet.
- ``ausgeblieben``: ein Termin ohne Zahlung, oder der Vertrag ist trotz fehlender Zahlung noch belegt – nachsehen;
  am Status ändert sich nichts.
- ``vermutlich_beendet``: Der Vertrag gilt als „beendet“, wenn es sicher genug ist (Nachfolger wird bezahlt, Ablauf
  vorbei, Kündigung, fehlt in der Übersicht oder mehr als ``SICHER_TAGE`` über das bezahlte Ende hinaus ohne Zahlung),
  sonst als „unklar“. Nie bezahlt und seit ``OHNE_DOKUMENT_MONATE`` kein Dokument: ebenfalls „unklar“.
- ``nicht_gefunden``: in den Auszügen nie eine Zahlung, aber neuere Dokumente – anderes Konto? Status bleibt.
- ``weiter_bezahlt``: als beendet bzw. beitragsfrei geführt, aber danach noch abgebucht.
- ``nicht_erwartet`` (Arbeitgeber, gesetzliche Rente, Einmalbeitrag …) und ``offen`` (die Auszüge reichen nicht).

Eigene Angaben gehen vor: Ein selbst gesetzter Status bleibt, und „Läuft noch“ beim Befund
``zahlung:<Vertrag>:<letzte Zahlung>`` gilt, bis wieder eine Zahlung kommt und danach erneut eine ausbleibt.
``beurteilen`` läuft vor ``vertraege._abgeleitet`` (der Status bestimmt Beitragssummen und Fristen), ``texte`` nach dem
Benennen der Verträge (damit die Namen in den Texten stimmen).
"""

from __future__ import annotations

import datetime
import re
from itertools import pairwise
from typing import Any

from . import auslesen, finanzguru, konto, wissen

ZYKLUS_NAME = {1: "monatlich", 2: "zweimonatlich", 3: "vierteljährlich", 6: "halbjährlich", 12: "jährlich"}
ZAHLWEISE_MONATE = {"monatlich": 1, "zweimonatlich": 2, "vierteljährlich": 3, "halbjährlich": 6, "jährlich": 12}
# so viele Tage darf eine Zahlung nach ihrem Termin noch kommen, bevor sie als ausgeblieben gilt
TOLERANZ_TAGE = {1: 15, 2: 20, 3: 25, 6: 35, 12: 45}
SICHER_TAGE = 90  # so lange über das bezahlte Ende hinaus ohne Zahlung: „beendet“ auch ohne weitere Indizien
OHNE_DOKUMENT_MONATE = 18  # nie bezahlt und so lange kein Dokument: vermutlich beendet
# Dokumente, die zeigen, dass der Vertrag zu ihrem Datum noch bestand
BELEGT_ARTEN = {"police", "nachtrag", "anpassung", "beitragsrechnung", "uebersicht", "renteninfo", "kontoauszug"}
# Urteile mit Befund in der Prüfung
MIT_BEFUND = ("ausgeblieben", "vermutlich_beendet", "nicht_gefunden", "weiter_bezahlt")
ART_TEXT = {"police": "Versicherungsschein", "nachtrag": "Nachtrag", "anpassung": "Beitragsanpassung",
            "beitragsrechnung": "Beitragsrechnung", "uebersicht": "Übersicht des Versicherers",
            "renteninfo": "Standmitteilung", "kontoauszug": "Kontoauszug des Anbieters", "kuendigung": "Kündigung"}


def _tag(iso: Any) -> datetime.date:
    return datetime.date.fromisoformat(str(iso)[:10])


def _de(iso: Any) -> str:
    s = str(iso or "")[:10]
    return f"{s[8:10]}.{s[5:7]}.{s[:4]}" if len(s) == 10 else "–"


def _eur(x: Any) -> str:
    if not isinstance(x, (int, float)):
        return "–"
    return f"{abs(x):,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def befund_id(v: dict[str, Any], z: dict[str, Any]) -> str:
    return f"zahlung:{v['id']}:{z.get('letzte') or 'keine'}"


# ---------------------------------------------------------------- Beurteilen

def beurteilen(vertraege: list[dict[str, Any]], kontostand: dict[str, Any] | None,
               antworten: dict[str, Any] | None = None) -> None:
    """``v["zahlung"]`` je Vertrag; bei „vermutlich beendet“ auch den Status (ohne eigene Angabe, ohne „Läuft noch“)."""
    zeitraeume = [(str(a), str(b)) for a, b in (kontostand or {}).get("zeitraeume") or []]
    if not zeitraeume:
        return
    antworten = antworten or {}
    nach_id = {v["id"]: v for v in vertraege}
    for v in vertraege:
        if v.get("ausgeblendet"):
            continue
        z = _pruefen(v, nach_id, zeitraeume)
        if z is None:
            continue
        z["befund"] = befund_id(v, z)
        if (antworten.get(z["befund"]) or {}).get("art") in ("gewollt", "geaendert"):
            z["laeuft_bestaetigt"] = True
        neu = z.pop("status_neu", None)
        if neu and not z.get("laeuft_bestaetigt") and "status" not in (v.get("eingabe") or {}) \
                and v.get("status") in ("aktiv", "unklar") and v.get("status") != neu:
            z["status_vorher"] = v.get("status")
            z["status_auto"] = neu
            v["status"] = neu
        v["zahlung"] = z


def _zyklus(v: dict[str, Any], abb: list[dict[str, Any]]) -> tuple[int, str]:
    """Abstand der Zahlungen in Monaten: aus der Zahlweise, sonst aus den Abständen der Zahlungen, sonst ein Jahr."""
    m = ZAHLWEISE_MONATE.get(str(v.get("zahlweise") or ""))
    if m:
        return m, "zahlweise"
    if len(abb) >= 2:
        abstaende = sorted((_tag(b["datum"]) - _tag(a["datum"])).days for a, b in pairwise(abb))
        mitte = abstaende[len(abstaende) // 2]
        return min(ZYKLUS_NAME, key=lambda k: abs(k * 30.44 - mitte)), "abstaende"
    return 12, "angenommen"


def _ohne_abbuchung(v: dict[str, Any]) -> str | None:
    """Warum keine Abbuchung vom Konto zu erwarten ist – None: Es sollten welche kommen."""
    haupt = (v.get("sparten") or ["sonstige"])[0]
    if v.get("quelle") == "krypto" or haupt in ("krypto", "depot", "tagesgeld"):
        return "Anlage ohne laufenden Beitrag"
    if haupt == "drv":
        return "gesetzliche Rente – die Beiträge gehen über das Gehalt"
    if haupt == "bav" or v.get("arbeitgeber"):
        return "die Beiträge zahlt der Arbeitgeber bzw. sie gehen über das Gehalt"
    if v.get("zahlweise") == "einmalig":
        return "Einmalbeitrag"
    if v.get("quelle") == "manuell" and not (v.get("nummer") and v.get("beitrag")):
        return "von Hand angelegt, ohne Nummer und Beitrag"
    if v.get("jahresbeitrag") == 0:
        return "kein Beitrag"
    return None


def _belegt(v: dict[str, Any]) -> list[dict[str, Any]]:
    """Dokumente, die zeigen, dass der Vertrag zu ihrem Datum noch bestand (nach Datum)."""
    return sorted((d for d in v.get("dokumente") or [] if d.get("art") in BELEGT_ARTEN and d.get("datum")),
                  key=lambda d: str(d["datum"])[:10])


def _pruefen(v: dict[str, Any], nach_id: dict[str, dict[str, Any]],
             zeitraeume: list[tuple[str, str]]) -> dict[str, Any] | None:
    von, stand = zeitraeume[0][0], zeitraeume[-1][1]
    abb = sorted((a for a in v.get("abbuchungen") or [] if a.get("datum")), key=lambda a: str(a["datum"]))
    zyklus, quelle = _zyklus(v, abb)
    z: dict[str, Any] = {"von": von, "stand": stand, "anzahl": len(abb), "zyklus": zyklus,
                         "zyklus_name": ZYKLUS_NAME[zyklus], "zyklus_quelle": quelle, "indizien": []}
    if abb:
        letzte = _tag(abb[-1]["datum"])
        z.update(erste=abb[0]["datum"], letzte=abb[-1]["datum"], betrag=abb[-1].get("betrag"),
                 bezahlt_bis=(konto._plus_monate(letzte, zyklus) - datetime.timedelta(days=1)).isoformat(),
                 seit_tage=(_tag(stand) - letzte).days)
        if any(a.get("wie") == "betrag" for a in abb):
            z["ueber_betrag"] = sum(1 for a in abb if a.get("wie") == "betrag")
    status = v.get("status")
    if status == "unbestaetigt":
        return None
    if status in ("beendet", "beitragsfrei"):
        return _weiter_bezahlt(v, z, abb) if abb else None
    grund = _ohne_abbuchung(v)
    if grund:
        z.update(urteil="nicht_erwartet", grund=grund)
        return z
    if not abb:
        return _nie_bezahlt(v, z, zeitraeume)
    return _seit_letzter(v, z, nach_id, zeitraeume)


def _weiter_bezahlt(v: dict[str, Any], z: dict[str, Any], abb: list[dict[str, Any]]) -> dict[str, Any]:
    """Als beendet bzw. beitragsfrei geführt: kam danach noch Geld? Maßgeblich ist das Ende, sonst das Datum des
    Dokuments, das den Status nennt (eine eigene Angabe ohne Ende hat kein Datum – dann keine Aussage)."""
    seit, wie = v.get("ende"), "ende"
    if not seit and "status" not in (v.get("eingabe") or {}) and v.get("zuletzt_gesehen"):
        seit, wie = v["zuletzt_gesehen"], "dokument"
    z.update(urteil="nicht_erwartet", grund=v.get("status"))
    if not seit:
        return z
    tol = datetime.timedelta(days=TOLERANZ_TAGE[z["zyklus"]] if wie == "dokument" else 3)
    danach = [a for a in abb if _tag(a["datum"]) > _tag(seit) + tol]
    if danach:
        z.update(urteil="weiter_bezahlt", seit=str(seit)[:10], seit_art=wie, danach=len(danach),
                 danach_summe=round(sum(abs(a.get("betrag") or 0) for a in danach), 2))
    return z


def _nie_bezahlt(v: dict[str, Any], z: dict[str, Any], zeitraeume: list[tuple[str, str]]) -> dict[str, Any]:
    """In den Auszügen keine einzige Zahlung: anderes Konto – oder längst vorbei?"""
    von, stand = _tag(zeitraeume[0][0]), _tag(zeitraeume[-1][1])
    ab = max(von, _tag(v["beginn"])) if v.get("beginn") else von
    bis = konto._plus_monate(ab, z["zyklus"]) + datetime.timedelta(days=TOLERANZ_TAGE[z["zyklus"]])
    # mindestens ein ganzer Zahlungsabstand muss in den Auszügen liegen, sonst lässt sich nichts sagen
    if bis > stand or not konto._abgedeckt(ab, bis, zeitraeume):
        z["urteil"] = "offen"
        return z
    if not v.get("nummer"):
        z.update(urteil="offen", grund="ohne Vertragsnummer lassen sich Abbuchungen nicht zuordnen")
        return z
    belegt = _belegt(v)
    if belegt:
        z["letztes_dokument"] = {"datum": str(belegt[-1]["datum"])[:10], "art": belegt[-1].get("art")}
    indizien = _indizien_ende(v, None, None, stand)
    grenze = konto._plus_monate(stand, -OHNE_DOKUMENT_MONATE)
    if not belegt or _tag(belegt[-1]["datum"]) < grenze:
        indizien.insert(0, {"art": "kein_dokument", "seit": z.get("letztes_dokument", {}).get("datum")})
    z["indizien"] = indizien
    if indizien:
        z.update(urteil="vermutlich_beendet", sicher=False, status_neu="unklar")
    else:
        z["urteil"] = "nicht_gefunden"
    return z


def _indizien_ende(v: dict[str, Any], letzte: str | None, nach_id: dict[str, dict[str, Any]] | None,
                   stand: datetime.date) -> list[dict[str, Any]]:
    """Was dafür spricht, dass der Vertrag vorbei ist (``stand``: Ende der Kontoauszüge)."""
    aus: list[dict[str, Any]] = []
    nf = (nach_id or {}).get(v.get("nachfolger") or "")
    if nf:
        nf_ab = sorted(str(a["datum"])[:10] for a in nf.get("abbuchungen") or [] if a.get("datum"))
        if nf_ab and (letzte is None or nf_ab[-1] > str(letzte)[:10]):
            aus.append({"art": "nachfolger", "vertrag": nf["id"], "letzte": nf_ab[-1]})
    if v.get("ablauf"):
        ablauf = _tag(v["ablauf"])
        tol = datetime.timedelta(days=TOLERANZ_TAGE[12])
        # nur, wenn die Zahlungen auch dort aufhören (ein „Ablauf“ mitten in laufenden Zahlungen ist das Ende eines
        # Versicherungsjahres, nicht des Vertrags)
        if ablauf <= stand and (letzte is None or _tag(letzte) <= ablauf + tol):
            aus.append({"art": "ablauf", "datum": str(v["ablauf"])[:10]})
    kuendigungen = sorted(str(d["datum"])[:10] for d in v.get("dokumente") or []
                          if d.get("art") == "kuendigung" and d.get("datum"))
    if kuendigungen and (letzte is None or kuendigungen[-1] >= str(konto._plus_monate(_tag(letzte), -12))):
        aus.append({"art": "kuendigung", "datum": kuendigungen[-1]})
    ueb = v.get("nicht_in_uebersicht") or {}
    if ueb.get("datum") and (letzte is None or str(ueb["datum"])[:10] >= str(letzte)[:10]):
        aus.append({"art": "uebersicht", "datum": str(ueb["datum"])[:10], "versicherer": ueb.get("versicherer")})
    return aus


def _seit_letzter(v: dict[str, Any], z: dict[str, Any], nach_id: dict[str, dict[str, Any]],
                  zeitraeume: list[tuple[str, str]]) -> dict[str, Any]:
    """Seit der letzten Zahlung: welche Termine wären fällig gewesen, welche davon decken die Auszüge ab?"""
    stand = _tag(zeitraeume[-1][1])
    letzte = _tag(z["letzte"])
    zyklus = z["zyklus"]
    tol = datetime.timedelta(days=TOLERANZ_TAGE[zyklus])
    ende = _tag(v["ende"]) if v.get("ende") else None  # gekündigt zum …: danach ist nichts mehr fällig
    termine: list[datetime.date] = []
    for k in range(1, 121):
        t = konto._plus_monate(letzte, k * zyklus)
        if t > stand or (ende and t > ende):
            break
        termine.append(t)
    vorbei = [t for t in termine if t + tol <= stand]
    verpasst = [t for t in vorbei if konto._abgedeckt(t - tol, t + tol, zeitraeume)]
    z["naechste"] = konto._plus_monate(letzte, zyklus).isoformat()
    if not verpasst:
        if vorbei:  # fällig gewesen, aber die Auszüge haben dort eine Lücke
            z.update(urteil="offen", grund=f"die Kontoauszüge haben eine Lücke um den {_de(vorbei[0])}")
        else:
            z["urteil"] = "laeuft"
        return z
    erst = verpasst[0]
    z.update(verpasst=len(verpasst), faellig=[t.isoformat() for t in verpasst[:12]],
             luecke_tage=(stand - _tag(z["bezahlt_bis"])).days)
    dafuer = _indizien_ende(v, z["letzte"], nach_id, stand)
    belegt = [d for d in _belegt(v) if str(d["datum"])[:10] >= erst.isoformat()]
    if belegt and not any(i["art"] in ("nachfolger", "ablauf") for i in dafuer):
        # ein neueres Dokument nennt den Vertrag noch: Zahlung fehlt, aber er läuft wohl weiter
        z["indizien"] = [{"art": "dokument", "datum": str(belegt[-1]["datum"])[:10], "dok_art": belegt[-1].get("art")},
                         *dafuer]
        z["urteil"] = "ausgeblieben"
        return z
    z["indizien"] = dafuer
    if dafuer or z["luecke_tage"] >= SICHER_TAGE:
        z.update(urteil="vermutlich_beendet", sicher=True, status_neu="beendet")
    elif zyklus >= 6 or len(verpasst) >= 2:
        z.update(urteil="vermutlich_beendet", sicher=False, status_neu="unklar")
    else:
        z["urteil"] = "ausgeblieben"  # ein einzelner Monat kann sich verspäten
    return z


# ---------------------------------------------------------------- Zahlungen ohne Vertrag

# Referenzen am Ende des Verwendungszwecks (Ende-zu-Ende, Mandat, Gläubiger …) gehören nicht zum Zweck
_REFERENZ = re.compile(r"\b(?:EREF|MREF|CRED|KREF|ABWA|ABWE|IBAN|BIC)\s*[:+]", re.IGNORECASE)
_SVWZ = re.compile(r"^.*?\bSVWZ\s*[:+]\s*(?:[A-Z]{4}\s+)?(?:sonstige zahlung\s+)?", re.IGNORECASE)
_KENNNUMMER = re.compile(r"(?<![0-9A-Za-z])(\d{7,}[Xx]?)(?![0-9A-Za-z])")
# Art laut Verwendungszweck (nur ein Hinweis)
_ART_HINWEIS = (
    (r"\bRV\b|renten", "Rentenversicherung"), (r"\bLV\b|lebensvers", "Lebensversicherung"),
    (r"berufsunf|\bBU\b", "Berufsunfähigkeitsversicherung"), (r"pflege", "Pflegeversicherung"),
    (r"zahn", "Zahnzusatzversicherung"), (r"reise", "Reiseversicherung"),
    (r"\bKV\b|kranken", "Krankenversicherung"), (r"unfall", "Unfallversicherung"),
    (r"\bkfz\b|kraftfahr", "Kfz-Versicherung"), (r"haftpflicht", "Haftpflichtversicherung"),
    (r"hausrat", "Hausratversicherung"), (r"wohngeb", "Wohngebäudeversicherung"),
    (r"rechtsschutz", "Rechtsschutzversicherung"), (r"bauspar", "Bausparvertrag"),
    (r"sterbe", "Sterbegeldversicherung"), (r"tierhalter|hunde|pferde|tierkranken", "Tierversicherung"),
)
MIN_OHNE_NUMMER = 3  # ohne Nummer im Text zählt eine Reihe erst ab so vielen gleichen Zahlungen


def zweck_kurz(zweck: Any) -> str:
    """Verwendungszweck ohne SEPA-Vorspann und Referenzen, auf eine Zeile gekürzt."""
    z = _REFERENZ.split(str(zweck or ""))[0]
    z = _SVWZ.sub("", z) if re.search(r"\bSVWZ\s*[:+]", z, re.IGNORECASE) else z
    return " ".join(z.split())[:90]


def _kennnummer(ab: dict[str, Any]) -> str | None:
    """Erste längere Nummer im Zweck (sonst im Empfänger) – vermutlich die Vertragsnummer."""
    for teil in (zweck_kurz(ab.get("zweck")), str(ab.get("empfaenger") or "")):
        m = _KENNNUMMER.search(teil)
        if m:
            return m.group(1).upper()
    return None


def art_aus_text(text: str) -> str | None:
    for muster, name in _ART_HINWEIS:
        if re.search(muster, text or "", re.IGNORECASE):
            return name
    return None


def ohne_vertrag(abbuchungen: list[dict[str, Any]], zeitraeume: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """Abbuchungen mit Bezug zu Versicherung, Vorsorge oder Bausparen, die zu keinem Vertrag passen – je Nummer im
    Verwendungszweck eine Reihe (ohne Nummer: gleicher Empfänger und Betrag, erst ab ``MIN_OHNE_NUMMER`` Zahlungen).
    Nur Reihen, die noch laufen (letzte Zahlung innerhalb eines Zahlungsabstands vor dem Ende der Auszüge).
    Umbuchungen zwischen eigenen Konten und Zahlungen an Krypto-Börsen zählen nicht."""
    if not zeitraeume:
        return []
    stand = _tag(zeitraeume[-1][1])
    reihen: dict[str, dict[str, Any]] = {}
    for ab in abbuchungen:
        if ab.get("umbuchung") or ab.get("versicherung") is False or not isinstance(ab.get("betrag"), (int, float)) \
                or ab["betrag"] <= 0 or not ab.get("datum"):
            continue
        empfaenger = " ".join(str(ab.get("empfaenger") or "").split())[:60]
        if finanzguru.KRYPTO.search(f"{empfaenger} {ab.get('zweck') or ''}"):
            continue
        nummer = _kennnummer(ab)
        schluessel = (nummer.lstrip("0") or nummer) if nummer else \
            f"{re.sub(r'[^a-z0-9]+', '-', empfaenger.lower()).strip('-')[:30]}|{ab['betrag']:.2f}"
        r = reihen.setdefault(schluessel, {"schluessel": schluessel, "nummer": nummer, "zahlungen": []})
        # dieselbe Zahlung aus PDF-Auszug und Finanzguru-Export nur einmal
        if any(z["betrag"] == ab["betrag"] and abs((_tag(z["datum"]) - _tag(ab["datum"])).days) <= 4
               for z in r["zahlungen"]):
            continue
        r["zahlungen"].append({"datum": str(ab["datum"])[:10], "betrag": round(float(ab["betrag"]), 2)})
        if str(ab["datum"]) >= r.get("_zuletzt", ""):
            r.update(_zuletzt=str(ab["datum"]), empfaenger=empfaenger, zweck=zweck_kurz(ab.get("zweck")))
    aus = []
    for r in reihen.values():
        zahl = sorted(r.pop("zahlungen"), key=lambda z: z["datum"])
        r.pop("_zuletzt", None)
        if not r["nummer"] and len(zahl) < MIN_OHNE_NUMMER:
            continue
        zyklus, quelle = _zyklus({}, zahl)
        letzte = _tag(zahl[-1]["datum"])
        if konto._plus_monate(letzte, zyklus) + datetime.timedelta(days=TOLERANZ_TAGE[zyklus]) < stand:
            continue  # vorbei – es wird nicht mehr bezahlt
        betrag = zahl[-1]["betrag"]
        r.update(anbieter=auslesen.versicherer(r["empfaenger"]) or r["empfaenger"] or "Unbekannt",
                 art=art_aus_text(f"{r['empfaenger']} {r['zweck']}"), anzahl=len(zahl), erste=zahl[0]["datum"],
                 letzte=zahl[-1]["datum"], betrag=betrag, zyklus=zyklus, zyklus_name=ZYKLUS_NAME[zyklus],
                 zyklus_quelle=quelle, jahr=round(betrag * 12 / zyklus, 2), zahlungen=zahl[-6:], stand=str(stand))
        aus.append(r)
    return sorted(aus, key=lambda r: -r["jahr"])


# ---------------------------------------------------------------- Texte (nach dem Benennen der Verträge)

def texte(vertraege: list[dict[str, Any]]) -> None:
    """Erklärung (``text``), Kurzform (``kurz``) und – bei geändertem Status – der Hinweis am Vertrag."""
    namen = {v["id"]: v.get("name") or "" for v in vertraege}
    for v in vertraege:
        z = v.get("zahlung")
        if not z:
            continue
        z["text"] = _text(v, z, namen)
        z["kurz"] = kurz(z)
        alt = v.get("hinweis_status")
        nf = nachfolger(z)
        if z.get("status_auto") and z.get("urteil") == "vermutlich_beendet":
            if nf:
                satz = (f"Laut Konto umgestellt: Weiter bezahlt wird „{namen.get(nf['vertrag']) or 'der Nachfolger'}“ "
                        f"(zuletzt am {_de(nf['letzte'])}), dieser Vertrag seit {_de(z['letzte'])} nicht mehr.")
            elif z.get("letzte"):
                satz = ("Laut Konto vermutlich abgelaufen" if z["status_auto"] == "beendet" else
                        "Laut Konto vermutlich beendet") + f": seit {_de(z['letzte'])} keine Zahlung."
            else:
                ld = (z.get("letztes_dokument") or {}).get("datum")
                satz = ("Vermutlich beendet: in den Kontoauszügen nie bezahlt"
                        + (f", das letzte Dokument ist vom {_de(ld)}" if ld else "") + ".")
            satz += " Läuft er doch weiter, beim Befund „Läuft noch“ antippen."
            v["hinweis_status"] = f"{alt} {satz}" if alt else satz
        elif v.get("status") == "unklar" and z.get("urteil") == "laeuft":
            satz = (f"Laut Konto wird er {'aber ' if alt else ''}noch bezahlt: zuletzt am {_de(z['letzte'])} "
                    f"({_eur(z.get('betrag'))}).")
            v["hinweis_status"] = f"{alt} {satz}" if alt else satz


def nachfolger(z: dict[str, Any]) -> dict[str, Any] | None:
    """Indiz „der Nachfolger wird bezahlt“ (Umstellung auf eine neue Nummer), falls vorhanden."""
    return next((i for i in z.get("indizien") or [] if i.get("art") == "nachfolger"), None)


def kurz(z: dict[str, Any]) -> str:
    u = z.get("urteil")
    if u == "laeuft":
        return f"zuletzt bezahlt am {_de(z['letzte'])}"
    if u == "ausgeblieben":
        return f"Zahlung fehlt seit {_de((z.get('faellig') or [z.get('naechste')])[0])}"
    if u == "vermutlich_beendet":
        return f"seit {_de(z['letzte'])} keine Zahlung" if z.get("letzte") else "nie bezahlt laut Kontoauszügen"
    if u == "nicht_gefunden":
        return "keine Zahlung in den Kontoauszügen"
    if u == "weiter_bezahlt":
        return f"noch bezahlt am {_de(z.get('letzte'))}"
    if u == "nicht_erwartet":
        grund = str(z.get("grund"))
        return grund if grund in ("beendet", "beitragsfrei") else "keine Abbuchung erwartet"
    return "Kontoauszüge reichen noch nicht"


def _indiz_text(i: dict[str, Any], namen: dict[str, str]) -> str:
    art = i.get("art")
    if art == "nachfolger":
        return (f"Weiter bezahlt wird „{namen.get(i['vertrag']) or 'der Nachfolger'}“ (zuletzt am {_de(i['letzte'])}) "
                "– vermutlich umgestellt auf diesen Vertrag.")
    if art == "ablauf":
        return f"Laut Dokumenten lief er bis {_de(i['datum'])} (Ablauf)."
    if art == "kuendigung":
        return f"Es gibt eine Kündigung vom {_de(i['datum'])}."
    if art == "uebersicht":
        return f"In der Übersicht von {i.get('versicherer') or 'dem Versicherer'} vom {_de(i['datum'])} fehlt er."
    if art == "kein_dokument":
        return (f"Das letzte Dokument dazu ist vom {_de(i['seit'])}." if i.get("seit") else
                "Es gibt kein Dokument mit Datum dazu.")
    if art == "dokument":
        return (f"Er steht aber noch im Dokument „{ART_TEXT.get(i.get('dok_art'), 'Dokument')}“ vom "
                f"{_de(i['datum'])}.")
    return ""


def _text(v: dict[str, Any], z: dict[str, Any], namen: dict[str, str]) -> str:
    u = z.get("urteil")
    auszuege = f"Kontoauszügen vom {_de(z['von'])} bis {_de(z['stand'])}"
    zyklus = z["zyklus_name"] + (" (angenommen)" if z.get("zyklus_quelle") == "angenommen" else "")
    teile: list[str] = []
    if z.get("letzte"):
        teile.append(f"Zuletzt bezahlt am {_de(z['letzte'])} ({_eur(z.get('betrag'))}), {zyklus}")
    if u == "laeuft":
        teile[-1] += f" – die nächste Zahlung kommt um den {_de(z['naechste'])}."
        if z.get("ueber_betrag"):
            teile.append("Ohne Vertragsnummer in der Buchung erkannt (Versicherer und Betrag).")
    elif u in ("ausgeblieben", "vermutlich_beendet") and z.get("letzte"):
        faellig = z.get("faellig") or []
        weitere = f" und {len(faellig) - 1} weitere Termine" if len(faellig) > 1 else ""
        teile[-1] += (f" – bezahlt bis {_de(z['bezahlt_bis'])}. Fällig gewesen um den {_de(faellig[0])}{weitere}: "
                      f"keine Zahlung in den {auszuege}.")
    elif u in ("vermutlich_beendet", "nicht_gefunden"):
        teile.append(f"In den {auszuege} keine Zahlung zu diesem Vertrag (gesucht über die Vertragsnummer)."
                     if u == "nicht_gefunden" else f"In den {auszuege} keine Zahlung zu diesem Vertrag.")
        if u == "nicht_gefunden" and z.get("letztes_dokument"):
            ld = z["letztes_dokument"]
            art_text = ART_TEXT.get(ld.get("art"), "Dokument")
            teile.append(f"Das jüngste Dokument ({art_text}) ist vom {_de(ld['datum'])}.")
    elif u == "weiter_bezahlt":
        bezug = (f"Ende {_de(z['seit'])}" if z.get("seit_art") == "ende" else f"laut Dokument vom {_de(z['seit'])}")
        anzahl = (f" – {z['danach']} Zahlungen danach, zusammen {_eur(z.get('danach_summe'))}"
                  if z.get("danach", 0) > 1 else "")
        return (f"Als {v.get('status')} geführt ({bezug}), aber am {_de(z['letzte'])} noch {_eur(z.get('betrag'))} "
                f"abgebucht{anzahl}. Läuft er doch weiter – oder wurde zu viel abgebucht?")
    elif u == "nicht_erwartet":
        satz = f"Keine Abbuchung erwartet: {z.get('grund')}." if z.get("grund") not in ("beendet", "beitragsfrei") \
            else f"Als {z.get('grund')} geführt."
        return " ".join([*(f"{t}." for t in teile), satz])
    elif u == "offen":
        satz = (f"Noch keine Aussage möglich: {z['grund']}." if z.get("grund") else
                f"Die {auszuege} reichen noch nicht für eine Aussage.")
        return " ".join([*(f"{t}." for t in teile), satz])
    teile += [t for t in (_indiz_text(i, namen) for i in z.get("indizien") or []) if t]
    art = v.get("art") or wissen.art_von((v.get("sparten") or ["sonstige"])[0])
    if u == "ausgeblieben":
        teile.append("Wird er von einem anderen Konto oder unter einer neuen Nummer bezahlt? Ohne Beitrag kann der "
                     "Schutz entfallen." if art == "versicherung" else
                     "Beitragsfrei gestellt, oder wird er von einem anderen Konto bezahlt?")
    elif u == "nicht_gefunden":
        teile.append("Wird er von einem anderen Konto oder über das Gehalt bezahlt?")
    elif u == "vermutlich_beendet":
        if z.get("laeuft_bestaetigt"):
            teile.append("Du hast „Läuft noch“ gewählt – er zählt weiter wie laufend.")
        elif "status" in (v.get("eingabe") or {}):
            teile.append("Dein eigener Status gilt.")
        elif nachfolger(z) and (z.get("status_auto") == "beendet" or v.get("status") == "beendet"):
            teile.append("Er läuft also unter der neuen Nummer weiter – dieser Eintrag zählt deshalb als beendet und "
                         "nicht mehr zu den Beiträgen.")
        elif z.get("status_auto") == "beendet" or (v.get("status") == "beendet" and z.get("sicher")):
            teile.append("Vermutlich abgelaufen – er zählt deshalb als beendet und nicht mehr zu den Beiträgen.")
        else:
            teile.append("Vermutlich beendet – bis du es bestätigst, steht er auf „unklar“.")
    return " ".join(teile)
