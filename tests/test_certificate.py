"""Exercise the HA flow without a real router."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.config_entries import ConfigEntryState

from custom_components.fritz_smart_control_plus import api
from custom_components.fritz_smart_control_plus.config_flow import Editor, Setup

ADDRESS = {"host": "fritz.box", "port": 443}
LOGIN = {"user": "test", "password": "dummy"}
PIN = "ab" * 32


class Certificates(unittest.IsolatedAsyncioTestCase):
    async def probe(self):
        flow = Setup()
        flow.handler = "test"
        flow.hass = MagicMock()
        flow.hass.async_add_executor_job = asyncio.to_thread
        flow.async_set_unique_id = AsyncMock()
        flow._abort_if_unique_id_configured = MagicMock()
        form = await flow.async_step_user()
        self.assertEqual(form["data_schema"]({}), ADDRESS)
        with patch.object(api, "connect", return_value=PIN) as probe:
            cert = await flow.async_step_user(ADDRESS)
            probe.assert_called_once_with("fritz.box", 443)
        self.assertEqual(cert["step_id"], "certificate")
        self.assertFalse(cert["data_schema"]({})["trust"])
        self.assertEqual(
            cert["description_placeholders"]["fingerprint"], ":".join(["AB"] * 32)
        )
        return flow

    async def test_cancel(self):
        with patch.object(api, "devices") as login:
            flow = await self.probe()
            result = await flow.async_step_certificate({"trust": False})
            self.assertEqual(result["reason"], "cancelled")
            login.assert_not_called()

    async def test_save(self):
        with patch.object(api, "devices", return_value={"one": "Test"}) as login:
            flow = await self.probe()
            self.assertEqual(
                (await flow.async_step_certificate({"trust": True}))["step_id"],
                "credentials",
            )
            login.assert_not_called()
            result = await flow.async_step_credentials(LOGIN)
            self.assertEqual(result["data"], {**ADDRESS, **LOGIN, "pin": PIN})
            login.assert_called_once_with(result["data"])

    async def test_changed_during_setup(self):
        flow = await self.probe()
        await flow.async_step_certificate({"trust": True})
        with patch.object(
            api, "devices", side_effect=api.Problem("certificate_changed")
        ):
            result = await flow.async_step_credentials(LOGIN)
            self.assertEqual(result["reason"], "pin_changed")

    async def test_new_certificate(self):
        for trust, valid in ((False, True), (True, False), (True, True)):
            entry = SimpleNamespace(
                data={**ADDRESS, **LOGIN, "pin": "cc" * 32},
                options={},
                state=ConfigEntryState.LOADED,
                runtime_data=asyncio.Lock(),
            )
            flow = Editor()
            flow.handler = "test"
            flow.hass = MagicMock()
            manager = flow.hass.config_entries
            manager.async_get_known_entry.return_value = entry
            flow.hass.async_add_executor_job = asyncio.to_thread
            with (
                patch.object(
                    api,
                    "devices",
                    side_effect=[
                        api.Problem("certificate_changed"),
                        {"1": "Test"} if valid else api.Problem("certificate_changed"),
                    ],
                ) as login,
                patch.object(api, "connect", return_value=PIN),
            ):
                form = await flow.async_step_init()
                self.assertEqual(form["step_id"], "certificate")
                manager.async_update_entry.assert_not_called()
                result = await flow.async_step_certificate({"trust": trust})
                self.assertEqual(login.call_count, 1 + int(trust))
                if trust and valid:
                    self.assertEqual(result["type"], "create_entry")
                    manager.async_update_entry.assert_called_once_with(
                        entry, data={**entry.data, "pin": PIN}
                    )
                else:
                    manager.async_update_entry.assert_not_called()
