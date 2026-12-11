"""Test del pannello nella barra laterale."""

from __future__ import annotations

from homeassistant.components.frontend import DATA_PANELS
from homeassistant.core import HomeAssistant


async def test_pannello_registrato_e_rimosso(hass: HomeAssistant, setup_homedb) -> None:
    pannello = hass.data[DATA_PANELS]["homedb"]
    assert pannello.require_admin is True
    assert pannello.sidebar_title == "HomeDB"
    assert pannello.config["_panel_custom"]["name"] == "homedb-panel"

    assert await hass.config_entries.async_unload(setup_homedb.entry_id)
    assert "homedb" not in hass.data[DATA_PANELS]
    assert not hass.services.has_service("homedb", "leggi")
