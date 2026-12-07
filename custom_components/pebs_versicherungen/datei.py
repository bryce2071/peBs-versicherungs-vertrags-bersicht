"""Dateien aus Synology Drive über Home Assistant öffnen.

Synology Drive liefert Dokumente nur über WebDAV mit Zugangsdaten – ein Link im Browser ginge nicht. Diese Ansicht
holt die Datei mit dem Zugang der WebDAV-Integration und gibt sie an den Browser weiter. Erlaubt sind nur angemeldete
Administratoren und nur Dateien, die die Integration selbst gelesen hat (kein freier Zugriff auf die NAS).
"""

from __future__ import annotations

import mimetypes
from urllib.parse import quote

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.http import KEY_HASS

from . import quellen
from .const import CONF_WEBDAV, DATEI_URL, DOMAIN
from .vertraege import schluessel_aus_datei_id


class DateiAnsicht(HomeAssistantView):
    """GET /api/pebs_versicherungen/datei/<Kurzform des Dokumentschlüssels>."""

    url = DATEI_URL + "/{dok_id}"
    name = "api:pebs_versicherungen:datei"
    requires_auth = True

    async def get(self, request: web.Request, dok_id: str) -> web.Response:
        hass = request.app[KEY_HASS]
        benutzer = request.get("hass_user")
        if benutzer is None or not benutzer.is_admin:
            raise web.HTTPForbidden(text="Nur für Administratoren.")
        eintrag = next((e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED),
                       None)
        schluessel = schluessel_aus_datei_id(dok_id)
        bekannt = eintrag is not None and schluessel is not None and schluessel.startswith("drive:") and (
            schluessel in eintrag.runtime_data.daten["belege"])
        if not bekannt:
            raise web.HTTPNotFound(text="Dokument unbekannt.")
        zugang = quellen.webdav_zugang(hass, eintrag.runtime_data.opt.get(CONF_WEBDAV))
        if not zugang:
            raise web.HTTPServiceUnavailable(text="Synology Drive (WebDAV) ist nicht eingerichtet.")
        pfad = schluessel.split(":", 1)[1]
        try:
            inhalt = await quellen.webdav_datei(hass, zugang, pfad)
        except (quellen.QuellenFehler, TimeoutError, OSError) as err:
            raise web.HTTPBadGateway(text=str(err)) from err
        name = pfad.rsplit("/", 1)[-1]
        return web.Response(
            body=inhalt, content_type=mimetypes.guess_type(name)[0] or "application/octet-stream",
            headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(name)}", "Cache-Control": "private, no-store"},
        )
