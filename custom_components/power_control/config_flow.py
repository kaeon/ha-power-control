"""Config and options flow: everything is chosen from the Home Assistant UI."""

from __future__ import annotations

from typing import Any, Final

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TimeSelector,
)

from .const import (
    ALL_EVENTS,
    CONF_CANCEL_DELAY,
    CONF_CONTRACT_KW,
    CONF_EVENTS,
    CONF_LOAD_SENSORS,
    CONF_LOADS,
    CONF_METER,
    CONF_MIN_ACTIVE_W,
    CONF_NO_RESTORE,
    CONF_NOTIFY_ONLY_HOME,
    CONF_NOTIFY_PRESENCE,
    CONF_NOTIFY_SERVICES,
    CONF_RESTORE_DELAY,
    CONF_SHED_INTERVAL,
    CONF_TTS_ENTITY,
    CONF_URGENT_DELAY,
    CONF_VOICE_END,
    CONF_VOICE_PLAYERS,
    CONF_VOICE_START,
    CONF_WARNING_MINUTES,
    DEFAULT_CANCEL_DELAY,
    DEFAULT_CONTRACT_KW,
    DEFAULT_MIN_ACTIVE_W,
    DEFAULT_RESTORE_DELAY,
    DEFAULT_SHED_INTERVAL,
    DEFAULT_URGENT_DELAY,
    DEFAULT_VOICE_END,
    DEFAULT_VOICE_START,
    DEFAULT_WARNING_MINUTES,
    DOMAIN,
    LOAD_DOMAINS,
    PROTECTION_DEFAULTS,
    CONF_LOAD_PROTECTION,
    CONF_GROUP_VOICE,
    PRESENCE_DOMAINS,
)
from .engine import auto_power_sensor, backup_store
from .notifier import auto_presence

CONF_RESTORE: Final = "restore_previous"

# Any sensor: some integrations do not set device_class "power" on their sensors
POWER_SENSOR = EntitySelector(EntitySelectorConfig(filter=[{"domain": "sensor"}]))


def _number(minimum: float, maximum: float, step: float, unit: str) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(min=minimum, max=maximum, step=step, unit_of_measurement=unit, mode=NumberSelectorMode.BOX)
    )


def default_options() -> dict[str, Any]:
    return {
        CONF_LOADS: [],
        CONF_LOAD_SENSORS: {},
        CONF_LOAD_PROTECTION: {},
        CONF_GROUP_VOICE: True,
        CONF_NO_RESTORE: [],
        CONF_NOTIFY_SERVICES: [],
        CONF_NOTIFY_ONLY_HOME: True,
        CONF_NOTIFY_PRESENCE: {},
        CONF_VOICE_PLAYERS: [],
        CONF_VOICE_START: DEFAULT_VOICE_START,
        CONF_VOICE_END: DEFAULT_VOICE_END,
        CONF_EVENTS: list(ALL_EVENTS),
    }


