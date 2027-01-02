"""Smart Control+ with separate scheduling for read-only support exports."""

import asyncio

from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform

from . import api

DOMAIN = "fritz_smart_control_plus"
PLATFORMS = [Platform.SENSOR, Platform.BUTTON]
INTERVAL_KEY = "support_interval"
MINUTES = (5, 10, 15, 30, 60, 0)
DEFAULT_MINUTES = 15


def interval(entry):
    value = entry.options.get(INTERVAL_KEY, DEFAULT_MINUTES)
    return value if type(value) is int and value in MINUTES else DEFAULT_MINUTES


class Runtime(asyncio.Lock):
    """Serialize panel commands independently of the background export."""

    def __init__(self):
        super().__init__()
        self.wake = asyncio.Event()
        self.manual = False
        self.exporting = False
        self.reader = api.PanelReader()
        self._timer = None

    async def read(self, hass, user, cfg, function, *args):
        try:
            result = await hass.async_add_executor_job(
                self.reader.run, user, cfg, function, *args
            )
        except asyncio.CancelledError:
            await self.disconnect(hass)
            raise
        if self._timer is not None:
            self._timer.cancel()
        self._timer = asyncio.get_running_loop().call_later(
            self.reader.IDLE + 0.1, hass.async_add_executor_job, self.reader.expire
        )
        return result

    async def disconnect(self, hass):
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        await hass.async_add_executor_job(self.reader.close)

    def request_export(self):
        if not self.exporting:
            self.manual = True
            self.wake.set()


async def _updated(hass, entry):
    if runtime := getattr(entry, "runtime_data", None):
        runtime.wake.set()
        if runtime._timer is not None:
            await runtime.disconnect(hass)


async def async_setup_entry(hass, entry):
    runtime = entry.runtime_data = Runtime()

    async def stop(event):
        await runtime.disconnect(hass)

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop))
    entry.async_on_unload(entry.add_update_listener(_updated))
    if not entry.pref_disable_polling:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    if entry.runtime_data.locked():
        return False
    async with entry.runtime_data:
        if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
            return False
        await entry.runtime_data.disconnect(hass)
        return True


async def async_setup(hass, config):
    """Register the admin UI once, independent of the number of routers."""
    from .panel import register

    await register(hass)
    return True
