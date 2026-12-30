"""Synthetic fixture only. Never check in support exports."""

import io
import unittest
from datetime import UTC, datetime
from threading import Lock
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from custom_components.fritz_smart_control_plus import api, sensor, valves

AIN = "00000 0000001"
OTHER = "00000 0000002"


def thermostat(ain):
    return {
        "UID": ain,
        "name": "Same name",
        "unitType": "avmThermostat",
        "isGroupUnit": False,
        "isConnected": True,
    }


def fixture(uid=7, ain=AIN):
    return f"""[aktive] ID {uid}, productname 'FRITZ!Smart Thermo 302'
ule_id: {uid}, activ, name: OLD NAME
time(last) validmsg: 1700000000, paging: 0
valve_position: 254, valve_motions: 5, valve_steps: 123
[Support Data for hkr-{uid} function avm_home_function_hkr_temp]
heiztemp 40 [x] tsoll 44 [x] tist 35 [x] offset -3 [x]
[Support Data for temp-{uid} function avm_home_function_temp]
190 [x] Precise 189 [x]
 [DEV] ain='{ain}', id={uid}
"""


def read(body, units=None):
    return valves.parse(
        io.BytesIO((body + "End Of Support Data\n").encode()),
        valves.inventory(units or [thermostat(AIN)]),
    )


