"""Manual, explicitly confirmed schedule changes only."""

import re

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import DOMAIN, api
from .plan import DAYS, Plan, clock


def choices(options, multiple=False):
    return selector.SelectSelector(
        {
            "options": [{"value": v, "label": label} for v, label in options.items()],
            "mode": "list",
            "multiple": multiple,
        }
    )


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
        self.new = self.old
        self.de = str(self.hass.config.language).startswith("de")
        self.labels = dict(
            zip(
                DAYS,
                (
                    "Montag",
                    "Dienstag",
                    "Mittwoch",
                    "Donnerstag",
                    "Freitag",
                    "Samstag",
                    "Sonntag",
                )
                if self.de
                else (
                    "Monday",
                    "Tuesday",
                    "Wednesday",
                    "Thursday",
                    "Friday",
                    "Saturday",
                    "Sunday",
                ),
                strict=True,
            )
        )
        self.labels.update(
            comfort=self.tr("Komfort", "Comfort"),
            reduced="Eco",
            adaptive=self.tr("Adaptiver Heizbeginn", "Adaptive heating"),
        )
        return await self.async_step_edit()

    def tr(self, de, en):
        return de if self.de else en

    def display(self, key, value):
        if key == "adaptive":
            if value is None:
                return self.tr("Nicht verfügbar", "Unavailable")
            return self.tr("Ein", "On") if value else self.tr("Aus", "Off")
        if key in DAYS:
            return value if value != "-" else self.tr("Ganztägig Eco", "Eco all day")
        return (f"{value:g}".replace(".", ",") if self.de else f"{value:g}") + " °C"

    def overview(self, days):
        fields = self.new.fields()
        return "\n".join(
            f"- **{self.labels[k]}** · {self.display(k, fields[k])}" for k in days
        )

    async def async_step_edit(self, user_input=None):
        if user_input is not None:
            action = user_input["action"]
            if action == "preview" and self.new != self.old:
                return await self.async_step_confirm()
            if action == "temperatures":
                return await self.async_step_temperatures()
            if action in DAYS:
                self.day = action
                return await self.async_step_day()
        fields = self.new.fields()
        options = {}
        if self.new != self.old:
            options["preview"] = self.tr("Änderungen prüfen", "Review changes")
        options.update({d: self.labels[d] for d in DAYS})
        options["temperatures"] = self.tr(
            "Temperaturen & Heizbeginn", "Temperatures & adaptive heating"
        )
        return self.async_show_form(
            step_id="edit",
            data_schema=vol.Schema({vol.Required("action"): choices(options)}),
            description_placeholders={
                "name": self.name,
                "week": self.overview(DAYS),
                "adaptive": self.display("adaptive", self.new.adaptive),
                "comfort": self.display("comfort", fields["comfort"]),
                "eco": self.display("reduced", fields["reduced"]),
            },
        )

    def periods(self):
        value = self.new.fields()[self.day]
        return [] if value == "-" else value.split(", ")

    async def async_step_day(self, user_input=None):
        periods = self.periods()
        if user_input is not None:
            action = user_input["action"]
            if action == "week":
                return await self.async_step_edit()
            if action == "copy":
                return await self.async_step_copy()
            self.index = None if action == "add" else int(action)
            return await self.async_step_period()
        options = {str(i): p for i, p in enumerate(periods)}
        options.update(
            add=self.tr("＋ Komfortzeit hinzufügen", "＋ Add comfort period"),
            copy=self.tr("Tag kopieren", "Copy day"),
            week=self.tr("Zur Wochenübersicht", "Back to week"),
        )
        return self.async_show_form(
            step_id="day",
            description_placeholders={
                "day": self.labels[self.day],
                "name": self.name,
                "times": self.display(self.day, self.new.fields()[self.day]),
            },
            data_schema=vol.Schema({vol.Required("action"): choices(options)}),
        )

    async def async_step_copy(self, user_input=None):
        fields = self.new.fields()
        targets = {d: self.labels[d] for d in DAYS if d != self.day}
        errors = {}
        if user_input is not None:
            selected = user_input.get("targets", [])
            if not selected:
                return await self.async_step_day()
            if any(k not in targets for k in selected):
                errors["base"] = "invalid"
            else:
                try:
                    self.new = Plan.parse(
                        {**fields, **dict.fromkeys(selected, fields[self.day])}
                    )
                except ValueError:
                    errors["base"] = "invalid"
                else:
                    return await self.async_step_edit()
        return self.async_show_form(
            step_id="copy",
            description_placeholders={
                "day": self.labels[self.day],
                "times": self.display(self.day, fields[self.day]),
                "name": self.name,
            },
            data_schema=vol.Schema(
                {vol.Optional("targets", default=[]): choices(targets, multiple=True)}
            ),
            errors=errors,
        )

    async def async_step_period(self, user_input=None):
        periods = self.periods()
        errors = {}
        if user_input is not None:
            if user_input.get("back"):
                return await self.async_step_day()
            current = periods.copy()
            if self.index is not None:
                current.pop(self.index)
            if self.index is None or not user_input.get("delete"):
                start, end = user_input.get("start"), user_input.get("end")
                if not start or not end or start >= end:
                    errors["base"] = "range"
                elif any(
                    start < p.split("-")[1] and end > p.split("-")[0] for p in current
                ):
                    errors["base"] = "overlap"
                else:
                    current.append(f"{start}-{end}")
            if not errors:
                try:
                    self.new = Plan.parse(
                        {**self.new.fields(), self.day: ", ".join(current) or "-"}
                    )
                except ValueError:
                    errors["base"] = "invalid"
                else:
                    return await self.async_step_day()
        defaults = {}
        if self.index is not None:
            defaults["start"], defaults["end"] = periods[self.index].split("-")
        defaults.update(user_input or {})
        schema = {}
        for i, k in enumerate(("start", "end")):
            key = (
                vol.Required(k, default=defaults[k])
                if k in defaults
                else vol.Optional(k)
            )
            schema[key] = selector.SelectSelector(
                {"options": [clock(n) for n in range(i, 96 + i)], "mode": "dropdown"}
            )
        if self.index is not None:
            schema[vol.Optional("delete", default=False)] = bool
        schema[vol.Optional("back", default=False)] = bool
        return self.async_show_form(
            step_id="period",
            description_placeholders={
                "day": self.labels[self.day],
                "times": self.display(self.day, self.new.fields()[self.day]),
            },
            data_schema=vol.Schema(schema),
            errors=errors,
        )

    async def async_step_temperatures(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                self.new = Plan.parse(
                    {
                        **self.new.fields(),
                        "comfort": user_input["comfort"],
                        "reduced": user_input["reduced"],
                        "adaptive": user_input.get("adaptive", self.new.adaptive)
                        if self.old.adaptive is not None
                        else None,
                    }
                )
            except ValueError:
                errors["base"] = "invalid"
            else:
                return await self.async_step_edit()
        schema = {}
        for k in ("comfort", "reduced"):
            schema[vol.Required(k, default=getattr(self.new, k))] = (
                selector.NumberSelector(
                    {
                        "min": 8,
                        "max": 28,
                        "step": 0.5,
                        "mode": selector.NumberSelectorMode.BOX,
                        "unit_of_measurement": "°C",
                    }
                )
            )
        if self.old.adaptive is not None:
            schema[vol.Required("adaptive", default=self.new.adaptive)] = bool
        return self.async_show_form(
            step_id="temperatures",
            data_schema=vol.Schema(schema),
            errors=errors,
            description_placeholders={"name": self.name},
        )

    async def async_step_confirm(self, user_input=None):
        if user_input is None:
            a, b = self.old.fields(), self.new.fields()
            diff = "\n".join(
                f"- **{self.labels[k]}** {self.display(k, a[k])} → {self.display(k, b[k])}"
                for k in a
                if a[k] != b[k]
            )
            return self.async_show_form(
                step_id="confirm",
                data_schema=vol.Schema({vol.Required("save", default=False): bool}),
                description_placeholders={"name": self.name, "changes": diff},
            )
        if user_input.get("save") is not True:
            return await self.async_step_edit()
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
