import unittest
from contextlib import nullcontext
from copy import deepcopy
from unittest.mock import patch

from test_plan import plan, unit

from custom_components.fritz_smart_control_plus import api
from custom_components.fritz_smart_control_plus import controls as c


class Controls(unittest.TestCase):
    def setUp(self):
        self.u = unit(plan())
        self.h = self.u["interfaces"]["thermostatInterface"]
        self.h.update(
            state="valid",
            thermostatState="noError",
            boost={"enabled": False},
            windowOpenMode={"enabled": False},
            isHolidayActive=False,
            isSummertimeActive=False,
            lockedDeviceApiEnabled=False,
            temperatureOffset={"sensorMode": "internal", "internalOffset": -3},
            setPointTemperature={"mode": "temperature", "celsius": 18},
        )
        self.writes = []
        self.accept = True

        def call(path, body=None):
            if path == "overview/units":
                return [{"UID": "ext", "name": "External"}]
            self.assertEqual(path, "configuration/units/test%201")
            if body is None:
                return deepcopy(self.u)
            self.writes.append(body)
            if self.accept:
                self.h.update(body["interfaces"]["thermostatInterface"])

        self.enterContext(patch.object(api, "session", return_value=nullcontext(call)))

    def status(self):
        return c.inspect({}, "test 1", "Test")

    def test_sensor(self):
        self.assertEqual(self.status().sensor, "-3 °C")
        self.h["temperatureOffset"].update(
            sensorMode="external", externalSensorUid="ext"
        )
        self.assertEqual(self.status().sensor, "Extern · External")
        self.assertFalse(self.writes)

    @patch.object(c.time, "time", return_value=1800000000)
    def test_one_write(self, now):
        c.start({}, self.status(), 15)
        self.assertEqual(
            self.writes,
            [
                {
                    "interfaces": {
                        "thermostatInterface": {
                            "boost": {"enabled": True, "endTime": 1800000900}
                        }
                    }
                }
            ],
        )
        self.assertFalse(self.status().ready)

    def test_stop_if_changed(self):
        old = self.status()
        for minutes in (0, -1, 240, True, 3):
            with self.assertRaises(api.Problem):
                c.start({}, old, minutes)
        self.h["windowOpenMode"]["enabled"] = True
        with self.assertRaises(api.Problem):
            c.start({}, old, 15)
        self.assertFalse(self.writes)

    def test_readback(self):
        self.accept = False
        with self.assertRaisesRegex(api.Problem, "verification"):
            c.start({}, self.status(), 10)
        self.assertEqual(len(self.writes), 1)


class ControlFlow(unittest.IsolatedAsyncioTestCase):
    async def test_confirmation(self):
        import asyncio
        from types import SimpleNamespace
        from unittest.mock import MagicMock

        from homeassistant.config_entries import ConfigEntryState

        from custom_components.fritz_smart_control_plus.config_flow import Editor

        f = Editor()
        f.handler = "test"
        f.hass = MagicMock()
        f.hass.config.language = "de"
        f.hass.config_entries.async_get_known_entry.return_value = SimpleNamespace(
            data={},
            options={},
            state=ConfigEntryState.LOADED,
            runtime_data=asyncio.Lock(),
        )
        f.hass.async_add_executor_job = asyncio.to_thread
        status = c.Status("room", "Room", "-2 °C", {}, {"enabled": False}, True)
        with (
            patch.object(api, "devices", return_value={"room": "Room"}),
            patch.object(c, "inspect", return_value=status),
            patch.object(c, "start") as start,
        ):
            await f.async_step_init()
            await f.async_step_init({"uid": "__boost__"})
            await f.async_step_control({"room": "room"})
            for confirm in (False, True):
                result = await f.async_step_duration({"duration": "15"})
                self.assertEqual(result["step_id"], "boost_confirm")
                start.assert_not_called()
                await f.async_step_boost_confirm({"confirm": confirm})
            start.assert_called_once_with({}, status, 15)
