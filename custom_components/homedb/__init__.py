"""HomeDB: schede con campi personalizzati per ogni elemento della casa.

I dati sono salvati con l'archivio di Home Assistant (.storage/homedb):
fanno parte di ogni backup e restano validi negli aggiornamenti.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import CONF_SEED, DOMAIN, TIPO_ENTITA
from .customize import PubblicatoreCustomize
from .http_api import async_register_http
from .panel import async_register_panel, async_unregister_panel
from .services import async_register_services, async_unregister_services
from .store import HomeDBStore
from .websocket import DATA_CUSTOMIZE, async_register_websocket

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """API registrate una volta per avvio (non si possono togliere)."""
    async_register_websocket(hass)
    async_register_http(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    store = HomeDBStore(hass)
    await store.async_load(modelli_predefiniti=entry.data.get(CONF_SEED, True))
    hass.data[DOMAIN] = store

    @callback
    def _registro_entita_aggiornato(event: Event) -> None:
        """La scheda segue l'entità quando ne cambia l'entity_id."""
        dati = event.data
        if dati.get("action") == "update" and dati.get("old_entity_id"):
            store.async_rinomina(TIPO_ENTITA, dati["old_entity_id"], dati["entity_id"])

    entry.async_on_unload(hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, _registro_entita_aggiornato))

    pubblicatore = PubblicatoreCustomize(hass, store)
    hass.data[DATA_CUSTOMIZE] = pubblicatore
    await pubblicatore.async_avvia()

    async_register_services(hass)
    await async_register_panel(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    async_unregister_panel(hass)
    async_unregister_services(hass)
    pubblicatore: PubblicatoreCustomize | None = hass.data.pop(DATA_CUSTOMIZE, None)
    if pubblicatore is not None:
        await pubblicatore.async_ferma()
    store: HomeDBStore | None = hass.data.pop(DOMAIN, None)
    if store is not None:
        await store.async_flush()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Rimuovere l'integrazione NON cancella .storage/homedb.

    I dati sono preziosi: reinstallando HomeDB si ritrovano. Per cancellarli
    del tutto eliminare a mano il file .storage/homedb.
    """
