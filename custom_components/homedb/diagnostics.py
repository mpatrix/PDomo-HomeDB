"""Diagnostica (Impostazioni → Integrazioni → HomeDB → Scarica diagnostica)."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import TIPI_ELEMENTO
from .store import async_get_store
from .websocket import DATA_CUSTOMIZE


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    store = async_get_store(hass)
    pubblicatore = hass.data.get(DATA_CUSTOMIZE)
    return {
        "modelli": list(store.modelli.values()),
        "schede_per_tipo": {t: len(store.schede[t]) for t in TIPI_ELEMENTO},
        "orfani": len(store.orfani()),
        "customize": pubblicatore.stato() if pubblicatore else None,
        # i valori non vengono inclusi: possono contenere IP, seriali, codici
    }
