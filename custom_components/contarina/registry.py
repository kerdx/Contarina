"""Migrazione degli identificativi del registry di Home Assistant."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN, device_identifiers, entity_unique_id


def migrate_registry_ids(hass: HomeAssistant, entry: ConfigEntry, zona: int) -> None:
    """Allinea entità e device agli ID stabili basati sulla zona."""
    entity_registry = er.async_get(hass)
    legacy_prefix = f"{entry.entry_id}_"
    for registry_entry in er.async_entries_for_config_entry(
        entity_registry, entry.entry_id
    ):
        unique_id = registry_entry.unique_id
        if unique_id.startswith(legacy_prefix):
            suffix = unique_id.removeprefix(legacy_prefix)
        else:
            old_zona, separator, suffix = unique_id.partition("_")
            if not separator or not old_zona.isdigit() or not suffix:
                continue

        new_unique_id = entity_unique_id(zona, suffix)
        if unique_id != new_unique_id:
            entity_registry.async_update_entity(
                registry_entry.entity_id, new_unique_id=new_unique_id
            )

    device_registry = dr.async_get(hass)
    identifiers = device_identifiers(zona)
    for device in dr.async_entries_for_config_entry(device_registry, entry.entry_id):
        if device.identifiers != identifiers and any(
            domain == DOMAIN for domain, _ in device.identifiers
        ):
            device_registry.async_update_device(device.id, new_identifiers=identifiers)
