"""API WebSocket di HomeDB (pannello, card e qualunque client WebSocket di HA)."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any

try:
    import probatio as vol  # Home Assistant 2026.x e successivi
except ImportError:  # pragma: no cover - versioni precedenti
    import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .const import DOMAIN, TIPI_CAMPO, TIPI_ELEMENTO, TIPO_AREA, TIPO_DISPOSITIVO, TIPO_ENTITA, VERSION
from .store import HomeDBError, HomeDBStore, async_get_store

DATA_CUSTOMIZE = f"{DOMAIN}_customize"

_ELEMENTO = {
    vol.Required("tipo"): vol.In(TIPI_ELEMENTO),
    vol.Required("elemento"): vol.All(str, vol.Length(min=1)),
}


def _con_store(func: Callable[[HomeAssistant, HomeDBStore, dict], Any]) -> Callable:
    """Recupera l'archivio e trasforma HomeDBError in un errore WebSocket."""

    @wraps(func)
    def wrapper(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
        try:
            risultato = func(hass, async_get_store(hass), msg)
        except HomeDBError as err:
            connection.send_error(msg["id"], "homedb_errore", str(err))
            return
        connection.send_result(msg["id"], risultato)

    return wrapper


def _area_di(hass: HomeAssistant, tipo: str, elem_id: str) -> str | None:
    if tipo == TIPO_AREA:
        return elem_id
    if tipo == TIPO_DISPOSITIVO:
        device = dr.async_get(hass).async_get(elem_id)
        return device.area_id if device else None
    voce = er.async_get(hass).async_get(elem_id)
    if voce is None:
        return None
    if voce.area_id:
        return voce.area_id
    device = dr.async_get(hass).async_get(voce.device_id) if voce.device_id else None
    return device.area_id if device else None


# --------------------------------------------------------------------------- modelli


@websocket_api.websocket_command({vol.Required("type"): "homedb/modelli"})
@callback
@_con_store
def ws_modelli(hass: HomeAssistant, store: HomeDBStore, msg: dict) -> dict[str, Any]:
    return {
        "versione": VERSION,
        "modelli": list(store.modelli.values()),
        "tipi_campo": TIPI_CAMPO,
        "tipi_elemento": TIPI_ELEMENTO,
    }


@websocket_api.websocket_command(
    {
        vol.Required("type"): "homedb/modello/salva",
        vol.Required("modello"): dict,
        vol.Optional("nuovo", default=False): bool,
    }
)
@websocket_api.require_admin
@callback
@_con_store
def ws_modello_salva(hass: HomeAssistant, store: HomeDBStore, msg: dict) -> dict[str, Any]:
    return store.async_salva_modello(msg["modello"], msg["nuovo"])


@websocket_api.websocket_command({vol.Required("type"): "homedb/modello/elimina", vol.Required("modello"): str})
@websocket_api.require_admin
@callback
@_con_store
def ws_modello_elimina(hass: HomeAssistant, store: HomeDBStore, msg: dict) -> None:
    store.async_elimina_modello(msg["modello"])


@websocket_api.websocket_command({vol.Required("type"): "homedb/modello/ordina", vol.Required("ids"): [str]})
@websocket_api.require_admin
@callback
@_con_store
def ws_modello_ordina(hass: HomeAssistant, store: HomeDBStore, msg: dict) -> None:
    store.async_ordina_modelli(msg["ids"])


# --------------------------------------------------------------------------- schede


@websocket_api.websocket_command(
    {
        vol.Required("type"): "homedb/schede",
        vol.Optional("tipo"): vol.In(TIPI_ELEMENTO),
        vol.Optional("dominio"): str,
        vol.Optional("area"): str,
        vol.Optional("modello"): str,
    }
)
@callback
@_con_store
def ws_schede(hass: HomeAssistant, store: HomeDBStore, msg: dict) -> dict[str, dict[str, Any]]:
    tipi = [msg["tipo"]] if msg.get("tipo") else TIPI_ELEMENTO
    dominio, area, modello = msg.get("dominio"), msg.get("area"), msg.get("modello")
    out: dict[str, dict[str, Any]] = {}
    for tipo in tipi:
        if dominio and tipo != TIPO_ENTITA:
            continue
        selezione = {}
        for elem_id, scheda in store.schede[tipo].items():
            if dominio and not elem_id.startswith(f"{dominio}."):
                continue
            if modello and modello not in scheda["valori"]:
                continue
            if area and _area_di(hass, tipo, elem_id) != area:
                continue
            selezione[elem_id] = scheda
        out[tipo] = selezione
    return out


@websocket_api.websocket_command({vol.Required("type"): "homedb/scheda", **_ELEMENTO})
@callback
@_con_store
def ws_scheda(hass: HomeAssistant, store: HomeDBStore, msg: dict) -> dict[str, Any]:
    return store.scheda(msg["tipo"], msg["elemento"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "homedb/scheda/salva",
        **_ELEMENTO,
        vol.Required("modello"): str,
        vol.Required("valori"): dict,
        vol.Optional("sostituisci", default=False): bool,
    }
)
@websocket_api.require_admin
@callback
@_con_store
def ws_scheda_salva(hass: HomeAssistant, store: HomeDBStore, msg: dict) -> dict[str, Any]:
    return store.async_salva_scheda(msg["tipo"], msg["elemento"], msg["modello"], msg["valori"], msg["sostituisci"])


@websocket_api.websocket_command(
    {vol.Required("type"): "homedb/scheda/elimina", **_ELEMENTO, vol.Optional("modello"): str}
)
@websocket_api.require_admin
@callback
@_con_store
def ws_scheda_elimina(hass: HomeAssistant, store: HomeDBStore, msg: dict) -> None:
    store.async_elimina_scheda(msg["tipo"], msg["elemento"], msg.get("modello"))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "homedb/salva_blocco",
        vol.Required("voci"): [dict],
        vol.Optional("vuote_cancellano", default=False): bool,
    }
)
@websocket_api.require_admin
@callback
@_con_store
def ws_salva_blocco(hass: HomeAssistant, store: HomeDBStore, msg: dict) -> dict[str, Any]:
    return store.async_salva_blocco(msg["voci"], msg["vuote_cancellano"])


