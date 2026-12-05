"""UI setup with optional smart plug, source validation and editable options."""

from __future__ import annotations

from typing import Any

import probatio as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector

from .const import (
    CONF_CURRENCY,
    CONF_ENERGY,
    CONF_EXCHANGE_RATE,
    CONF_FILAMENT,
    CONF_PRICE,
    CONF_STATUS,
    CONF_TASK,
    CONF_WEIGHT,
    CURRENCIES,
    DEFAULT_CURRENCY,
    DEFAULT_NAME,
    DOMAIN,
)
from .engine import decimal
from .prices import energy_kwh, parse_rates, source_currency


def form_schema(defaults: dict[str, Any]) -> vol.Schema:
    sensor = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))
    fields: dict = {
        vol.Required("name", default=defaults.get("name", DEFAULT_NAME)): selector.TextSelector(),
        vol.Required(
            CONF_CURRENCY, default=defaults.get(CONF_CURRENCY, DEFAULT_CURRENCY)
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=list(CURRENCIES), mode=selector.SelectSelectorMode.DROPDOWN
            )
        ),
    }
    for key in (CONF_STATUS, CONF_WEIGHT, CONF_PRICE):
        marker = (
            vol.Required(key, default=defaults[key]) if defaults.get(key) else vol.Required(key)
        )
        fields[marker] = sensor
    for key in (CONF_TASK, CONF_ENERGY):
        marker = (
            vol.Optional(key, default=defaults[key]) if defaults.get(key) else vol.Optional(key)
        )
        fields[marker] = sensor
    marker = (
        vol.Required(CONF_FILAMENT, default=defaults[CONF_FILAMENT])
        if CONF_FILAMENT in defaults
        else vol.Required(CONF_FILAMENT)
    )
    fields[marker] = selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0, max=100000, step=0.01, mode=selector.NumberSelectorMode.BOX
        )
    )
    rate_marker = (
        vol.Optional(CONF_EXCHANGE_RATE, default=defaults[CONF_EXCHANGE_RATE])
        if defaults.get(CONF_EXCHANGE_RATE) is not None
        else vol.Optional(CONF_EXCHANGE_RATE)
    )
    fields[rate_marker] = selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0.000000001, step="any", mode=selector.NumberSelectorMode.BOX
        )
    )
    return vol.Schema(fields)


