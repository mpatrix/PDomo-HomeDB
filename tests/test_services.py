"""Test delle azioni homedb.*"""

from __future__ import annotations

import pytest

from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import ServiceValidationError, Unauthorized


async def test_imposta_e_leggi(hass: HomeAssistant, setup_homedb) -> None:
    await hass.services.async_call(
        "homedb", "imposta",
        {"entity_id": "light.cucina", "modello": "dati_tecnici", "valori": {"marca": "Gewiss", "knx": "1/1/1"}},
        blocking=True,
    )
    r = await hass.services.async_call(
        "homedb", "leggi", {"entity_id": "light.cucina"}, blocking=True, return_response=True
    )
    assert r["tipo"] == "entity"
    assert r["valori"] == {"dati_tecnici": {"marca": "Gewiss", "knx": ["1/1/1"]}}

    r = await hass.services.async_call(
        "homedb", "leggi", {"entity_id": "light.cucina", "modello": "dati_tecnici"}, blocking=True, return_response=True
    )
    assert r["valori"] == {"marca": "Gewiss", "knx": ["1/1/1"]}

    tutte = await hass.services.async_call("homedb", "leggi", {}, blocking=True, return_response=True)
    assert tutte["entity"]["light.cucina"]["dati_tecnici"]["marca"] == "Gewiss"

    export = await hass.services.async_call("homedb", "esporta", {}, blocking=True, return_response=True)
    assert export["formato"] == "homedb"


async def test_errori(hass: HomeAssistant, setup_homedb) -> None:
    with pytest.raises(ServiceValidationError, match="IP non valido"):
        await hass.services.async_call(
            "homedb", "imposta",
            {"device_id": "d1", "modello": "dati_tecnici", "valori": {"ip": "1.2.3"}}, blocking=True,
        )
    with pytest.raises(ServiceValidationError, match="entity_id, device_id oppure area_id"):
        await hass.services.async_call(
            "homedb", "imposta", {"modello": "dati_tecnici", "valori": {"marca": "x"}}, blocking=True
        )


async def test_imposta_solo_admin(hass: HomeAssistant, setup_homedb, hass_read_only_user) -> None:
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            "homedb", "imposta",
            {"device_id": "d1", "modello": "dati_tecnici", "valori": {"marca": "x"}},
            blocking=True, context=Context(user_id=hass_read_only_user.id),
        )


async def test_elimina(hass: HomeAssistant, setup_homedb) -> None:
    store = hass.data["homedb"]
    store.async_salva_scheda("device", "d1", "dati_tecnici", {"marca": "A"})
    await hass.services.async_call("homedb", "elimina", {"device_id": "d1"}, blocking=True)
    assert store.schede["device"] == {}
