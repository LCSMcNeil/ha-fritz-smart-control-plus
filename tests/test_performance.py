"""Simulated exports and panel reads. No network or support files."""

import asyncio
import unittest
from contextlib import contextmanager, nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import test_plugs
import test_windows
import voluptuous as vol
from test_plan import plan, unit

from custom_components import fritz_smart_control_plus as integration
from custom_components.fritz_smart_control_plus import (
    api,
    button,
    config_flow,
    panel,
    sensor,
    templates,
)


class Browse(unittest.TestCase):
    def browse(self, tab, handler, uid=None):
        call = Mock(side_effect=handler)
        with patch.object(api, "session", return_value=nullcontext(call)) as login:
            result = panel.read_once({}, panel.browse, tab, uid)
        login.assert_called_once_with({})
        paths = [arg.args[0] for arg in call.call_args_list]
        self.assertTrue(
            all(len(arg.args) == 1 and not arg.kwargs for arg in call.call_args_list)
        )
        self.assertEqual(paths.count("overview/units"), 1)
        return result, paths

    def test_schedule(self):
        first = unit(plan())
        second = dict(first, UID="second", name="Second")
        rows = {"overview/units": [first, second], "configuration/units/second": second}
        view, paths = self.browse("plan", rows.__getitem__, "second")
        self.assertEqual(paths, list(rows))
        self.assertEqual(view["uid"], "second")
        self.assertEqual(view["item"]["mon"], "05:30-08:00")

    def test_related_views_need_no_extra_get(self):
        obj = test_windows.Windows()
        self.addCleanup(obj.doCleanups)
        obj.setUp()
        week, paths = self.browse("plan", obj.box)
        contacts, other_paths = self.browse("windows", obj.box)
        self.assertEqual(len(paths), 2)
        self.assertEqual(paths, other_paths)
        self.assertEqual(week["related"]["windows"], contacts["item"])
        self.assertEqual(contacts["related"]["plan"], week["item"])
        self.assertEqual(
            week["related"]["regulator"], contacts["related"]["regulator"]
        )
        self.assertEqual(set(week["related"]), {"windows", "regulator"})
        self.assertNotIn("guard", week["related"]["regulator"])
        self.assertFalse(obj.writes)

    def test_unsupported_keeps_picker(self):
        row = unit(plan())
        view, _ = self.browse(
            "plan",
            lambda path: [row] if path == "overview/units" else dict(row, timer={}),
        )
        self.assertIn("error", view)
        self.assertIsNone(view["item"])
        self.assertEqual(view["list"], {"test 1": "Test"})

    def test_empty(self):
        view, paths = self.browse("plan", lambda path: [])
        self.assertEqual(paths, ["overview/units"])
        self.assertIsNone(view["uid"])

    def test_outlet_and_window(self):
        for tab, cls in [
            ("plugs", test_plugs.Plugs),
            ("windows", test_windows.Windows),
        ]:
            obj = cls()
            self.addCleanup(obj.doCleanups)
            obj.setUp()
            view, paths = self.browse(tab, obj.box)
            self.assertIn("revision", view["item"])
            self.assertEqual(len(paths), 2)
            self.assertFalse(obj.writes)

    def test_template(self):
        raw = templates.fixed_body("Test", {"test 1": "Test"}, 18)
        raw.update(UID="a", applyType=[templates.TEMP])
        raw["template"]["isAutoCreated"] = False
        rows = {
            "overview/templates": [raw],
            "configuration/templates/a": raw,
            "overview/units": [unit(plan())],
        }
        view, paths = self.browse("templates", rows.__getitem__)
        self.assertEqual(paths, list(rows))
        self.assertEqual(view["item"]["editable"], {"temperature": 18})


