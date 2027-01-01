"""Request a single background export for the whole box."""

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([RefreshDiagnostics(entry)])


class RefreshDiagnostics(ButtonEntity):
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "refresh_valves"
    _attr_icon = "mdi:refresh"

    def __init__(self, entry):
        self._attr_unique_id = f"{entry.entry_id}_refresh_valves"
        self._attr_translation_placeholders = {"box": entry.title}
        self.runtime = entry.runtime_data

    async def async_press(self):
        self.runtime.request_export()
