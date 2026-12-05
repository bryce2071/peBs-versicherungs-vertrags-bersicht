"""Datenquellen in Home Assistant: Paperless-ngx, Synology Drive (WebDAV), Kaufbestätigungen per Mail (IMAP).

Es werden keine eigenen Zugangsdaten gespeichert – die Integration nutzt die Zugänge der vorhandenen Integrationen
Paperless-ngx, WebDAV und IMAP. Alles wird nur gelesen (Mails mit BODY.PEEK und ``readonly``, nichts wird verschoben
oder als gelesen markiert).
"""

from __future__ import annotations

import asyncio
import email
import html as html_mod
import logging
import re
import xml.etree.ElementTree as ET
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime
from io import BytesIO
from typing import Any
from urllib.parse import quote, unquote, urlsplit

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    DRIVE_ENDUNGEN,
    DRIVE_MAX_DATEIEN,
    DRIVE_TIEFE,
    IMAP_DOMAIN,
    IMAP_MAX_NEU,
    IMAP_SUCHE_GMAIL,
    KEIN,
    PAPERLESS_DOMAIN,
    PAPERLESS_MAX,
    PAPERLESS_SEITE,
    WEBDAV_DOMAIN,
    ZEITLIMIT_S,
)

_LOGGER = logging.getLogger(__name__)


class QuellenFehler(Exception):
    """Eine Quelle ist nicht erreichbar oder liefert Unerwartetes."""


def _eintrag(hass: HomeAssistant, domain: str, wahl: str | None):
    """Gewählter Eintrag einer Integration, sonst der erste geladene."""
    if wahl == KEIN:
        return None
    eintraege = [e for e in hass.config_entries.async_entries(domain) if not getattr(e, "disabled_by", None)]
    if wahl:
        return next((e for e in eintraege if e.entry_id == wahl), None)
    eintraege.sort(key=lambda e: getattr(e, "state", None) is not ConfigEntryState.LOADED)
    return eintraege[0] if eintraege else None


# ---------------------------------------------------------------- Paperless-ngx

def paperless_zugang(hass: HomeAssistant, wahl: str | None) -> dict[str, Any] | None:
    e = _eintrag(hass, PAPERLESS_DOMAIN, wahl)
    if not e:
        return None
    d = dict(e.data or {})
    url = str(d.get("url") or "").strip().rstrip("/")
    token = str(d.get("api_key") or d.get("token") or "").strip()
    if not url or not token:
        return None
    return {"url": url, "token": token, "ssl": bool(d.get("verify_ssl", True)), "titel": e.title}


async def _json(session: Any, url: str, kopf: dict[str, str], params: dict[str, Any] | None = None) -> Any:
    async with asyncio.timeout(ZEITLIMIT_S):
        async with session.get(url, headers=kopf, params=params) as antwort:
            if antwort.status == 401 or antwort.status == 403:
                raise QuellenFehler(f"Paperless lehnt den Zugang ab ({antwort.status}) – Token prüfen.")
            if antwort.status >= 400:
                raise QuellenFehler(f"Paperless antwortet mit Fehler {antwort.status} ({url}).")
            return await antwort.json(content_type=None)


async def paperless_liste(hass: HomeAssistant, zugang: dict[str, Any], suche: str) -> list[dict[str, Any]]:
    """Treffer der Volltextsuche (ohne Inhalt): id, title, created, modified, correspondent, document_type."""
    session = async_get_clientsession(hass, verify_ssl=zugang["ssl"])
    kopf = {"Authorization": f"Token {zugang['token']}", "Accept": "application/json"}
    namen: dict[str, dict[int, str]] = {}
    for art in ("correspondents", "document_types"):
        daten = await _json(session, f"{zugang['url']}/api/{art}/", kopf, {"page_size": 1000})
        namen[art] = {int(x["id"]): str(x.get("name") or "") for x in (daten or {}).get("results") or []}
    aus: list[dict[str, Any]] = []
    url: str | None = f"{zugang['url']}/api/documents/"
    params: dict[str, Any] | None = {"query": suche, "page_size": PAPERLESS_SEITE,
                                     "fields": "id,title,created,modified,correspondent,document_type"}
    while url and len(aus) < PAPERLESS_MAX:
        daten = await _json(session, url, kopf, params)
        for x in (daten or {}).get("results") or []:
            aus.append({
                "id": int(x["id"]), "titel": str(x.get("title") or ""), "datum": str(x.get("created") or "")[:10],
                "geaendert": str(x.get("modified") or ""),
                "korrespondent": namen["correspondents"].get(x.get("correspondent") or -1),
                "typ": namen["document_types"].get(x.get("document_type") or -1),
                "url": f"{zugang['url']}/documents/{x['id']}/details",
            })
        url = (daten or {}).get("next")
        params = None  # „next“ enthält schon alle Parameter
    return aus