class Parser(unittest.TestCase):
    def test_all_fields(self):
        row = read(fixture())[AIN]
        self.assertEqual(row["model"], "FRITZ!Smart Thermo 302")
        self.assertEqual(
            row["values"],
            {
                "position": 254,
                "motions": 5,
                "steps": 123,
                "last_message": 1700000000,
                "tist": 17.5,
                "target": 22,
                "offset": -1.5,
                "temperature": 19,
            },
        )

    def test_duplicate_names_and_new_device(self):
        data = read(
            fixture() + fixture(8, OTHER).replace("position: 254", "position: 0"),
            [thermostat(OTHER), thermostat(AIN.replace(" ", ""))],
        )
        self.assertEqual(data[OTHER]["values"]["position"], 0)
        self.assertEqual(data[AIN]["values"]["position"], 254)

    def test_special_target(self):
        self.assertNotIn(
            "target", read(fixture().replace("tsoll 44", "tsoll 127"))[AIN]["values"]
        )

    def test_skip_missing_and_invalid(self):
        for bad in [
            fixture().replace("254", "255"),
            fixture() + fixture(),
            fixture() + f"[DEV] ain='{OTHER}', id=7\n",
            fixture(8) + fixture(),
            fixture(8, OTHER),
        ]:
            with self.assertRaises(ValueError):
                read(bad)
        self.assertEqual(
            list(
                read(
                    fixture() + fixture(8, OTHER).replace("254", "255"),
                    [thermostat(AIN), thermostat(OTHER)],
                )
            ),
            [AIN],
        )

    def test_bounds(self):
        with self.assertRaises(ValueError):
            valves.parse(io.BytesIO(fixture().encode()), {})
        with patch.object(valves, "LIMIT", 20), self.assertRaises(ValueError):
            read(fixture())
        with self.assertRaises(TimeoutError):
            valves.parse(io.BytesIO(b""), {}, deadline=0)

    def test_exclude_group(self):
        self.assertFalse(valves.inventory([{**thermostat(AIN), "isGroupUnit": True}]))
        self.assertTrue(valves.inventory([{**thermostat(AIN), "groupUid": "example"}]))

    def test_session_lock(self):
        lock = Lock()
        with (
            lock,
            patch.object(api, "read_valves") as export,
            self.assertRaises(api.Problem),
        ):
            sensor.collect({}, lock)
        export.assert_not_called()

    def test_existing_device(self):
        hass = MagicMock()
        hass.config_entries.async_entries.return_value = [
            SimpleNamespace(entry_id="official")
        ]
        device = SimpleNamespace(id="original", identifiers={("fritzbox", AIN)})
        with patch.object(
            sensor.dr, "async_entries_for_config_entry", return_value=[device]
        ) as lookup:
            registry = MagicMock()
            self.assertIs(sensor.find_official(hass, registry, AIN), device)
            lookup.assert_called_once_with(registry, "official")
            self.assertIsNone(sensor.find_official(hass, registry, OTHER))
            self.assertIsNone(
                sensor.ValveSensor(MagicMock(), AIN, "steps", None, device).device_info
            )

    def test_single_owner(self):
        registry = MagicMock()
        device = SimpleNamespace(id="original", config_entry_id="official")
        item = SimpleNamespace(
            unique_id=AIN.replace(" ", "") + "_position",
            platform=sensor.DOMAIN,
            entity_id="sensor.test",
            device_id="old",
        )
        with (
            patch.object(sensor.er, "async_get") as entities,
            patch.object(
                sensor.er, "async_entries_for_config_entry", return_value=[item]
            ),
        ):
            sensor.link_device(
                MagicMock(), SimpleNamespace(entry_id="plus"), registry, AIN, device
            )
            entities.return_value.async_update_entity.assert_called_once_with(
                "sensor.test", device_id="original"
            )
            registry.async_update_device.assert_not_called()
            registry.async_remove_device.assert_not_called()

    def test_migrate_only_matching_sensor(self):
        registry = MagicMock()
        device = SimpleNamespace(id="original", config_entries={"plus", "official"})
        entry = SimpleNamespace(entry_id="plus")
        registry.async_get.return_value = SimpleNamespace(
            config_entries={"plus"},
            name_by_user=None,
            area_id=None,
            disabled_by=None,
            labels=set(),
            identifiers={("fritzbox", AIN)},
        )
        items = [
            SimpleNamespace(
                unique_id=a.replace(" ", "") + "_position",
                platform=sensor.DOMAIN,
                entity_id="sensor.test" + str(n),
                device_id="old",
            )
            for n, a in enumerate((AIN, OTHER))
        ]
        with (
            patch.object(sensor.er, "async_get") as entities,
            patch.object(
                sensor.er, "async_entries_for_config_entry", return_value=items
            ),
            patch.object(sensor.er, "async_entries_for_device", return_value=[]),
        ):
            sensor.link_device(MagicMock(), entry, registry, AIN, device)
            entities.return_value.async_update_entity.assert_called_once_with(
                "sensor.test0", device_id="original"
            )
            registry.async_update_device.assert_called_once_with(
                "old", remove_config_entry_id="plus"
            )
            registry.async_update_device.reset_mock()
            registry.async_get.return_value.name_by_user = "My device"
            sensor.link_device(MagicMock(), entry, registry, AIN, device)
            registry.async_update_device.assert_not_called()

    def test_availability(self):
        coordinator = SimpleNamespace(data=read(fixture()), last_update_success=True)
        s = sensor.ValveSensor(coordinator, AIN, "last_message", {})
        self.assertEqual(s.native_value, datetime.fromtimestamp(1700000000, UTC))
        coordinator.last_update_success = False
        self.assertFalse(s.available)
        coordinator.last_update_success = True
        coordinator.data[AIN]["online"] = False
        self.assertFalse(s.available)
        coordinator.data = {}
        self.assertIsNone(s.native_value)


class Discovery(unittest.IsolatedAsyncioTestCase):
    async def test_dynamic(self):
        hass = MagicMock()
        entry = MagicMock()
        c = MagicMock()
        c.data = read(fixture())
        c.run.return_value = None
        add = MagicMock()
        with (
            patch.object(sensor, "ValveCoordinator", return_value=c),
            patch.object(sensor.dr, "async_get"),
        ):
            await sensor.async_setup_entry(hass, entry, add)
        changed = c.async_add_listener.call_args.args[0]
        changed()
        changed()
        add.assert_called_once()
        self.assertEqual(len(add.call_args.args[0]), 8)
        c.data[OTHER] = c.data[AIN]
        changed()
        self.assertEqual(add.call_count, 2)
        self.assertEqual({s.ain for s in add.call_args.args[0]}, {OTHER})
