"""Simulated firmware inventory. No device writes or network access."""

import asyncio
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock, patch

from homeassistant.config_entries import ConfigEntryState

from custom_components.fritz_smart_control_plus import api, firmware, panel


class Firmware(unittest.IsolatedAsyncioTestCase):
    async def test_only_safe_fields_and_single_get(self):
        rows = [
            {
                "name": "B",
                "productName": "Switch",
                "isUpdateAvailable": False,
                "isConnected": False,
                "firmwareVersion": "04.20",
                "pushMail": {"recipient": "private"},
            },
            {
                "name": "A",
                "isUpdateAvailable": True,
                "UID": "private",
                "ain": "private",
            },
            {
                "name": "A",
                "isUpdateAvailable": 1,
                "isConnected": "yes",
                "firmwareVersion": 0,
            },
        ]
        call = Mock(return_value=rows)
        entry = SimpleNamespace(
            entry_id="demo",
            state=ConfigEntryState.LOADED,
            runtime_data=asyncio.Lock(),
            data={},
        )
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_entries=lambda _: [entry]),
            data={panel.PENDING: {}},
            async_add_executor_job=asyncio.to_thread,
        )
        with patch.object(api, "session", return_value=nullcontext(call)):
            result = await panel.handle(
                hass, "tester", {"entry": "demo", "op": "firmware"}
            )
        call.assert_called_once_with("overview/devices")
        self.assertEqual(len(result), 3)
        self.assertTrue(result[0]["available"])
        other = next(d for d in result if d["name"] == "B")
        self.assertEqual(
            other,
            {
                "name": "B",
                "model": "Switch",
                "version": "04.20",
                "connected": False,
                "available": False,
            },
        )
        self.assertNotIn("private", str(result))
        self.assertIsNone(
            next(d for d in result if d["available"] is None)["connected"]
        )
        self.assertFalse(hass.data[panel.PENDING])

    def test_bad_inventory(self):
        for data in ({}, None, [42]):
            with (
                patch.object(
                    api, "session", return_value=nullcontext(Mock(return_value=data))
                ),
                self.assertRaises(api.Problem),
            ):
                firmware.inventory({})
