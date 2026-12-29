"""Manual, explicitly confirmed schedule changes only."""

import re

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import DOMAIN, api
from .plan import DAYS, Plan


class Setup(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Editor()

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            cfg = dict(user_input)
            cfg["pin"] = re.sub("[: ]", "", cfg["pin"]).lower()
            cfg["host"] = cfg["host"].strip().lower()
            if not re.fullmatch(r"[a-z0-9._-]+", cfg["host"]) or not re.fullmatch(
                "[0-9a-f]{64}", cfg["pin"]
            ):
                errors["base"] = "format"
            else:
                await self.async_set_unique_id(f"{cfg['host']}:{cfg['port']}")
                self._abort_if_unique_id_configured()
                try:
                    choices = await self.hass.async_add_executor_job(api.devices, cfg)
                    if not choices:
                        errors["base"] = "empty"
                    else:
                        return self.async_create_entry(title=cfg["host"], data=cfg)
                except api.Problem as exc:
                    errors["base"] = (
                        "pin" if str(exc) == "certificate_changed" else "login"
                    )
                except api.ERRORS:
                    errors["base"] = "connection"
        return self.async_show_form(
            step_id="user",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required("host", default="fritz.box"): str,
                    vol.Required("port", default=443): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=65535)
                    ),
                    vol.Required("pin"): str,
                    vol.Required("user"): str,
                    vol.Required("password"): selector.TextSelector(
                        {"type": selector.TextSelectorType.PASSWORD}
                    ),
                }
            ),
        )


class Editor(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is None:
            try:
                self.choices = await self.hass.async_add_executor_job(
                    api.devices, self.config_entry.data
                )
            except api.ERRORS:
                return self.async_abort(reason="connection")
            if not self.choices:
                return self.async_abort(reason="empty")
            return self.async_show_form(
                step_id="init",
                data_schema=vol.Schema(
                    {
                        vol.Required("uid"): vol.In(
                            {k: f"{v} ({k})" for k, v in self.choices.items()}
                        )
                    }
                ),
            )
        self.uid = user_input["uid"]
        self.name = self.choices[self.uid]
        try:
            self.old = await self.hass.async_add_executor_job(
                api.transact, self.config_entry.data, self.uid, self.name
            )
        except api.Problem as exc:
            return self.async_abort(
                reason=str(exc)
                if str(exc) in ("access", "unsupported", "changed")
                else "connection"
            )
        except api.ERRORS:
            return self.async_abort(reason="connection")
        return await self.async_step_edit()

    async def async_step_edit(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                self.new = Plan.parse(user_input)
            except ValueError:
                errors["base"] = "invalid"
            else:
                if self.old == self.new:
                    return self.async_abort(reason="unchanged")
                return await self.async_step_confirm()
        fields = user_input or self.old.fields()
        schema = {vol.Required(k, default=fields[k]): str for k in DAYS}
        for k in ("comfort", "reduced"):
            schema[vol.Required(k, default=fields[k])] = selector.NumberSelector(
                {
                    "min": 8,
                    "max": 28,
                    "step": 0.5,
                    "mode": selector.NumberSelectorMode.BOX,
                    "unit_of_measurement": "°C",
                }
            )
        return self.async_show_form(
            step_id="edit",
            data_schema=vol.Schema(schema),
            errors=errors,
            description_placeholders={"name": self.name},
        )

    async def async_step_confirm(self, user_input=None):
        if user_input is None:
            a, b = self.old.fields(), self.new.fields()
            diff = "\n".join(
                f"- **{k.upper()}** {a[k]} → {b[k]}" for k in a if a[k] != b[k]
            )
            return self.async_show_form(
                step_id="confirm",
                data_schema=vol.Schema({vol.Required("save", default=False): bool}),
                description_placeholders={"name": self.name, "changes": diff},
            )
        if user_input.get("save") is not True:
            return self.async_abort(reason="cancelled")
        entry = self.config_entry
        if entry.state != config_entries.ConfigEntryState.LOADED:
            return self.async_abort(reason="connection")
        async with entry.runtime_data:
            try:
                await self.hass.async_add_executor_job(
                    api.transact, entry.data, self.uid, self.name, self.old, self.new
                )
            except api.Problem as exc:
                return self.async_abort(
                    reason=str(exc)
                    if str(exc) in ("access", "unsupported", "changed", "verification")
                    else "connection"
                )
            except api.ERRORS:
                return self.async_abort(reason="verification")
        return self.async_create_entry(title="", data=dict(entry.options))
