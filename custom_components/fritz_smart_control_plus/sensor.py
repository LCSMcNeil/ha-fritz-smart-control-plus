"""One local support export for every thermostat, independent of the schedule editor."""

import asyncio
import logging
from datetime import UTC, datetime
from threading import Lock
from time import monotonic

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

from . import DOMAIN, api, interval

_LOGGER = logging.getLogger(__name__)
PARALLEL_UPDATES = 0
# Keep running executor jobs serialized even during an entry reload.
_EXPORT_LOCKS = {}
METRICS = {
    "position": "mdi:valve",
    "motions": "mdi:swap-horizontal",
    "steps": "mdi:cog",
    "last_message": "mdi:clock-outline",
    "tist": "mdi:thermometer",
    "temperature": "mdi:thermometer-lines",
    "offset": "mdi:thermometer-plus",
    "target": "mdi:thermostat",
}


def collect(cfg, lock):
    if not lock.acquire(blocking=False):
        raise api.Problem("busy")
    try:
        return api.read_valves(cfg)
    finally:
        lock.release()


def find_official(hass, registry, ain):
    """Match only devices actually owned by a fritzbox entry, even with duplicate identifiers."""
    keys = {("fritzbox", ain), ("fritzbox", ain.replace(" ", ""))}
    matches = {
        device.id: device
        for config in hass.config_entries.async_entries("fritzbox")
        for device in dr.async_entries_for_config_entry(registry, config.entry_id)
        if device.identifiers & keys
    }
    return next(iter(matches.values())) if len(matches) == 1 else None


def link_device(hass, entry, registry, ain, device):
    """Keep sensor entity IDs and history when correcting a 0.2.0 association."""
    # Single-owner registries allow linking entities, not sharing ownership.
    legacy = not hasattr(device, "config_entry_id")
    if legacy and entry.entry_id not in device.config_entries:
        device = registry.async_update_device(
            device.id, add_config_entry_id=entry.entry_id
        )
    entities = er.async_get(hass)
    expected = {f"{ain.replace(' ', '')}_{k}" for k in METRICS}
    previous = set()
    for item in er.async_entries_for_config_entry(entities, entry.entry_id):
        if (
            item.platform != DOMAIN
            or item.unique_id not in expected
            or item.device_id == device.id
        ):
            continue
        if item.device_id:
            previous.add(item.device_id)
        entities.async_update_entity(item.entity_id, device_id=device.id)
    # Detach only our own empty, uncustomized placeholder. Never remove the original.
    if not legacy:
        return device
    for old_id in previous:
        old = registry.async_get(old_id)
        if (
            old
            and old.config_entries == {entry.entry_id}
            and not (old.name_by_user or old.area_id or old.labels or old.disabled_by)
            and old.identifiers in ({("fritzbox", ain)}, {(DOMAIN, ain)})
            and not er.async_entries_for_device(
                entities, old_id, include_disabled_entities=True
            )
        ):
            registry.async_update_device(old_id, remove_config_entry_id=entry.entry_id)
    return device


class ValveCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(
            hass,
            _LOGGER,
            name="FRITZ!Smart Control Plus valve diagnostics",
            config_entry=entry,
        )
        self.data = {}
        self.lock = _EXPORT_LOCKS.setdefault(
            (entry.data["host"], entry.data["port"]), Lock()
        )

    async def _async_update_data(self):
        try:
            return await self.hass.async_add_executor_job(
                collect, self.config_entry.data, self.lock
            )
        except api.ERRORS as err:
            # Never include the support response, credentials, or the SID in logs.
            code = str(err) if isinstance(err, api.Problem) else type(err).__name__
            raise UpdateFailed(f"Valve diagnostics unavailable ({code})") from None

    async def run(self):
        entry = self.config_entry
        runtime = entry.runtime_data
        last_start = None
        while not self.hass.is_stopping:
            runtime.wake.clear()
            minutes = interval(entry)
            if not runtime.manual:
                if not minutes:
                    await runtime.wake.wait()
                    continue
                if last_start is not None:
                    delay = last_start + minutes * 60 - monotonic()
                    if delay > 0:
                        try:
                            async with asyncio.timeout(delay):
                                await runtime.wake.wait()
                        except TimeoutError:
                            pass
                        continue
            runtime.manual = False
            runtime.exporting = True
            last_start = monotonic()
            try:
                await self.async_refresh()
            finally:
                runtime.exporting = False
            # A slow export should never trigger a catch-up burst.
            if monotonic() - last_start >= minutes * 60:
                last_start = monotonic()


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = ValveCoordinator(hass, entry)
    known = {}
    registry = dr.async_get(hass)

    @callback
    def discover():
        if not coordinator.last_update_success:
            return
        additions = []
        for ain, row in coordinator.data.items():
            device = find_official(hass, registry, ain)
            if device is not None and known.get(ain) != device.id:
                device = link_device(hass, entry, registry, ain, device)
                if ain in known:
                    known[ain] = device.id
                    continue
            if ain in known:
                continue
            info = (
                None
                if device
                else dr.DeviceInfo(
                    identifiers={(DOMAIN, ain)},
                    name=row["name"],
                    manufacturer="AVM",
                    model=row.get("model") or "FRITZ! Thermostat",
                )
            )
            additions.extend(
                ValveSensor(coordinator, ain, key, info, device) for key in METRICS
            )
            known[ain] = device.id if device else None
        if additions:
            async_add_entities(additions)

    entry.async_on_unload(coordinator.async_add_listener(discover))
    entry.async_create_background_task(hass, coordinator.run(), "FRITZ valve polling")


class ValveSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, ain, key, info, device=None):
        super().__init__(coordinator)
        self.ain = ain
        self.key = key
        self._attr_device_info = info
        self.device_entry = device
        self._attr_unique_id = f"{ain.replace(' ', '')}_{key}"
        self._attr_translation_key = key
        self._attr_icon = METRICS[key]
        if key == "last_message":
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        elif key in ("temperature", "tist", "target", "offset"):
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
            if key != "offset":
                self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif key == "position":
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def available(self):
        row = self.coordinator.data.get(self.ain)
        return bool(
            super().available and row and row["online"] and self.key in row["values"]
        )

    @property
    def native_value(self):
        if not self.available:
            return None
        value = self.coordinator.data[self.ain]["values"][self.key]
        if self.key == "last_message":
            return datetime.fromtimestamp(value, UTC)
        return value

    async def async_update(self):
        """Refresh from cache only. Individual sensors never trigger an export."""