def validate(hass: Any, data: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not data.get("name", "").strip():
        errors["name"] = "invalid_name"
    if data.get(CONF_CURRENCY, DEFAULT_CURRENCY) not in CURRENCIES:
        errors[CONF_CURRENCY] = "invalid_currency"
    for key in (CONF_STATUS, CONF_WEIGHT, CONF_PRICE, CONF_TASK, CONF_ENERGY):
        if data.get(key) and hass.states.get(data[key]) is None:
            errors[key] = "entity_missing"
    status = hass.states.get(data.get(CONF_STATUS, ""))
    if status and status.state.lower() not in {
        "prepare",
        "running",
        "pause",
        "finish",
        "failed",
        "idle",
        "init",
        "slicing",
        "offline",
        "unknown",
        "unavailable",
    }:
        errors[CONF_STATUS] = "invalid_status"
    weight = hass.states.get(data.get(CONF_WEIGHT, ""))
    if weight and weight.attributes.get("unit_of_measurement", "").lower() not in {"g", "kg"}:
        errors[CONF_WEIGHT] = "invalid_weight"
    try:
        decimal(data[CONF_FILAMENT], nonnegative=True)
    except (ValueError, KeyError):
        errors[CONF_FILAMENT] = "invalid_price"
    price = hass.states.get(data.get(CONF_PRICE, ""))
    if price:
        try:
            attrs = dict(price.attributes)
            target = data.get(CONF_CURRENCY, DEFAULT_CURRENCY)
            source = source_currency(attrs)
            rate = data.get(CONF_EXCHANGE_RATE)
            if source != target and rate is None:
                errors[CONF_EXCHANGE_RATE] = "exchange_rate_required"
                parse_rates(attrs, source)
            else:
                parse_rates(attrs, target, rate)
        except (ValueError, TypeError, KeyError):
            errors[CONF_PRICE] = "invalid_price_schedule"
    if data.get(CONF_EXCHANGE_RATE) is not None:
        try:
            if decimal(data[CONF_EXCHANGE_RATE], nonnegative=True) == 0:
                errors[CONF_EXCHANGE_RATE] = "invalid_exchange_rate"
        except ValueError:
            errors[CONF_EXCHANGE_RATE] = "invalid_exchange_rate"
    energy = hass.states.get(data.get(CONF_ENERGY, ""))
    if energy:
        try:
            energy_kwh(energy.state, energy.attributes.get("unit_of_measurement", ""))
        except (ValueError, TypeError):
            errors[CONF_ENERGY] = "invalid_energy"
    if len(
        [
            data[key]
            for key in (CONF_STATUS, CONF_WEIGHT, CONF_PRICE, CONF_TASK, CONF_ENERGY)
            if data.get(key)
        ]
    ) != len(
        {
            data[key]
            for key in (CONF_STATUS, CONF_WEIGHT, CONF_PRICE, CONF_TASK, CONF_ENERGY)
            if data.get(key)
        }
    ):
        errors["base"] = "duplicate_entity"
    return errors


class PrintCostConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> Any:
        errors: dict[str, str] = {}
        defaults = {}
        registry = er.async_get(self.hass)
        statuses = [
            entity.entity_id
            for entity in registry.entities.values()
            if entity.platform == "bambu_lab" and entity.entity_id.endswith("_print_status")
        ]
        if len(statuses) == 1:
            defaults[CONF_STATUS] = statuses[0]
            prefix = statuses[0].removesuffix("_print_status")
            for key, suffix in ((CONF_WEIGHT, "_print_weight"), (CONF_TASK, "_task_name")):
                if self.hass.states.get(prefix + suffix):
                    defaults[key] = prefix + suffix
        if user_input is not None:
            defaults.update(user_input)
            errors = validate(self.hass, user_input)
            if not errors:
                await self.async_set_unique_id(user_input[CONF_STATUS])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=user_input["name"], data=user_input)
        return self.async_show_form(
            step_id="user", data_schema=form_schema(defaults), errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> PrintCostOptionsFlow:
        return PrintCostOptionsFlow()


class PrintCostOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> Any:
        defaults = {**self.config_entry.data, **self.config_entry.options}
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate(self.hass, user_input)
            tracker = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
            if tracker and (
                tracker.ledger.active
                or (
                    tracker.settings.get(CONF_ENERGY)
                    and tracker.ledger.last
                    and not tracker.report(False)["energy_settled"]
                )
            ):
                errors["base"] = "print_in_progress"
            for entry in self.hass.config_entries.async_entries(DOMAIN):
                settings = {**entry.data, **entry.options}
                if (
                    entry.entry_id != self.config_entry.entry_id
                    and settings[CONF_STATUS] == user_input[CONF_STATUS]
                ):
                    errors["base"] = "already_configured"
            defaults.update(user_input)
            if not errors:
                # Explicit empty values let users clear optional fields that were
                # originally selected during initial setup.
                result = {
                    **user_input,
                    CONF_ENERGY: user_input.get(CONF_ENERGY, ""),
                    CONF_TASK: user_input.get(CONF_TASK, ""),
                    CONF_EXCHANGE_RATE: user_input.get(CONF_EXCHANGE_RATE),
                }
                self.hass.config_entries.async_update_entry(
                    self.config_entry, title=user_input["name"], unique_id=user_input[CONF_STATUS]
                )
                return self.async_create_entry(title="", data=result)
        return self.async_show_form(
            step_id="init", data_schema=form_schema(defaults), errors=errors
        )