@websocket_api.websocket_command({vol.Required("type"): "homedb/iscriviti"})
@callback
def ws_iscriviti(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Notifica in tempo reale ogni modifica (per pannello e card)."""
    try:
        store = async_get_store(hass)
    except HomeDBError as err:
        connection.send_error(msg["id"], "homedb_errore", str(err))
        return

    @callback
    def _inoltra(evento: dict[str, Any]) -> None:
        connection.send_message(websocket_api.event_message(msg["id"], evento))

    connection.subscriptions[msg["id"]] = store.async_add_listener(_inoltra)
    connection.send_result(msg["id"])


# --------------------------------------------------------------------------- strumenti


@websocket_api.websocket_command({vol.Required("type"): "homedb/esporta"})
@callback
@_con_store
def ws_esporta(hass: HomeAssistant, store: HomeDBStore, msg: dict) -> dict[str, Any]:
    return store.esporta()


@websocket_api.websocket_command(
    {
        vol.Required("type"): "homedb/importa",
        vol.Required("dati"): dict,
        vol.Optional("modo", default="unisci"): vol.In(["unisci", "sostituisci"]),
    }
)
@websocket_api.require_admin
@callback
@_con_store
def ws_importa(hass: HomeAssistant, store: HomeDBStore, msg: dict) -> dict[str, Any]:
    return store.async_importa(msg["dati"], msg["modo"])


@websocket_api.websocket_command({vol.Required("type"): "homedb/orfani"})
@callback
@_con_store
def ws_orfani(hass: HomeAssistant, store: HomeDBStore, msg: dict) -> list[dict[str, Any]]:
    return store.orfani()


@websocket_api.websocket_command({vol.Required("type"): "homedb/orfani/elimina"})
@websocket_api.require_admin
@callback
@_con_store
def ws_orfani_elimina(hass: HomeAssistant, store: HomeDBStore, msg: dict) -> dict[str, int]:
    return {"eliminati": store.async_elimina_orfani()}


@websocket_api.websocket_command({vol.Required("type"): "homedb/customize/stato"})
@callback
def ws_customize_stato(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    pubblicatore = hass.data.get(DATA_CUSTOMIZE)
    if pubblicatore is None:
        connection.send_error(msg["id"], "homedb_errore", "HomeDB non è configurato")
        return
    connection.send_result(msg["id"], pubblicatore.stato())


@websocket_api.websocket_command({vol.Required("type"): "homedb/customize/aggiorna"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_customize_aggiorna(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    pubblicatore = hass.data.get(DATA_CUSTOMIZE)
    if pubblicatore is None:
        connection.send_error(msg["id"], "homedb_errore", "HomeDB non è configurato")
        return
    ricaricato = await pubblicatore.async_aggiorna(forza_ricarica=True)
    connection.send_result(msg["id"], {**pubblicatore.stato(), "ricaricato": ricaricato})


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    for handler in (
        ws_modelli,
        ws_modello_salva,
        ws_modello_elimina,
        ws_modello_ordina,
        ws_schede,
        ws_scheda,
        ws_scheda_salva,
        ws_scheda_elimina,
        ws_salva_blocco,
        ws_iscriviti,
        ws_esporta,
        ws_importa,
        ws_orfani,
        ws_orfani_elimina,
        ws_customize_stato,
        ws_customize_aggiorna,
    ):
        websocket_api.async_register_command(hass, handler)
