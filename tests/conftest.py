"""Fixture comuni per i test di HomeDB."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.homedb.const import CONF_SEED, DOMAIN


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Abilita le integrazioni in custom_components/ in tutti i test."""
    return


@pytest.fixture
def config_entry() -> MockConfigEntry:
    return MockConfigEntry(domain=DOMAIN, title="HomeDB", data={CONF_SEED: True})


@pytest.fixture
async def setup_homedb(hass: HomeAssistant, config_entry: MockConfigEntry, tmp_path):
    """HomeDB configurato, con la cartella di configurazione in una directory temporanea."""
    hass.config.config_dir = str(tmp_path)
    assert await async_setup_component(hass, "homeassistant", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


@pytest.fixture
def store(hass: HomeAssistant, setup_homedb):
    return hass.data[DOMAIN]