class Reader(unittest.TestCase):
    def setUp(self):
        self.reader = api.PanelReader()
        self.cfg = {"host": "router", "port": 443, "pin": "test"}
        self.opened = self.closed = 0
        self.call = Mock(return_value=[])
        self.enterContext(patch.object(api, "session", self.login))
        self.addCleanup(self.reader.close)

    @contextmanager
    def login(self, cfg, *, persistent):
        self.assertTrue(persistent)
        self.opened += 1
        try:
            yield self.call
        finally:
            self.closed += 1

    def read(self, user="one"):
        return self.reader.run(user, self.cfg, api.devices_from)

    def test_owner_config_and_idle_expiry(self):
        with patch.object(api.time, "monotonic", return_value=0) as clock:
            self.read()
            clock.return_value = 22
            self.read()
            self.assertEqual(self.call.call_count, 2)
            self.assertEqual(self.opened, 1)
            clock.return_value = 31
            self.reader.expire()
            self.assertEqual(self.closed, 0)
            clock.return_value = 53
            self.reader.expire()
            self.assertEqual(self.closed, 1)
            self.read()
            self.read("two")
            self.cfg = dict(self.cfg)
            self.read("two")
            self.assertEqual((self.opened, self.closed), (4, 3))

    def test_maximum_age_even_under_load(self):
        with patch.object(api.time, "monotonic") as clock:
            for now in range(0, 121, 10):
                clock.return_value = now
                self.read()
        self.assertEqual((self.opened, self.closed), (2, 1))

    def test_access_retry_only_once_and_only_when_reused(self):
        self.call.side_effect = [[], api.Problem("access"), [], api.Problem("access"),
                                 api.Problem("access"), api.Problem("access")]
        self.read()
        self.read()
        self.assertEqual((self.opened, self.closed), (2, 1))
        for _ in range(2):
            with self.assertRaisesRegex(api.Problem, "access"):
                self.read()
        self.assertEqual((self.opened, self.closed), (4, 4))

    def test_no_write_or_retry_on_certificate_error(self):
        self.read()
        self.call.side_effect = api.Problem("certificate_changed")
        with self.assertRaisesRegex(api.Problem, "certificate_changed"):
            self.read()
        with self.assertRaises(TypeError):
            self.reader.run("one", self.cfg, lambda get: get("path", {}))
        self.assertEqual(self.call.call_count, 2)
        self.assertEqual((self.opened, self.closed), (2, 2))

    def test_reconnect_pins_again_and_respects_server_close(self):
        first, second = Mock(), Mock()
        response = Mock(status=200, will_close=False)
        response.read.return_value = b"[]"
        first.getresponse.side_effect = [response, ConnectionResetError()]
        second.getresponse.return_value = Mock(status=200, will_close=True)
        second.getresponse.return_value.read.return_value = b"[]"
        request = api._Transport(self.cfg, True)
        with patch.object(api, "connect", side_effect=[first, second]) as connect:
            request("/one")
            request("/two")
            self.assertEqual(connect.call_count, 2)
            for args in connect.call_args_list:
                self.assertEqual(args.args, ("router", 443, "test"))
        first.close.assert_called_once()
        second.close.assert_called_once()
        self.assertIsNone(request.connection)

    def test_no_retry_write_or_fresh_connection(self):
        for body in (None, {"value": True}):
            connection = Mock()
            connection.getresponse.side_effect = ConnectionResetError()
            with patch.object(api, "connect", return_value=connection) as connect:
                with self.assertRaises(ConnectionResetError):
                    api._Transport(self.cfg, False)("/test", body, "sid")
                connect.assert_called_once()
                connection.close.assert_called_once()