async def paperless_inhalt(hass: HomeAssistant, zugang: dict[str, Any], dok_id: int) -> str:
    session = async_get_clientsession(hass, verify_ssl=zugang["ssl"])
    kopf = {"Authorization": f"Token {zugang['token']}", "Accept": "application/json"}
    daten = await _json(session, f"{zugang['url']}/api/documents/{dok_id}/", kopf)
    return str((daten or {}).get("content") or "")


# ---------------------------------------------------------------- Synology Drive über WebDAV

def webdav_zugang(hass: HomeAssistant, wahl: str | None) -> dict[str, Any] | None:
    if not wahl or wahl == KEIN:
        return None
    e = _eintrag(hass, WEBDAV_DOMAIN, wahl)
    if not e:
        return None
    d = dict(e.data or {})
    url = str(d.get("url") or "").strip().rstrip("/")
    if not url:
        return None
    return {"url": url, "user": d.get("username") or "", "pw": d.get("password") or "",
            "ssl": bool(d.get("verify_ssl", True)), "titel": e.title}


_DAV = "{DAV:}"


def _propfind_lesen(xml_text: str) -> list[dict[str, Any]]:
    aus = []
    try:
        wurzel = ET.fromstring(xml_text)
    except ET.ParseError as err:
        raise QuellenFehler(f"WebDAV-Antwort nicht lesbar: {err}") from err
    for r in wurzel.findall(f"{_DAV}response"):
        href = unquote(r.findtext(f"{_DAV}href") or "")
        prop = r.find(f"{_DAV}propstat/{_DAV}prop")
        if prop is None:
            continue
        ordner = prop.find(f"{_DAV}resourcetype/{_DAV}collection") is not None
        aus.append({"pfad": urlsplit(href).path if "://" in href else href, "ordner": ordner,
                    "etag": (prop.findtext(f"{_DAV}getetag") or "").strip('"'),
                    "geaendert": prop.findtext(f"{_DAV}getlastmodified") or "",
                    "groesse": int(prop.findtext(f"{_DAV}getcontentlength") or 0)})
    return aus


async def webdav_liste(hass: HomeAssistant, zugang: dict[str, Any], ordner: list[str]) -> list[dict[str, Any]]:
    """PDF-/Textdateien unter den Ordnern (bis DRIVE_TIEFE Ebenen)."""
    import aiohttp  # noqa: PLC0415

    session = async_get_clientsession(hass, verify_ssl=zugang["ssl"])
    auth = aiohttp.BasicAuth(zugang["user"], zugang["pw"])
    basis = urlsplit(zugang["url"])
    wurzel_pfad = basis.path.rstrip("/")
    dateien: list[dict[str, Any]] = []
    gesehen: set[str] = set()
    offen = [(("/" + o.strip().strip("/")) if o.strip() else "", 0) for o in ordner]
    koerper = ('<?xml version="1.0"?><d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/><d:getetag/>'
               '<d:getlastmodified/><d:getcontentlength/></d:prop></d:propfind>')
    while offen and len(dateien) < DRIVE_MAX_DATEIEN:
        pfad, tiefe = offen.pop(0)
        voll = pfad if pfad.startswith(wurzel_pfad) and wurzel_pfad else wurzel_pfad + pfad
        if voll in gesehen:
            continue
        gesehen.add(voll)
        url = f"{basis.scheme}://{basis.netloc}{quote(voll + '/')}"
        async with asyncio.timeout(ZEITLIMIT_S):
            async with session.request("PROPFIND", url, auth=auth, data=koerper,
                                       headers={"Depth": "1", "Content-Type": "application/xml"}) as antwort:
                if antwort.status in (401, 403):
                    raise QuellenFehler("WebDAV lehnt den Zugang ab – Benutzer/Passwort der WebDAV-Integration prüfen.")
                if antwort.status == 404:
                    raise QuellenFehler(f"Ordner „{pfad}“ gibt es auf dem WebDAV-Server nicht.")
                if antwort.status >= 400:
                    raise QuellenFehler(f"WebDAV antwortet mit Fehler {antwort.status} für „{pfad}“.")
                text = await antwort.text()
        for e in _propfind_lesen(text):
            if e["pfad"].rstrip("/") == voll.rstrip("/"):
                continue
            if e["ordner"]:
                if tiefe + 1 < DRIVE_TIEFE:
                    offen.append((e["pfad"].rstrip("/"), tiefe + 1))
            elif e["pfad"].lower().endswith(DRIVE_ENDUNGEN) and 0 < e["groesse"] <= 15 * 1024 * 1024:
                dateien.append(e)
    return dateien


