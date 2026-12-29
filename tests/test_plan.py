import unittest
from unittest.mock import MagicMock, patch

from custom_components.fritz_smart_control_plus import api
from custom_components.fritz_smart_control_plus.plan import DAYS, Plan


def plan(**kw):
    return Plan.parse(
        {
            **dict.fromkeys(DAYS, "-"),
            "mon": "05:30-08:00",
            "comfort": 20,
            "reduced": 18,
            **kw,
        }
    )


def unit(p):
    return {
        "UID": "test 1",
        "name": "Test",
        "unitType": "avmThermostat",
        "isConnected": True,
        "isGroupUnit": False,
        "timer": {"timerMode": "weekly", "weekly": p.events()},
        "interfaces": {
            "thermostatInterface": {
                k + "Temperature": {"mode": "temperature", "celsius": getattr(p, k)}
                for k in ("comfort", "reduced")
            }
        },
    }


class Plans(unittest.TestCase):
    def test_roundtrip(self):
        for p in (
            plan(),
            plan(mon="00:00-06:00", sun="22:00-24:00"),
            plan(**dict.fromkeys(DAYS, "00:00-24:00")),
            plan(sun="23:45-24:00"),
        ):
            self.assertEqual(Plan.read(unit(p)), p)
            self.assertEqual(Plan.parse(p.fields()), p)
        self.assertEqual(
            plan().events(),
            [
                {"time": 330, "temperaturePreset": "comfort"},
                {"time": 480, "temperaturePreset": "reduced"},
            ],
        )

    def test_invalid(self):
        for s in (
            "-",
            "06:05-07:00",
            "04:00-03:00",
            "04:00-07:00,05:00-08:00",
            "00:00-01:00,02:00-03:00,04:00-05:00,06:00-07:00,08:00-09:00",
        ):
            with self.assertRaises(ValueError):
                plan(mon=s)

    def test_presets(self):
        self.assertEqual(
            plan().patch(plan(comfort=22)),
            {
                "interfaces": {
                    "thermostatInterface": {
                        "comfortTemperature": {"mode": "temperature", "celsius": 22}
                    }
                }
            },
        )
        for t in (29, 19.1, 17):
            with self.assertRaises(ValueError):
                plan(comfort=t)

    def run_box(self, results):
        self.call = MagicMock(side_effect=results)
        with patch.object(api, "session") as session:
            session.return_value.__enter__.return_value = self.call
            return api.transact({}, "test 1", "Test", plan(), plan(mon="05:30-06:00"))

    def test_changed(self):
        for u in (
            unit(plan(comfort=21)),
            dict(unit(plan()), groupUid="group"),
            dict(unit(plan()), timer={"timerMode": "disabled"}),
        ):
            with self.assertRaises(api.Problem):
                self.run_box([u])
            self.assertEqual(self.call.call_count, 1)

    def test_write(self):
        new = plan(mon="05:30-06:00")
        self.assertEqual(self.run_box([unit(plan()), None, unit(new)]), new)
        self.assertEqual(
            self.call.call_args_list[1].args,
            ("configuration/units/test%201", {"timer": unit(new)["timer"]}),
        )
        self.assertEqual(self.call.call_count, 3)

    def test_uncertain(self):
        for results in (
            [unit(plan()), TimeoutError()],
            [unit(plan()), None, unit(plan())],
        ):
            with self.assertRaisesRegex(api.Problem, "verification"):
                self.run_box(results)
            self.assertEqual(sum(len(c.args) == 2 for c in self.call.call_args_list), 1)


class Forms(unittest.IsolatedAsyncioTestCase):
    async def test_preview_cancel_and_confirm(self):
        import asyncio
        from types import SimpleNamespace

        from homeassistant.config_entries import ConfigEntryState

        from custom_components.fritz_smart_control_plus.config_flow import Editor, Setup

        setup = Setup()
        setup.handler = "test"
        self.assertEqual((await setup.async_step_user())["step_id"], "user")
        for save in (False, True):
            entry = SimpleNamespace(
                data={},
                options={},
                state=ConfigEntryState.LOADED,
                runtime_data=asyncio.Lock(),
            )
            flow = Editor()
            flow.handler = "test"
            flow.hass = MagicMock()
            flow.hass.config_entries.async_get_known_entry.return_value = entry
            flow.hass.async_add_executor_job = asyncio.to_thread
            with (
                patch.object(api, "devices", return_value={"test 1": "Test"}),
                patch.object(api, "transact", return_value=plan()) as transaction,
            ):
                self.assertEqual((await flow.async_step_init())["step_id"], "init")
                edit = await flow.async_step_init({"uid": "test 1"})
                self.assertEqual(edit["step_id"], "edit")
                self.assertIn("05:30-08:00", edit["description_placeholders"]["week"])
                await flow.async_step_edit({"action": "mon"})
                await flow.async_step_day({"action": "0"})
                await flow.async_step_period({"start": "05:30", "end": "06:00"})
                await flow.async_step_day({"action": "week"})
                preview = await flow.async_step_edit({"action": "preview"})
                self.assertIn(
                    "05:30-06:00", preview["description_placeholders"]["changes"]
                )
                self.assertEqual(transaction.call_count, 1)
                result = await flow.async_step_confirm({"save": save})
                self.assertEqual(transaction.call_count, 1 + int(save))
                self.assertEqual(result["type"], "create_entry" if save else "form")


