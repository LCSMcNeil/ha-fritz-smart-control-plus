"""Smart Control+ with separate scheduling for read-only support exports."""

import asyncio

from homeassistant.const import Platform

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

    def request_export(self):
        if not self.exporting:
            self.manual = True
            self.wake.set()


async def _updated(hass, entry):
    if runtime := getattr(entry, "runtime_data", None):
        runtime.wake.set()


async def async_setup_entry(hass, entry):
    entry.runtime_data = Runtime()
    entry.async_on_unload(entry.add_update_listener(_updated))
    if not entry.pref_disable_polling:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    if entry.runtime_data.locked():
        return False
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_setup(hass, config):
    """Register the admin UI once, independent of the number of routers."""
    from .panel import register

    await register(hass)
    return True