class Opening(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.entries = [
            SimpleNamespace(
                entry_id=key, title=key.upper(), state=panel.ConfigEntryState.LOADED,
                runtime_data=asyncio.Lock(), data={"host": key},
            )
            for key in ("one", "two")
        ]
        self.hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_entries=lambda _: self.entries),
            data={panel.PENDING: {}}, async_add_executor_job=asyncio.to_thread,
        )
        first = unit(plan())
        second = dict(first, UID="second", name="Second")
        self.get = Mock(side_effect={
            "overview/units": [first, second],
            "configuration/units/test%201": first,
            "configuration/units/second": second,
            "overview/devices": [],
        }.__getitem__)
        self.login = self.enterContext(
            patch.object(api, "session", return_value=nullcontext(self.get))
        )

    async def open(self, **args):
        return await panel.handle(self.hass, "one", {"op": "open", "tab": "plan", **args})

    async def test_initial_and_preferred(self):
        result = await self.open()
        self.assertEqual(result["routers"], {"one": "ONE", "two": "TWO"})
        self.assertEqual(result["entry"], "one")
        self.assertEqual(result["view"]["uid"], "test 1")
        self.login.assert_called_once_with(self.entries[0].data)
        self.assertEqual(self.get.call_count, 2)
        result = await self.open(entry="two", uid="second")
        self.assertEqual(result["entry"], "two")
        self.assertEqual(result["view"]["uid"], "second")
        self.login.assert_called_with(self.entries[1].data)

    async def test_no_device_transfer_when_router_disappears(self):
        result = await self.open(entry="gone", uid="second")
        self.assertEqual(result["entry"], "one")
        self.assertEqual(result["view"]["uid"], "test 1")

    async def test_empty_and_offline(self):
        self.get.side_effect = TimeoutError("private")
        result = await self.open()
        self.assertEqual(result["routers"]["two"], "TWO")
        self.assertEqual(result["error"], "connection")
        self.assertNotIn("private", str(result))
        self.entries.clear()
        self.assertEqual(await self.open(), {"routers": {}, "entry": None})
        self.assertEqual(self.login.call_count, 1)

    async def test_firmware_and_legacy_discovery(self):
        result = await panel.handle(self.hass, "one", {"op": "routers"})
        self.assertEqual(result, {"one": "ONE", "two": "TWO"})
        self.login.assert_not_called()
        self.assertEqual((await self.open(tab="firmware"))["view"], [])
        self.get.assert_called_once_with("overview/devices")


class LiveRuntime(unittest.IsolatedAsyncioTestCase):
    async def test_real_dispatch_reuses_login_but_not_payload_and_closes(self):
        runtime = integration.Runtime()
        entry = SimpleNamespace(
            entry_id="test", state=panel.ConfigEntryState.LOADED,
            runtime_data=runtime, data={},
        )
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_entries=lambda _: [entry]),
            data={panel.PENDING: {}},
            async_add_executor_job=lambda fn, *args: asyncio.get_running_loop().run_in_executor(
                None, fn, *args
            ),
        )
        old = unit(plan())
        new = unit(plan(comfort=21))
        call = Mock(side_effect=[[old], old, new])
        logged_out = Mock()

        @contextmanager
        def login():
            try:
                yield call
            finally:
                logged_out()

        with patch.object(api, "session", return_value=login()) as start:
            view = await panel.handle(
                hass, "one", {"entry": "test", "op": "browse", "tab": "plan"}
            )
            detail = await panel.handle(
                hass, "one", {"entry": "test", "op": "read",
                              "uid": old["UID"], "name": old["name"]}
            )
            start.assert_called_once_with(entry.data, persistent=True)
            self.assertEqual(view["item"]["comfort"], 20)
            self.assertEqual(detail["comfort"], 21)
            logged_out.assert_not_called()
            await integration._updated(hass, entry)
            logged_out.assert_called_once()
            self.assertIsNone(runtime._timer)


