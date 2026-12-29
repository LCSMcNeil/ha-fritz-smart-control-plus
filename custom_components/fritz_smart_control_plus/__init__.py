"""FRITZ!Box weekly schedule editor and read-only valve diagnostics."""

import asyncio

from homeassistant.const import Platform

DOMAIN = "fritz_smart_control_plus"
PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass, entry):
    entry.runtime_data = asyncio.Lock()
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