class Compatibility(unittest.TestCase):
    def test_normalize(self):
        data = unit(plan())
        data["timer"]["daily"] = []
        data["timer"]["weekly"].reverse()
        data["timer"]["weekly"][0].update(time=480.0, onOff=None)
        self.assertEqual(Plan.read(data), plan())

    def test_no_loss(self):
        for field in ("calendar", "other"):
            data = unit(plan())
            data["timer"][field] = {"enabled": True}
            with self.assertRaisesRegex(ValueError, "timer.extra"):
                Plan.read(data)
        for key, v in (
            ("time", 330.5),
            ("temperaturePreset", "unknown"),
            ("onOff", False),
        ):
            data = unit(plan())
            data["timer"]["weekly"][0][key] = v
            with self.assertRaisesRegex(ValueError, "weekly"):
                Plan.read(data)

    def test_detail_and_no_write(self):
        data = unit(plan())
        del data["interfaces"]["thermostatInterface"]["reducedTemperature"]
        with patch.object(api, "session") as session:
            call = session.return_value.__enter__.return_value
            call.return_value = data
            with self.assertRaises(api.PlanError) as caught:
                api.transact({}, "test 1", "Test", plan(), plan(comfort=22))
            self.assertEqual(caught.exception.field, "missing reducedTemperature")
            self.assertEqual(call.call_count, 1)


class Days(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import asyncio

        from custom_components.fritz_smart_control_plus.config_flow import Editor

        self.f = Editor()
        self.f.handler = "test"
        self.f.hass = MagicMock()
        self.f.hass.config.language = "de"
        self.f.hass.async_add_executor_job = asyncio.to_thread
        self.f.choices = {"x": "Test"}
        with patch.object(
            api, "transact", return_value=plan(tue="08:00-10:00", sun="12:00-13:00")
        ):
            await self.f.async_step_init({"uid": "x"})
        await self.f.async_step_edit({"action": "mon"})

    async def test_copy_all_periods(self):
        f = self.f
        for start, end in [("12:00", "12:45"), ("17:30", "18:00"), ("23:45", "24:00")]:
            form = await f.async_step_day({"action": "add"})
            result = await f.async_step_period(
                form["data_schema"]({"start": start, "end": end})
            )
            self.assertEqual(result["step_id"], "day")
        form = await f.async_step_day({"action": "copy"})
        self.assertEqual(
            (await f.async_step_copy(form["data_schema"]({"targets": ["tue", "thu"]})))[
                "step_id"
            ],
            "edit",
        )
        fields = f.new.fields()
        self.assertEqual(
            fields["mon"], "05:30-08:00, 12:00-12:45, 17:30-18:00, 23:45-24:00"
        )
        self.assertEqual(fields["tue"], fields["mon"])
        self.assertEqual(fields["thu"], fields["mon"])
        self.assertEqual(fields["sun"], "12:00-13:00")
        self.assertEqual(fields["wed"], "-")
        self.assertEqual(f.new.comfort, 20)
        preview = await f.async_step_edit({"action": "preview"})
        self.assertIn("Dienstag", preview["description_placeholders"]["changes"])
        self.assertIn("08:00-10:00", preview["description_placeholders"]["changes"])
        self.assertEqual(
            (await f.async_step_confirm({"save": False}))["step_id"], "edit"
        )
        self.assertEqual(f.new.fields(), fields)

    async def test_overlap_invalid_and_delete(self):
        f = self.f
        await f.async_step_day({"action": "add"})
        for a, b, reason in [
            ("06:00", "09:00", "overlap"),
            ("12:00", "09:00", "range"),
        ]:
            self.assertEqual(
                (await f.async_step_period({"start": a, "end": b}))["errors"]["base"],
                reason,
            )
            self.assertEqual(f.new, f.old)
        await f.async_step_period({"back": True})
        form = await f.async_step_day({"action": "0"})
        await f.async_step_period(form["data_schema"]({"delete": True}))
        self.assertEqual(f.new.fields()["mon"], "-")
        await f.async_step_day({"action": "copy"})
        await f.async_step_copy({"targets": ["tue"]})
        self.assertEqual(f.new.fields()["tue"], "-")
        self.assertEqual(f.new.fields()["sun"], "12:00-13:00")

    async def test_copy_cancel(self):
        f = self.f
        form = await f.async_step_day({"action": "copy"})
        result = await f.async_step_copy(form["data_schema"]({}))
        self.assertEqual(result["step_id"], "day")
        self.assertEqual(f.new, f.old)

    async def test_switch(self):
        f = self.f
        raw = unit(plan())
        interface = raw["interfaces"]["thermostatInterface"]
        interface.update(isAdaptiveActive=False, adaptiveHeatingModeEnabled=True)
        f.old = f.new = Plan.read(raw)
        form = await f.async_step_temperatures()
        self.assertTrue(form["data_schema"]({})["adaptive"])
        await f.async_step_temperatures(form["data_schema"]({"adaptive": False}))
        self.assertEqual(
            f.old.patch(f.new),
            {
                "interfaces": {
                    "thermostatInterface": {"adaptiveHeatingModeEnabled": False}
                }
            },
        )
        preview = await f.async_step_confirm()
        self.assertIn("Ein → Aus", preview["description_placeholders"]["changes"])

    async def test_missing(self):
        raw = unit(plan())
        raw["interfaces"]["thermostatInterface"]["isAdaptiveActive"] = True
        self.f.old = self.f.new = Plan.read(raw)
        form = await self.f.async_step_temperatures()
        self.assertNotIn("adaptive", form["data_schema"]({}))

    async def test_copy_preserves(self):
        f = self.f
        f.old = f.new = plan(adaptive=True)
        await f.async_step_copy({"targets": ["wed", "fri"]})
        self.assertTrue(f.new.adaptive)
        self.assertEqual(list(f.old.patch(f.new)), ["timer"])