class PowerControlConfigFlow(ConfigFlow, domain=DOMAIN):
    """First setup: the house meter and the contract power."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        # Configuration of a previous installation (removed and added again)
        store = backup_store(self.hass)
        backup = await store.async_load() or {}
        previous = backup.get("options") if isinstance(backup.get("options"), dict) else None
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {k: v for k, v in user_input.items() if k != CONF_RESTORE}
            if self.hass.states.get(data[CONF_METER]) is None:
                errors[CONF_METER] = "meter_not_found"
            else:
                options = default_options()
                if previous and user_input.get(CONF_RESTORE):
                    # the meter just chosen wins over the one saved in the advanced settings
                    options.update({k: v for k, v in previous.items() if k != CONF_METER})
                else:
                    await store.async_save({"fresh": True})  # start from scratch, thresholds included
                return self.async_create_entry(title="Power Control", data=data, options=options)
        fields: dict[Any, Any] = {
            vol.Required(CONF_METER): POWER_SENSOR,
            vol.Required(CONF_CONTRACT_KW, default=DEFAULT_CONTRACT_KW): _number(1, 50, 0.5, "kW"),
        }
        suggested = user_input
        if previous:
            fields[vol.Required(CONF_RESTORE, default=True)] = BooleanSelector()
            if suggested is None and isinstance(backup.get("data"), dict):
                suggested = {**backup["data"], CONF_METER: previous.get(CONF_METER) or backup["data"].get(CONF_METER)}
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), suggested),
            errors=errors,
            description_placeholders={"loads": str(len(previous.get(CONF_LOADS) or [])) if previous else "0"},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> PowerControlOptionsFlow:
        return PowerControlOptionsFlow()


def _notify_services(hass: HomeAssistant, selected: list[str]) -> list[SelectOptionDict]:
    services = set(hass.services.async_services().get("notify", {})) - {"send_message"}
    services |= set(selected)  # keep a phone that is offline right now
    ordered = sorted(services, key=lambda s: (not s.startswith("mobile_app_"), s))
    return [SelectOptionDict(value=s, label=f"notify.{s}") for s in ordered]


class PowerControlOptionsFlow(OptionsFlow):
    """Settings menu: loads and their order, power sensors, notifications, advanced."""

    def __init__(self) -> None:
        self._options: dict[str, Any] | None = None
        self._sensor_keys: dict[str, str] = {}

    @property
    def options(self) -> dict[str, Any]:
        if self._options is None:
            self._options = {**default_options(), **self.config_entry.options}
        return self._options

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init", menu_options=["loads", "sensors", "protection", "notifications", "presence", "advanced"]
        )

    def _async_save(self) -> ConfigFlowResult:
        """Every section is saved as soon as it is confirmed: closing the dialog loses nothing."""
        return self.async_create_entry(data=self.options)

    # -------------------------------------------------------------- loads
    async def async_step_loads(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            loads = list(dict.fromkeys(user_input.get(CONF_LOADS, [])))
            self.options[CONF_LOADS] = loads
            self.options[CONF_LOAD_SENSORS] = {
                k: v for k, v in self.options.get(CONF_LOAD_SENSORS, {}).items() if k in loads
            }
            self.options[CONF_NO_RESTORE] = [e for e in self.options.get(CONF_NO_RESTORE, []) if e in loads]
            self.options[CONF_LOAD_PROTECTION] = {
                k: v for k, v in self.options.get(CONF_LOAD_PROTECTION, {}).items() if k in loads
            }
            return self._async_save()
        schema = vol.Schema(
            {
                vol.Optional(CONF_LOADS): EntitySelector(
                    EntitySelectorConfig(filter=[{"domain": LOAD_DOMAINS}], multiple=True, reorder=True)
                )
            }
        )
        return self.async_show_form(
            step_id="loads", data_schema=self.add_suggested_values_to_schema(schema, self.options)
        )

    # -------------------------------------------------------------- sensors
    async def async_step_sensors(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        loads: list[str] = self.options.get(CONF_LOADS, [])
        if not loads:
            return self.async_abort(reason="no_loads")
        if user_input is not None:
            self.options[CONF_LOAD_SENSORS] = {
                entity: user_input[key] for key, entity in self._sensor_keys.items() if user_input.get(key)
            }
            self.options[CONF_NO_RESTORE] = [e for e in user_input.get(CONF_NO_RESTORE, []) if e in loads]
            return self._async_save()

        chosen = self.options.get(CONF_LOAD_SENSORS, {})
        fields: dict[Any, Any] = {}
        suggested: dict[str, Any] = {CONF_NO_RESTORE: self.options.get(CONF_NO_RESTORE, [])}
        self._sensor_keys = {}
        auto_lines = []
        for order, entity in enumerate(loads, start=1):
            state = self.hass.states.get(entity)
            name = state.name if state else entity
            key = f"{order}. {name} ({entity})"
            self._sensor_keys[key] = entity
            fields[vol.Optional(key)] = POWER_SENSOR
            if chosen.get(entity):
                suggested[key] = chosen[entity]
            auto = auto_power_sensor(self.hass, entity)
            auto_lines.append(f"- {name}: {auto or '—'}")
        fields[vol.Optional(CONF_NO_RESTORE)] = EntitySelector(
            EntitySelectorConfig(include_entities=loads, multiple=True)
        )
        return self.async_show_form(
            step_id="sensors",
            data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), suggested),
            description_placeholders={"auto": "\n".join(auto_lines)},
        )

    # -------------------------------------------------------------- per-load protection
    async def async_step_protection(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        loads = self.options.get(CONF_LOADS, [])
        if not loads:
            return self.async_abort(reason="no_loads")
        # Stable entity-ID keys; labels include the unit and setting.
        lang = (self.hass.config.language or "en").split("-")[0]
        labels = {
            "nl": ("Verwacht maximumvermogen", "Minimum uitschakeltijd", "Minimum actief vermogen", "Maximum uitschakelingen", "Observatieperiode", "Blokkeringsduur"),
            "it": ("Potenza massima prevista", "Tempo minimo spento", "Potenza minima attiva", "Numero massimo di distacchi", "Finestra di osservazione", "Durata del blocco"),
        }.get(lang, ("Expected maximum power", "Minimum off time", "Minimum active power", "Maximum sheds", "Observation window", "Lockout duration"))
        keys = {}
        fields = {}
        suggested = {}
        previous = self.options.get(CONF_LOAD_PROTECTION, {})
        for entity in loads:
            for setting, label, selector in (
                ("expected_w", labels[0], _number(1, 30000, 1, "W")),
                ("min_off_seconds", labels[1], _number(0, 86400, 1, "s")),
                ("min_active_w", labels[2], _number(0, 500, 1, "W")),
                ("flap_max_sheds", labels[3], _number(0, 20, 1, "")),
                ("flap_window_seconds", labels[4], _number(60, 86400, 1, "s")),
                ("flap_block_seconds", labels[5], _number(60, 86400, 1, "s")),
            ):
                key = f"{entity}: {label}"
                keys[key] = (entity, setting)
                fields[vol.Optional(key)] = selector
                if setting in previous.get(entity, {}):
                    suggested[key] = previous[entity][setting]
        if user_input is not None:
            protection = {}
            for key, (entity, setting) in keys.items():
                if key in user_input:
                    protection.setdefault(entity, {})[setting] = user_input[key]
            self.options[CONF_LOAD_PROTECTION] = protection
            return self._async_save()
        return self.async_show_form(
            step_id="protection",
            data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), suggested),
        )

    # -------------------------------------------------------------- notifications
    async def async_step_notifications(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            services = user_input.get(CONF_NOTIFY_SERVICES, [])
            self.options[CONF_NOTIFY_SERVICES] = services
            self.options[CONF_NOTIFY_PRESENCE] = {
                k: v for k, v in self.options.get(CONF_NOTIFY_PRESENCE, {}).items() if k in services
            }
            self.options[CONF_NOTIFY_ONLY_HOME] = user_input.get(CONF_NOTIFY_ONLY_HOME, False)
            self.options[CONF_VOICE_PLAYERS] = user_input.get(CONF_VOICE_PLAYERS, [])
            self.options[CONF_TTS_ENTITY] = user_input.get(CONF_TTS_ENTITY)
            self.options[CONF_VOICE_START] = user_input.get(CONF_VOICE_START, DEFAULT_VOICE_START)
            self.options[CONF_VOICE_END] = user_input.get(CONF_VOICE_END, DEFAULT_VOICE_END)
            self.options[CONF_EVENTS] = user_input.get(CONF_EVENTS, [])
            self.options[CONF_GROUP_VOICE] = user_input.get(CONF_GROUP_VOICE, True)
            return self._async_save()
        selected = self.options.get(CONF_NOTIFY_SERVICES, [])
        schema = vol.Schema(
            {
                vol.Optional(CONF_NOTIFY_SERVICES): SelectSelector(
                    SelectSelectorConfig(
                        options=_notify_services(self.hass, selected), multiple=True, mode=SelectSelectorMode.DROPDOWN
                    )
                ),
                vol.Optional(CONF_NOTIFY_ONLY_HOME): BooleanSelector(),
                vol.Optional(CONF_GROUP_VOICE, default=True): BooleanSelector(),
                vol.Optional(CONF_EVENTS): SelectSelector(
                    SelectSelectorConfig(
                        options=list(ALL_EVENTS), multiple=True, mode=SelectSelectorMode.LIST, translation_key="events"
                    )
                ),
                vol.Optional(CONF_VOICE_PLAYERS): EntitySelector(
                    EntitySelectorConfig(filter=[{"domain": "media_player"}], multiple=True)
                ),
                vol.Optional(CONF_TTS_ENTITY): EntitySelector(EntitySelectorConfig(filter=[{"domain": "tts"}])),
                vol.Optional(CONF_VOICE_START): TimeSelector(),
                vol.Optional(CONF_VOICE_END): TimeSelector(),
            }
        )
        return self.async_show_form(
            step_id="notifications", data_schema=self.add_suggested_values_to_schema(schema, self.options)
        )

    # -------------------------------------------------------------- presence
    async def async_step_presence(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        services: list[str] = self.options.get(CONF_NOTIFY_SERVICES, [])
        if not services:
            return self.async_abort(reason="no_phones")
        keys = {f"notify.{service}": service for service in services}
        if user_input is not None:
            self.options[CONF_NOTIFY_PRESENCE] = {
                service: user_input[key] for key, service in keys.items() if user_input.get(key)
            }
            return self._async_save()
        chosen = self.options.get(CONF_NOTIFY_PRESENCE, {})
        selector = EntitySelector(EntitySelectorConfig(filter=[{"domain": PRESENCE_DOMAINS}]))
        auto_lines = []
        for key, service in keys.items():
            found = auto_presence(self.hass, service)
            auto_lines.append(f"- {key}: {', '.join(found) if found else '—'}")
        return self.async_show_form(
            step_id="presence",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Optional(key): selector for key in keys}),
                {key: chosen[service] for key, service in keys.items() if chosen.get(service)},
            ),
            description_placeholders={"auto": "\n".join(auto_lines)},
        )

    # -------------------------------------------------------------- advanced
    async def async_step_advanced(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self.options.update(user_input)
            return self._async_save()
        defaults = {
            CONF_METER: self.options.get(CONF_METER) or self.config_entry.data[CONF_METER],
            CONF_URGENT_DELAY: DEFAULT_URGENT_DELAY,
            CONF_SHED_INTERVAL: DEFAULT_SHED_INTERVAL,
            CONF_RESTORE_DELAY: DEFAULT_RESTORE_DELAY,
            CONF_CANCEL_DELAY: DEFAULT_CANCEL_DELAY,
            CONF_WARNING_MINUTES: DEFAULT_WARNING_MINUTES,
            CONF_MIN_ACTIVE_W: DEFAULT_MIN_ACTIVE_W,
            **PROTECTION_DEFAULTS,
        }
        current = {k: self.options.get(k, v) for k, v in defaults.items()}
        schema = vol.Schema(
            {
                vol.Required(CONF_METER): POWER_SENSOR,
                vol.Required(CONF_WARNING_MINUTES): _number(0, 60, 1, "min"),
                vol.Required(CONF_URGENT_DELAY): _number(0, 300, 1, "s"),
                vol.Required(CONF_SHED_INTERVAL): _number(0, 300, 1, "s"),
                vol.Required(CONF_RESTORE_DELAY): _number(0, 3600, 5, "s"),
                vol.Required(CONF_CANCEL_DELAY): _number(0, 3600, 5, "s"),
                vol.Required(CONF_MIN_ACTIVE_W): _number(0, 500, 1, "W"),
                vol.Optional("meter_max_age", default=PROTECTION_DEFAULTS["meter_max_age"]): _number(0, 3600, 1, "s"),
                vol.Optional("min_off_seconds", default=PROTECTION_DEFAULTS["min_off_seconds"]): _number(0, 86400, 1, "s"),
                vol.Optional("flap_max_sheds", default=PROTECTION_DEFAULTS["flap_max_sheds"]): _number(0, 20, 1, ""),
                vol.Optional("flap_window_seconds", default=PROTECTION_DEFAULTS["flap_window_seconds"]): _number(60, 86400, 1, "s"),
                vol.Optional("flap_block_seconds", default=PROTECTION_DEFAULTS["flap_block_seconds"]): _number(60, 86400, 1, "s"),
            }
        )
        return self.async_show_form(
            step_id="advanced", data_schema=self.add_suggested_values_to_schema(schema, current)
        )
