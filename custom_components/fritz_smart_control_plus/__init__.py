"""On-demand editor for FRITZ!Box heating schedules."""

import asyncio

DOMAIN = "fritz_smart_control_plus"


async def async_setup_entry(hass, entry):
    entry.runtime_data = asyncio.Lock()
    return True


async def async_unload_entry(hass, entry):
    return not entry.runtime_data.locked()