async def webdav_text(hass: HomeAssistant, zugang: dict[str, Any], pfad: str) -> str:
    import aiohttp  # noqa: PLC0415

    session = async_get_clientsession(hass, verify_ssl=zugang["ssl"])
    basis = urlsplit(zugang["url"])
    url = f"{basis.scheme}://{basis.netloc}{quote(pfad)}"
    async with asyncio.timeout(ZEITLIMIT_S * 2):
        async with session.get(url, auth=aiohttp.BasicAuth(zugang["user"], zugang["pw"])) as antwort:
            if antwort.status >= 400:
                raise QuellenFehler(f"WebDAV: {pfad} nicht lesbar ({antwort.status}).")
            daten = await antwort.read()
    if pfad.lower().endswith(".txt"):
        return daten.decode("utf-8", errors="replace")
    return await hass.async_add_executor_job(pdf_text, daten)


def pdf_text(daten: bytes) -> str:
    """Text einer PDF (eingebettete Textebene; gescannte Bilder ohne OCR bleiben leer)."""
    try:
        import pypdf  # noqa: PLC0415

        leser = pypdf.PdfReader(BytesIO(daten))
        return "\n".join((s.extract_text() or "") for s in leser.pages[:40])
    except Exception as err:  # noqa: BLE001 – kaputte PDFs sollen den Lauf nicht abbrechen
        _LOGGER.debug("PDF nicht lesbar: %s", err)
        return ""


# ---------------------------------------------------------------- Mails (IMAP)

def imap_zugang(hass: HomeAssistant, wahl: str | None) -> dict[str, Any] | None:
    if wahl == KEIN:
        return None
    for e in hass.config_entries.async_entries(IMAP_DOMAIN):
        d = e.data
        if (wahl and e.entry_id == wahl) or (not wahl and "gmail" in str(d.get("server", "")).lower()):
            return {"server": d.get("server"), "port": int(d.get("port", 993)), "user": d.get("username"),
                    "pw": d.get("password"), "titel": e.title}
    return None


def _dek(x: Any) -> str:
    try:
        return str(make_header(decode_header(x or "")))
    except Exception:  # noqa: BLE001
        return str(x or "")


def mails_holen(zugang: dict[str, Any], bekannte: list[str]) -> dict[str, Any]:
    """Kauf-/Verkaufsbestätigungen von Coinbase holen (blockierend, nur lesend).

    Rückgabe {"uids": alle Treffer, "neu": {uid: {betreff, text, datum}}}.
    """
    import imaplib  # noqa: PLC0415

    bek = set(bekannte or [])
    verbindung = imaplib.IMAP4_SSL(zugang["server"], zugang["port"], timeout=60)
    try:
        verbindung.login(zugang["user"], zugang["pw"])
        ordner = "INBOX"
        gmail = "gmail" in str(zugang["server"]).lower()
        if gmail:
            _typ, liste = verbindung.list()
            for z in liste or []:
                zs = z.decode("utf-8", errors="replace") if isinstance(z, bytes) else str(z)
                if "\\All" in zs:
                    m = re.search(r'"([^"]+)"\s*$', zs)
                    if m:
                        ordner = m.group(1)
        verbindung.select('"' + ordner + '"', readonly=True)
        if gmail:
            _typ, daten = verbindung.uid("SEARCH", "X-GM-RAW", '"' + IMAP_SUCHE_GMAIL.replace('"', "") + '"')
        else:
            _typ, daten = verbindung.uid("SEARCH", None, "FROM", '"coinbase"')
        uids = [u.decode() for u in ((daten[0] or b"").split() if daten else [])]
        neu: dict[str, dict[str, str]] = {}
        for uid in reversed(uids):
            if uid in bek or len(neu) >= IMAP_MAX_NEU:
                continue
            _typ, d = verbindung.uid("FETCH", uid, "(BODY.PEEK[])")
            roh = next((teil[1] for teil in d or [] if isinstance(teil, tuple) and len(teil) > 1), None)
            if roh is None:
                continue
            nachricht = email.message_from_bytes(roh)
            try:
                datum = parsedate_to_datetime(nachricht.get("Date")).astimezone().isoformat()
            except Exception:  # noqa: BLE001
                datum = ""
            texte = []
            for teil in nachricht.walk():
                if teil.is_multipart() or teil.get_filename():
                    continue
                art = teil.get_content_type()
                if art not in ("text/plain", "text/html"):
                    continue
                t = (teil.get_payload(decode=True) or b"").decode(teil.get_content_charset() or "utf-8",
                                                                  errors="replace")
                if art == "text/html":
                    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", t)
                    t = re.sub(r"(?is)<br\s*/?>|</p>|</tr>|</div>|</li>|</td>", "\n", t)
                    t = html_mod.unescape(re.sub(r"(?s)<[^>]+>", " ", t))
                texte.append(t)
                if art == "text/plain":
                    break
            neu[uid] = {"betreff": _dek(nachricht.get("Subject")), "text": "\n".join(texte), "datum": datum}
        return {"uids": uids, "neu": neu}
    finally:
        try:
            verbindung.logout()
        except Exception:  # noqa: BLE001
            pass
