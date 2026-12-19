"""Test d'integrazione Contarina con Home Assistant reale."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant import data_entry_flow
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.contarina.const import DOMAIN, WASTE_TYPES, default_options
from custom_components.contarina.coordinator import ContarinaCoordinator

pytestmark = pytest.mark.asyncio

ENTITY_SUFFIXES = {
    "calendar",
    "next",
    "label",
    "expose_tonight",
    "expose_today",
    "refresh",
    *WASTE_TYPES,
    *(f"filter_{key}" for key in WASTE_TYPES),
}


async def _mock_first_refresh(self) -> None:
    self.data = []


@pytest.fixture(autouse=True)
def _mock_coordinator_refresh():
    with patch.object(
        ContarinaCoordinator,
        "async_config_entry_first_refresh",
        new=_mock_first_refresh,
    ):
        yield


def _expected_unique_ids(zona: int) -> set[str]:
    return {f"{zona}_{suffix}" for suffix in ENTITY_SUFFIXES}


async def _setup_entry(hass, entry: MockConfigEntry, *, added: bool = False) -> None:
    if not added:
        entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state == ConfigEntryState.LOADED


async def test_setup_uses_zone_ids_and_unload(hass, enable_custom_integrations) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={"zona": 9}, unique_id="9")
    await _setup_entry(hass, entry)

    entity_registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    assert len(entities) == len(ENTITY_SUFFIXES)
    assert {item.unique_id for item in entities} == _expected_unique_ids(9)

    device_registry = dr.async_get(hass)
    device = device_registry.async_get_device(identifiers={(DOMAIN, "9")})
    assert device is not None
    assert device.identifiers == {(DOMAIN, "9")}
    assert {item.device_id for item in entities} == {device.id}

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state == ConfigEntryState.NOT_LOADED
    assert entry.entry_id not in hass.data.get(DOMAIN, {})


async def test_legacy_registry_ids_are_migrated(
    hass, enable_custom_integrations
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={"zona": 9}, unique_id="9")
    entry.add_to_hass(hass)
    device_registry = dr.async_get(hass)
    device = device_registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        manufacturer="Contarina",
        name="Giavera del Montello",
        model="Zona 9",
    )
    entity_registry = er.async_get(hass)
    calendar = entity_registry.async_get_or_create(
        "calendar",
        DOMAIN,
        f"{entry.entry_id}_calendar",
        config_entry=entry,
        device_id=device.id,
        suggested_object_id="contarina_custom_calendar",
    )
    filter_switch = entity_registry.async_get_or_create(
        "switch",
        DOMAIN,
        f"{entry.entry_id}_filter_secco",
        config_entry=entry,
        device_id=device.id,
        suggested_object_id="contarina_custom_filter",
    )

    await _setup_entry(hass, entry, added=True)

    assert (
        entity_registry.async_get_entity_id("calendar", DOMAIN, "9_calendar")
        == calendar.entity_id
    )
    assert (
        entity_registry.async_get_entity_id("switch", DOMAIN, "9_filter_secco")
        == filter_switch.entity_id
    )
    assert (
        entity_registry.async_get_entity_id(
            "calendar", DOMAIN, f"{entry.entry_id}_calendar"
        )
        is None
    )
    migrated_device = device_registry.async_get_device(identifiers={(DOMAIN, "9")})
    assert migrated_device is not None
    assert migrated_device.id == device.id
    entities = er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    assert {item.unique_id for item in entities} == _expected_unique_ids(9)


async def test_reconfigure_flow_preserves_registry_entries(
    hass, enable_custom_integrations
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={"zona": 9}, unique_id="9")
    await _setup_entry(hass, entry)
    entity_registry = er.async_get(hass)
    original_entity_ids = {
        item.entity_id
        for item in er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    }
    device_registry = dr.async_get(hass)
    original_device = device_registry.async_get_device(identifiers={(DOMAIN, "9")})
    assert original_device is not None

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "reconfigure", "entry_id": entry.entry_id},
    )
    assert result["type"] == FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"zona": "10"}
    )
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()

    assert entry.data["zona"] == 10
    assert entry.unique_id == "10"
    assert entry.state == ConfigEntryState.LOADED
    entities = er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    assert {item.unique_id for item in entities} == _expected_unique_ids(10)
    assert {item.entity_id for item in entities} == original_entity_ids
    migrated_device = device_registry.async_get_device(identifiers={(DOMAIN, "10")})
    assert migrated_device is not None
    assert migrated_device.id == original_device.id


async def test_config_and_options_flows(hass, enable_custom_integrations) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] == FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"zona": "9"}
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    entry = result["result"]
    await hass.async_block_till_done()
    assert entry.state == ConfigEntryState.LOADED

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.FORM
    options = default_options()
    options["secco"] = False
    user_input = options
    if hasattr(data_entry_flow, "section"):
        user_input = {
            "base": {key: options[key] for key in ("secco", "umido", "carta")},
            "extra": {key: options[key] for key in ("vpl", "vegetale")},
        }
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["secco"] is False
    assert entry.options["umido"] is True
