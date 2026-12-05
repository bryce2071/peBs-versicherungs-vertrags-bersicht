"""Einrichtung und Optionen: Haushalt, Quellen (Paperless, Synology Drive, Mails), Krypto."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import (
    CONF_DRIVE_ORDNER,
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
    IMAP_DOMAIN,
    KEIN,
    NAME,
    PAPERLESS_DOMAIN,
    STANDARD,
    VERANLAGUNGEN,
    WEBDAV_DOMAIN,
)

HAUSHALT = (CONF_PERSONEN, CONF_VERDIENER, CONF_KINDER, CONF_VERANLAGUNG, CONF_STEUERBERATER, CONF_WOHNFLAECHE,
            CONF_WOHNEIGENTUM)
QUELLEN = (CONF_PAPERLESS, CONF_PAPERLESS_SUCHE, CONF_WEBDAV, CONF_DRIVE_ORDNER, CONF_IMAP, CONF_INTERVALL)
KRYPTO = (CONF_KRYPTO_BESTAND, CONF_KRYPTO_KURS, CONF_KRYPTO_WAEHRUNG, CONF_SPARPLAN)
ENTITAETEN = {CONF_KRYPTO_BESTAND, CONF_KRYPTO_KURS, CONF_KRYPTO_WAEHRUNG}


def _eintraege(hass: HomeAssistant, domain: str) -> list[selector.SelectOptionDict]:
    optionen = [selector.SelectOptionDict(value=e.entry_id, label=e.title or domain)
                for e in hass.config_entries.async_entries(domain)]
    return [selector.SelectOptionDict(value="", label="automatisch"), *optionen,
            selector.SelectOptionDict(value=KEIN, label="nicht verwenden")]


def vorschlaege(hass: HomeAssistant) -> dict[str, Any]:
    """Coinbase-Sensoren, Personen und Gmail-Zugang erkennen."""
    v: dict[str, Any] = {}
    ids = hass.states.async_entity_ids("sensor")
    bestand = [e for e in ids if e.startswith("sensor.coinbase_") and e.endswith("_wallet")]
    if bestand:
        v[CONF_KRYPTO_BESTAND] = "sensor.coinbase_btc_wallet" if "sensor.coinbase_btc_wallet" in bestand else bestand[0]
        waehrung = v[CONF_KRYPTO_BESTAND].removeprefix("sensor.coinbase_").removesuffix("_wallet")
        if f"sensor.{waehrung}_exchange_rate" in ids:
            v[CONF_KRYPTO_KURS] = f"sensor.{waehrung}_exchange_rate"
        # Kurs in US-Dollar (Coinbase-Konto in USD) → Dollar je Euro
        if "sensor.eur_exchange_rate" in ids:
            v[CONF_KRYPTO_WAEHRUNG] = "sensor.eur_exchange_rate"
    personen = hass.states.async_entity_ids("person")
    if personen:
        v[CONF_PERSONEN] = sorted(personen)
    return v


def _schema(hass: HomeAssistant, felder: tuple[str, ...], werte: dict[str, Any]) -> vol.Schema:
    s: dict[Any, Any] = {}
    for f in felder:
        standard = werte.get(f, STANDARD.get(f))
        if f in (CONF_PERSONEN, CONF_VERDIENER):
            sel = selector.EntitySelector(selector.EntitySelectorConfig(domain="person", multiple=True))
        elif f == CONF_VERANLAGUNG:
            sel = selector.SelectSelector(selector.SelectSelectorConfig(options=list(VERANLAGUNGEN),
                                                                        translation_key="veranlagung"))
        elif f in (CONF_STEUERBERATER, CONF_WOHNEIGENTUM):
            sel = selector.BooleanSelector()
        elif f == CONF_KINDER:
            sel = selector.NumberSelector(selector.NumberSelectorConfig(min=0, max=12, step=1,
                                                                        mode=selector.NumberSelectorMode.BOX))
        elif f == CONF_WOHNFLAECHE:
            sel = selector.NumberSelector(selector.NumberSelectorConfig(min=0, max=2000, step=1, unit_of_measurement="m²",
                                                                        mode=selector.NumberSelectorMode.BOX))
        elif f == CONF_SPARPLAN:
            sel = selector.NumberSelector(selector.NumberSelectorConfig(min=0, max=100000, step=1, unit_of_measurement="€",
                                                                        mode=selector.NumberSelectorMode.BOX))
        elif f == CONF_INTERVALL:
            sel = selector.NumberSelector(selector.NumberSelectorConfig(min=1, max=168, step=1, unit_of_measurement="h",
                                                                        mode=selector.NumberSelectorMode.BOX))
        elif f in (CONF_PAPERLESS, CONF_WEBDAV, CONF_IMAP):
            domain = {CONF_PAPERLESS: PAPERLESS_DOMAIN, CONF_WEBDAV: WEBDAV_DOMAIN, CONF_IMAP: IMAP_DOMAIN}[f]
            sel = selector.SelectSelector(selector.SelectSelectorConfig(options=_eintraege(hass, domain),
                                                                        mode=selector.SelectSelectorMode.DROPDOWN))
        elif f in ENTITAETEN:
            sel = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))
        else:
            sel = selector.TextSelector(selector.TextSelectorConfig(multiline=f in (CONF_PAPERLESS_SUCHE,
                                                                                     CONF_DRIVE_ORDNER)))
        if f in ENTITAETEN and not standard:
            s[vol.Optional(f)] = sel
        else:
            s[vol.Optional(f, default=standard if standard is not None else "")] = sel
    return vol.Schema(s)


def _bereinigen(felder: tuple[str, ...], eingabe: dict[str, Any], alt: dict[str, Any]) -> dict[str, Any]:
    aus = dict(alt)
    for f in felder:
        wert = eingabe.get(f)
        if f in (CONF_KINDER, CONF_INTERVALL):
            aus[f] = int(wert or STANDARD[f])
        elif f in (CONF_WOHNFLAECHE, CONF_SPARPLAN):
            aus[f] = float(wert or 0)
        elif f in (CONF_PERSONEN, CONF_VERDIENER):
            aus[f] = list(wert or [])
        elif f in (CONF_STEUERBERATER, CONF_WOHNEIGENTUM):
            aus[f] = bool(wert)
        else:
            aus[f] = wert or ""
    return aus


class VersicherungenConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._daten: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            self._daten = _bereinigen(HAUSHALT, user_input, {**STANDARD, **vorschlaege(self.hass)})
            return await self.async_step_quellen()
        return self.async_show_form(step_id="user",
                                    data_schema=_schema(self.hass, HAUSHALT, {**STANDARD, **vorschlaege(self.hass)}))

    async def async_step_quellen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._daten = _bereinigen(QUELLEN, user_input, self._daten)
            return await self.async_step_krypto()
        return self.async_show_form(step_id="quellen", data_schema=_schema(self.hass, QUELLEN, self._daten))

    async def async_step_krypto(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            daten = _bereinigen(KRYPTO, user_input, self._daten)
            return self.async_create_entry(title=NAME, data={}, options=daten)
        return self.async_show_form(step_id="krypto", data_schema=_schema(self.hass, KRYPTO, self._daten))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return VersicherungenOptionsFlow()


class VersicherungenOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["haushalt", "quellen", "krypto"])

    async def _abschnitt(self, name: str, felder: tuple[str, ...], user_input: dict[str, Any] | None
                         ) -> ConfigFlowResult:
        alt = {**STANDARD, **(self.config_entry.options or {})}
        if user_input is not None:
            return self.async_create_entry(data=_bereinigen(felder, user_input, alt))
        return self.async_show_form(step_id=name, data_schema=_schema(self.hass, felder, alt))

    async def async_step_haushalt(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._abschnitt("haushalt", HAUSHALT, user_input)

    async def async_step_quellen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._abschnitt("quellen", QUELLEN, user_input)

    async def async_step_krypto(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._abschnitt("krypto", KRYPTO, user_input)
