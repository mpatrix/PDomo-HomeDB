"""Test dell'API WebSocket."""

from __future__ import annotations

from homeassistant.core import HomeAssistant


async def test_modelli_e_schede(hass: HomeAssistant, setup_homedb, hass_ws_client) -> None:
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "homedb/modelli"})
    r = await ws.receive_json()
    assert r["success"]
    assert [m["id"] for m in r["result"]["modelli"]] == ["luce_plancia", "dati_tecnici"]
    assert "knx" in r["result"]["tipi_campo"]

    await ws.send_json_auto_id(
        {"type": "homedb/scheda/salva", "tipo": "entity", "elemento": "light.cucina", "modello": "luce_plancia",
         "valori": {"tipo": "braccio", "posizione": "1, 2"}}
    )
    r = await ws.receive_json()
    assert r["success"]
    assert r["result"]["valori"]["luce_plancia"] == {"tipo": "braccio", "posizione": [1, 2]}

    await ws.send_json_auto_id({"type": "homedb/schede", "dominio": "light", "modello": "luce_plancia"})
    r = await ws.receive_json()
    assert list(r["result"]["entity"]) == ["light.cucina"]
    assert "device" not in r["result"]

    await ws.send_json_auto_id({"type": "homedb/scheda", "tipo": "entity", "elemento": "light.cucina"})
    assert (await ws.receive_json())["result"]["valori"]["luce_plancia"]["tipo"] == "braccio"


async def test_errore_di_validazione(hass: HomeAssistant, setup_homedb, hass_ws_client) -> None:
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id(
        {"type": "homedb/scheda/salva", "tipo": "entity", "elemento": "light.cucina", "modello": "luce_plancia",
         "valori": {"altezza": 12}}
    )
    r = await ws.receive_json()
    assert not r["success"]
    assert r["error"]["code"] == "homedb_errore"
    assert "maggiore del massimo" in r["error"]["message"]


async def test_scritture_solo_admin(
    hass: HomeAssistant, setup_homedb, hass_ws_client, hass_read_only_access_token
) -> None:
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    await ws.send_json_auto_id({"type": "homedb/modelli"})
    assert (await ws.receive_json())["success"]  # la lettura è permessa
    for msg in (
        {"type": "homedb/scheda/salva", "tipo": "entity", "elemento": "light.x", "modello": "luce_plancia", "valori": {}},
        {"type": "homedb/modello/salva", "modello": {"nome": "X"}, "nuovo": True},
        {"type": "homedb/modello/elimina", "modello": "luce_plancia"},
        {"type": "homedb/importa", "dati": {}},
        {"type": "homedb/orfani/elimina"},
    ):
        await ws.send_json_auto_id(msg)
        r = await ws.receive_json()
        assert not r["success"], msg["type"]
        assert r["error"]["code"] == "unauthorized"


async def test_iscrizione_in_tempo_reale(hass: HomeAssistant, setup_homedb, hass_ws_client) -> None:
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "homedb/iscriviti"})
    assert (await ws.receive_json())["success"]

    hass.data["homedb"].async_salva_scheda("device", "d1", "dati_tecnici", {"marca": "ABB"})
    evento = await ws.receive_json()
    assert evento["type"] == "event"
    assert evento["event"] == {"tipo": "device", "id": "d1"}


async def test_modelli_da_websocket(hass: HomeAssistant, setup_homedb, hass_ws_client) -> None:
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id(
        {"type": "homedb/modello/salva", "nuovo": True,
         "modello": {"nome": "Tapparella", "ambiti": ["entity"], "domini": "cover",
                     "campi": [{"nome": "Larghezza", "tipo": "numero", "unita": "cm", "min": 0}]}}
    )
    r = await ws.receive_json()
    assert r["success"]
    assert r["result"]["id"] == "tapparella"
    assert r["result"]["domini"] == ["cover"]

    await ws.send_json_auto_id({"type": "homedb/orfani"})
    assert (await ws.receive_json())["result"] == []
