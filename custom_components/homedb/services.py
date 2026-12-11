"""Azioni di HomeDB per automazioni e script."""

from __future__ import annotations

from typing import Any

try:
    import probatio as vol  # Home Assistant 2026.x e successivi
except ImportError:  # pragma: no cover - versioni precedenti
    import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.service import async_register_admin_service

from .const import DOMAIN, TIPO_AREA, TIPO_DISPOSITIVO, TIPO_ENTITA
from .store import HomeDBError, async_get_store

SERVIZIO_LEGGI = "leggi"
SERVIZIO_IMPOSTA = "imposta"
SERVIZIO_ELIMINA = "elimina"
SERVIZIO_ESPORTA = "esporta"

_ELEMENTO = {
    vol.Exclusive("entity_id", "elemento"): cv.entity_id,
    vol.Exclusive("device_id", "elemento"): cv.string,
    vol.Exclusive("area_id", "elemento"): cv.string,
}

LEGGI_SCHEMA = vol.Schema(
    {
        **_ELEMENTO,
        vol.Optional("modello"): cv.string,
        vol.Optional("eredita", default=False): cv.boolean,
    }
)
IMPOSTA_SCHEMA = vol.Schema(
    {
        **_ELEMENTO,
        vol.Required("modello"): cv.string,
        vol.Required("valori"): dict,
    }
)
ELIMINA_SCHEMA = vol.Schema({**_ELEMENTO, vol.Optional("modello"): cv.string})


def _elemento(call: ServiceCall, obbligatorio: bool = True) -> tuple[str, str] | None:
    for chiave, tipo in (("entity_id", TIPO_ENTITA), ("device_id", TIPO_DISPOSITIVO), ("area_id", TIPO_AREA)):
        if call.data.get(chiave):
            return tipo, call.data[chiave]
    if obbligatorio:
        raise ServiceValidationError("Indicare entity_id, device_id oppure area_id")
    return None


@callback
def async_register_services(hass: HomeAssistant) -> None:
    async def leggi(call: ServiceCall) -> ServiceResponse:
        store = async_get_store(hass)
        modello = call.data.get("modello")
        elemento = _elemento(call, obbligatorio=False)
        if elemento is None:
            # tutte le schede (eventualmente solo di un modello)
            out: dict[str, Any] = {}
            for tipo, per_tipo in store.schede.items():
                out[tipo] = {
                    eid: ({modello: s["valori"][modello]} if modello else s["valori"])
                    for eid, s in per_tipo.items()
                    if not modello or modello in s["valori"]
                }
            return out
        tipo, elem_id = elemento
        if tipo == TIPO_ENTITA and call.data["eredita"]:
            valori = store.valori_ereditati(elem_id)
            aggiornata = store.schede[tipo].get(elem_id, {}).get("aggiornata")
        else:
            scheda = store.scheda(tipo, elem_id)
            valori, aggiornata = scheda["valori"], scheda.get("aggiornata")
        if modello:
            valori = valori.get(modello, {})
        return {"tipo": tipo, "id": elem_id, "valori": valori, "aggiornata": aggiornata}

    async def imposta(call: ServiceCall) -> None:
        tipo, elem_id = _elemento(call)
        try:
            async_get_store(hass).async_salva_scheda(tipo, elem_id, call.data["modello"], call.data["valori"])
        except HomeDBError as err:
            raise ServiceValidationError(str(err)) from err

    async def elimina(call: ServiceCall) -> None:
        tipo, elem_id = _elemento(call)
        try:
            async_get_store(hass).async_elimina_scheda(tipo, elem_id, call.data.get("modello"))
        except HomeDBError as err:
            raise ServiceValidationError(str(err)) from err

    async def esporta(call: ServiceCall) -> ServiceResponse:
        return async_get_store(hass).esporta()

    hass.services.async_register(
        DOMAIN, SERVIZIO_LEGGI, leggi, schema=LEGGI_SCHEMA, supports_response=SupportsResponse.ONLY
    )
    hass.services.async_register(
        DOMAIN, SERVIZIO_ESPORTA, esporta, schema=vol.Schema({}), supports_response=SupportsResponse.ONLY
    )
    # Le scritture sono riservate agli amministratori.
    async_register_admin_service(hass, DOMAIN, SERVIZIO_IMPOSTA, imposta, IMPOSTA_SCHEMA)
    async_register_admin_service(hass, DOMAIN, SERVIZIO_ELIMINA, elimina, ELIMINA_SCHEMA)


@callback
def async_unregister_services(hass: HomeAssistant) -> None:
    for servizio in (SERVIZIO_LEGGI, SERVIZIO_IMPOSTA, SERVIZIO_ELIMINA, SERVIZIO_ESPORTA):
        hass.services.async_remove(DOMAIN, servizio)
