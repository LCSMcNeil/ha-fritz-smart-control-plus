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
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

from . import DOMAIN, api

_LOGGER = logging.getLogger(__name__)
INTERVAL = 900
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


def device_info(registry, ain, row):
    # Link by hardware ID only. Do not write to the official device's metadata.
    for key in (ain, ain.replace(" ", "")):
        identifiers = {("fritzbox", key)}
        if registry.async_get_device(identifiers=identifiers) is not None:
            return dr.DeviceInfo(identifiers=identifiers)
    return dr.DeviceInfo(
        identifiers={(DOMAIN, ain)},
        name=row["name"],
        manufacturer="AVM",
        model=row.get("model") or "FRITZ! Thermostat",
    )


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
        while not self.hass.is_stopping:
            start = monotonic()
            await self.async_refresh()
            await asyncio.sleep(max(1, INTERVAL - (monotonic() - start)))


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = ValveCoordinator(hass, entry)
    known = set()
    registry = dr.async_get(hass)

    @callback
    def discover():
        if not coordinator.last_update_success:
            return
        additions = []
        for ain, row in coordinator.data.items():
            if ain in known:
                continue
            info = device_info(registry, ain, row)
            additions.extend(
                ValveSensor(coordinator, ain, key, info) for key in METRICS
            )
            known.add(ain)
        if additions:
            async_add_entities(additions)

    entry.async_on_unload(coordinator.async_add_listener(discover))
    entry.async_create_background_task(hass, coordinator.run(), "FRITZ valve polling")


class ValveSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, ain, key, info):
        super().__init__(coordinator)
        self.ain = ain
        self.key = key
        self._attr_device_info = info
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