class Diagnostics(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.entry = SimpleNamespace(
            data={},
            entry_id="demo",
            title="Test",
            runtime_data=integration.Runtime(),
            options={},
        )
        self.runtime = self.entry.runtime_data
        self.hass = SimpleNamespace(is_stopping=False)
        self.coordinator = SimpleNamespace(
            hass=self.hass, config_entry=self.entry, async_refresh=AsyncMock()
        )
        self.refresh = button.RefreshDiagnostics(self.entry)

    async def start(self):
        task = asyncio.create_task(sensor.ValveCoordinator.run(self.coordinator))

        async def shutdown():
            self.hass.is_stopping = True
            self.runtime.wake.set()
            await asyncio.wait_for(task, 1)

        self.addAsyncCleanup(shutdown)
        await asyncio.sleep(0)

    async def change(self, minutes):
        self.entry.options["support_interval"] = minutes
        await integration._updated(self.hass, self.entry)
        await asyncio.sleep(0)

    async def test_default_and_options(self):
        flow = config_flow.Editor()
        flow.handler = "test"
        flow.hass = MagicMock()
        flow.hass.config_entries.async_get_known_entry.return_value = self.entry
        flow.hass.async_add_executor_job = asyncio.to_thread
        flow.hass.config.language = "de"
        self.entry.options = {"unrelated": True}
        with patch.object(api, "devices", return_value={"test": "Test"}):
            init = await flow.async_step_init()
            data = init["data_schema"]({"uid": "__diagnostics__"})
            form = await flow.async_step_init(data)
        schema = form["data_schema"]
        self.assertEqual(schema({}), {"support_interval": "15"})
        for minutes in (0, 5, 10, 15, 30, 60):
            result = await flow.async_step_diagnostics(
                schema({"support_interval": str(minutes)})
            )
            self.assertEqual(
                result["data"], {"unrelated": True, "support_interval": minutes}
            )
        with self.assertRaises(vol.Invalid):
            schema({"support_interval": "1"})

    async def test_manual_only_and_coalescing(self):
        self.entry.options["support_interval"] = 0
        await self.start()
        self.coordinator.async_refresh.assert_not_called()
        await self.refresh.async_press()
        await self.refresh.async_press()
        await asyncio.sleep(0)
        self.coordinator.async_refresh.assert_awaited_once()
        self.assertFalse(self.runtime.manual)
        self.assertFalse(self.runtime.exporting)

    async def test_press_while_running(self):
        async def running():
            self.assertTrue(self.runtime.exporting)
            await self.refresh.async_press()
            self.assertFalse(self.runtime.manual)

        self.coordinator.async_refresh.side_effect = running
        await self.start()
        self.coordinator.async_refresh.assert_awaited_once()
        self.assertFalse(self.runtime.exporting)

    async def test_interval_changes_without_restart(self):
        with patch.object(sensor, "monotonic", return_value=1000) as clock:
            await self.start()
            self.coordinator.async_refresh.assert_awaited_once()
            clock.return_value = 1301
            await self.change(10)
            self.coordinator.async_refresh.assert_awaited_once()
            await self.change(5)
            self.assertEqual(self.coordinator.async_refresh.await_count, 2)
            await self.change(0)
            clock.return_value = 9000
            await self.change(0)
            self.assertEqual(self.coordinator.async_refresh.await_count, 2)
            await self.change(60)
            self.assertEqual(self.coordinator.async_refresh.await_count, 3)

    async def test_slow_export_has_no_catch_up_burst(self):
        self.entry.options["support_interval"] = 5
        with patch.object(sensor, "monotonic", return_value=100) as clock:

            async def delay():
                clock.return_value = 430

            self.coordinator.async_refresh.side_effect = delay
            await self.start()
            self.coordinator.async_refresh.assert_awaited_once()

    async def test_platform_setup(self):
        hass = MagicMock()
        hass.config_entries.async_forward_entry_setups = AsyncMock()
        hass.http.async_register_static_paths = AsyncMock()
        hass.data = {}
        entry = MagicMock(pref_disable_polling=False)
        with patch.object(panel, "register", new=AsyncMock()) as register:
            self.assertTrue(await integration.async_setup(hass, {}))
            register.assert_awaited_once_with(hass)
        self.assertTrue(await integration.async_setup_entry(hass, entry))
        self.assertIsInstance(entry.runtime_data, integration.Runtime)
        self.assertEqual(set(integration.PLATFORMS), {"button", "sensor"})
        entry.add_update_listener.assert_called_once()
