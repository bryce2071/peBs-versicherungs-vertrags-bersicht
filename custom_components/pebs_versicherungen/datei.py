"""Dateien aus Synology Drive über Home Assistant öffnen.

Synology Drive liefert Dokumente nur über WebDAV mit Zugangsdaten – ein Link im Browser ginge nicht. Diese Ansicht
holt die Datei mit dem Zugang der WebDAV-Integration und gibt sie an den Browser weiter. Erlaubt sind nur angemeldete
Administratoren und nur Dateien, die die Integration selbst gelesen hat (kein freier Zugriff auf die NAS).
"""

from __future__ import annotations

import mimetypes
from typing import ClassVar
from urllib.parse import quote

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.http import KEY_HASS
from homeassistant.util import dt as dt_util

from . import quellen
from .const import CONF_WEBDAV, DATEI_URL, DOMAIN
from .vertraege import dateiname_ascii, programm, schluessel_aus_datei_id


class DateiAnsicht(HomeAssistantView):
    """GET /api/pebs_versicherungen/datei/<Kurzform des Dokumentschlüssels>[/<Dateiname>].

    Der Dateiname am Ende ist nur für Downloads da (Programme nehmen ihn als Namen); gelesen wird die Kurzform.
    """

    url = DATEI_URL + "/{dok_id}"
    extra_urls: ClassVar[list[str]] = [DATEI_URL + "/{dok_id}/{name}"]
    name = "api:pebs_versicherungen:datei"
    requires_auth = True

    async def get(self, request: web.Request, dok_id: str, name: str | None = None) -> web.Response:
        hass = request.app[KEY_HASS]
        eintrag = next((e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED),
                       None)
        u = eintrag.runtime_data if eintrag is not None else None
        art = programm(request.headers.get("User-Agent", ""))

        def merken(ergebnis: str) -> None:
            # Letzte Abrufe ohne Dateinamen – zeigt bei „es passiert nichts“, ob und womit die Datei abgerufen wurde
            if u is not None:
                u.datei_abrufe.append({"zeit": dt_util.now().isoformat(timespec="seconds"), "programm": art,
                                       "ergebnis": ergebnis})

        benutzer = request.get("hass_user")
        if benutzer is None or not benutzer.is_admin:
            merken("verweigert: kein Administrator")
            raise web.HTTPForbidden(text="Nur für Administratoren.")
        schluessel = schluessel_aus_datei_id(dok_id)
        if u is None or not schluessel or not schluessel.startswith("drive:") or schluessel not in u.daten["belege"]:
            merken("Dokument unbekannt")
            raise web.HTTPNotFound(text="Dokument unbekannt.")
        zugang = quellen.webdav_zugang(hass, u.opt.get(CONF_WEBDAV))
        if not zugang:
            merken("Synology Drive nicht eingerichtet")
            raise web.HTTPServiceUnavailable(text="Synology Drive (WebDAV) ist nicht eingerichtet.")
        pfad = schluessel.split(":", 1)[1]
        try:
            inhalt = await quellen.webdav_datei(hass, zugang, pfad)
        except (quellen.QuellenFehler, TimeoutError, OSError) as err:
            merken("Synology Drive nicht erreichbar")
            raise web.HTTPBadGateway(text=str(err)) from err
        merken(f"ok ({max(1, round(len(inhalt) / 1024))} KB)")
        dateiname = pfad.rsplit("/", 1)[-1]
        return web.Response(
            body=inhalt, content_type=mimetypes.guess_type(dateiname)[0] or "application/octet-stream",
            headers={
                "Content-Disposition": f"inline; filename=\"{dateiname_ascii(dateiname)}\"; "
                                       f"filename*=UTF-8''{quote(dateiname)}",
                "Cache-Control": "private, no-store",
            },
        )
