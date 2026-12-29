"""Manual, explicitly confirmed schedule changes only."""

import re

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import DOMAIN, api
from .plan import DAYS, Plan


def fingerprint(pin):
    return ":".join(pin[i : i + 2].upper() for i in range(0, len(pin), 2))


def trust_form(flow, cfg, previous=None):
    labels = {
        "address": f"{cfg['host']}:{cfg['port']}",
        "fingerprint": fingerprint(cfg["pin"]),
    }
    if previous:
        labels["previous"] = fingerprint(previous)
    return flow.async_show_form(
        step_id="certificate",
        description_placeholders=labels,
        data_schema=vol.Schema({vol.Required("trust", default=False): bool}),
    )


class Setup(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Editor()

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            host = user_input["host"].strip().lower()
            port = user_input["port"]
            if not re.fullmatch(r"[a-z0-9._-]+", host):
                errors["base"] = "format"
            else:
                await self.async_set_unique_id(f"{host}:{port}")
                self._abort_if_unique_id_configured()
                try:
                    pin = await self.hass.async_add_executor_job(
                        api.connect, host, port
                    )
                except api.ERRORS:
                    errors["base"] = "connection"
                else:
                    self.pending = {"host": host, "port": port, "pin": pin}
                    self.trusted = False
                    return await self.async_step_certificate()
        return self.async_show_form(
            step_id="user",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required("host", default="fritz.box"): str,
                    vol.Required("port", default=443): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=65535)
                    ),
                }
            ),
        )

    async def async_step_certificate(self, user_input=None):
        if user_input is None:
            return trust_form(self, self.pending)
        if user_input.get("trust") is not True:
            return self.async_abort(reason="cancelled")
        self.trusted = True
        return await self.async_step_credentials()

    async def async_step_credentials(self, user_input=None):
        if not getattr(self, "trusted", False):
            return self.async_abort(reason="cancelled")
        errors = {}
        if user_input is not None:
            cfg = {
                **self.pending,
                "user": user_input["user"],
                "password": user_input["password"],
            }
            try:
                choices = await self.hass.async_add_executor_job(api.devices, cfg)
            except api.Problem as exc:
                if str(exc) == "certificate_changed":
                    self.trusted = False
                    return self.async_abort(reason="pin_changed")
                errors["base"] = "login"
            except api.ERRORS:
                errors["base"] = "connection"
            else:
                if choices:
                    return self.async_create_entry(title=cfg["host"], data=cfg)
                errors["base"] = "empty"
        return self.async_show_form(
            step_id="credentials",
            errors=errors,
            description_placeholders={"host": self.pending["host"]},
            data_schema=vol.Schema(
                {
                    vol.Required("user"): str,
                    vol.Required("password"): selector.TextSelector(
                        {"type": selector.TextSelectorType.PASSWORD}
                    ),
                }
            ),
        )


class Editor(config_entries.OptionsFlow):
    async def async_step_certificate(self, user_input=None):
        if user_input is None:
            return trust_form(self, self.pending, self.previous)
        if user_input.get("trust") is not True:
            return self.async_abort(reason="cancelled")
        entry = self.config_entry
        if entry.state != config_entries.ConfigEntryState.LOADED:
            return self.async_abort(reason="connection")
        async with entry.runtime_data:
            if entry.data != self.snapshot:
                return self.async_abort(reason="changed")
            cfg = {**entry.data, "pin": self.pending["pin"]}
            try:
                choices = await self.hass.async_add_executor_job(api.devices, cfg)
            except api.ERRORS:
                return self.async_abort(reason="connection")
            if not choices:
                return self.async_abort(reason="empty")
            if entry.data != self.snapshot:
                return self.async_abort(reason="changed")
            self.hass.config_entries.async_update_entry(entry, data=cfg)
        return self.async_create_entry(title="", data=dict(entry.options))

    async def async_step_init(self, user_input=None):
        if user_input is None:
            try:
                self.choices = await self.hass.async_add_executor_job(
                    api.devices, self.config_entry.data
                )
            except api.Problem as exc:
                if str(exc) != "certificate_changed":
                    return self.async_abort(reason="connection")
                self.snapshot = dict(self.config_entry.data)
                host, port = self.snapshot["host"], self.snapshot["port"]
                self.previous = self.snapshot["pin"]
                try:
                    pin = await self.hass.async_add_executor_job(
                        api.connect, host, port
                    )
                except api.ERRORS:
                    return self.async_abort(reason="connection")
                if pin == self.previous:
                    return self.async_abort(reason="connection")
                self.pending = {"host": host, "port": port, "pin": pin}
                return await self.async_step_certificate()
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
        except api.PlanError as exc:
            return self.async_abort(
                reason="unsupported", description_placeholders={"field": exc.field}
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
            except api.PlanError as exc:
                return self.async_abort(
                    reason="unsupported", description_placeholders={"field": exc.field}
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
