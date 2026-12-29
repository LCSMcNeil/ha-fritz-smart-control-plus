import asyncio
import unittest
from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from homeassistant.config_entries import ConfigEntryState
from test_plan import plan, unit

from custom_components.fritz_smart_control_plus import api
from custom_components.fritz_smart_control_plus import templates as t
from custom_components.fritz_smart_control_plus.config_flow import Editor


class Templates(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.u = unit(plan())
        self.rooms = {"test 1": "Test"}
        self.raw = t.fixed_body("Test", self.rooms, 18)
        self.raw.update(UID="tpl", applyType=[t.TEMP])
        self.raw["template"]["isAutoCreated"] = False
        self.writes = []
        self.rows = [self.raw]

        def call(path, body=None, *, post=False):
            if body is not None:
                self.writes.append((path, body, post))
                if path == t.ROOT:
                    return {"UID": "tpl"}
                return
            return deepcopy(
                {
                    t.ROOT + "/tpl": self.raw,
                    t.OVERVIEW: self.rows,
                    "overview/units": [self.u],
                    "configuration/units/test%201": self.u,
                }[path]
            )

        self.enterContext(patch.object(api, "session", return_value=nullcontext(call)))

    def test_change(self):
        old = t.inspect_template({}, "tpl")
        self.raw["name"] = "Different"
        with self.assertRaisesRegex(api.Problem, "changed"):
            t.commit({}, old, None)
        self.assertFalse(self.writes)

    def test_mixed(self):
        self.raw["applyType"].append(t.TIME)
        with self.assertRaisesRegex(api.Problem, "unsafe_template"):
            t.inspect_template({}, "tpl")
        self.assertFalse(self.writes)

    def test_week(self):
        self.raw["applyType"] = [t.TIME]
        self.raw["template"].pop("interfaces")
        self.raw["template"]["timer"] = self.u["timer"]
        old = t.inspect_template({}, "tpl")
        self.assertEqual(old.times["mon"], "05:30-08:00")
        self.u["timer"] = unit(plan(mon="06:00-07:00"))["timer"]
        with self.assertRaisesRegex(api.Problem, "changed"):
            t.commit({}, old, None)
        self.assertFalse(self.writes)

    def test_edit(self):
        t.commit({}, t.inspect_template({}, "tpl"), ("Test", self.rooms, 18))
        self.assertEqual(self.writes[0][0], t.ROOT + "/tpl")
        self.assertFalse(self.writes[0][2])
        self.assertEqual(len(self.writes), 1)

    async def test_ui(self):
        for new in (False, True):
            self.writes.clear()
            if new:
                self.rows = []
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
            await f.async_step_init()
            await f.async_step_init({"uid": "__templates__"})
            result = await f.async_step_templates({"item": "new" if new else "tpl"})
            self.assertIn(result.get("step_id"), ("template_edit", "template_view"))
            for confirm in (False, True):
                if new:
                    result = await f.async_step_template_edit(
                        {"name": "Test", "rooms": list(self.rooms), "temperature": 18}
                    )
                else:
                    result = await f.async_step_template_view({"action": "apply"})
                self.assertIn(
                    "Test (test 1)", result["description_placeholders"]["details"]
                )
                self.assertFalse(self.writes)
                await f.async_step_template_confirm({"confirm": confirm})
            self.assertEqual(len(self.writes), 1)
            self.assertEqual(self.writes[0][0], t.ROOT if new else t.OVERVIEW + "/tpl")
            self.assertTrue(self.writes[0][2])

    def test_empty_interfaces(self):
        interfaces = self.raw["template"]["interfaces"]
        interfaces["onOffInterface"] = {}
        self.assertEqual(t.inspect_template({}, "tpl").value, 18)
        interfaces["onOffInterface"] = {"controlMode": "toggle"}
        with self.assertRaises(t.TemplateError) as error:
            t.inspect_template({}, "tpl")
        self.assertEqual(error.exception.field, "timer / interfaces")
        self.assertFalse(self.writes)
