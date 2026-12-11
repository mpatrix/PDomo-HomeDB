"""Test dell'API REST per i sistemi esterni."""

from __future__ import annotations

from homeassistant.core import HomeAssistant


async def test_esporta_json_e_csv(hass: HomeAssistant, setup_homedb, hass_client) -> None:
    store = hass.data["homedb"]
    store.async_salva_scheda("device", "d1", "dati_tecnici", {"marca": "Gewiss", "knx": "1/2/3, 1/2/4"})
    client = await hass_client()

    r = await client.get("/api/homedb/esporta")
    assert r.status == 200
    dati = await r.json()
    assert dati["schede"]["device"]["d1"]["valori"]["dati_tecnici"]["marca"] == "Gewiss"

    r = await client.get("/api/homedb/esporta?formato=csv&tipo=device")
    assert r.status == 200
    testo = await r.text()
    righe = testo.lstrip("﻿").splitlines()
    assert righe[0].startswith("tipo;id;nome;area;dati_tecnici.marca;dati_tecnici.modello")
    assert righe[1].startswith("device;d1;d1;;Gewiss;")
    assert "1/2/3, 1/2/4" in righe[1]

    r = await client.get("/api/homedb/modelli")
    assert [m["id"] for m in await r.json()] == ["luce_plancia", "dati_tecnici"]

    r = await client.get("/api/homedb/schede/device")
    assert "d1" in await r.json()


async def test_scheda_get_e_post(hass: HomeAssistant, setup_homedb, hass_client) -> None:
    client = await hass_client()
    r = await client.post(
        "/api/homedb/schede/entity/light.cucina",
        json={"modello": "luce_plancia", "valori": {"tipo": "faretto", "altezza": "2,5"}},
    )
    assert r.status == 200, await r.text()
    r = await client.get("/api/homedb/schede/entity/light.cucina")
    assert (await r.json())["valori"]["luce_plancia"] == {"tipo": "faretto", "altezza": 2.5}

    r = await client.post("/api/homedb/schede/entity/light.cucina", json={"modello": "luce_plancia", "valori": {"altezza": 99}})
    assert r.status == 400
    assert "maggiore del massimo" in (await r.json())["message"]


async def test_autenticazione(
    hass: HomeAssistant, setup_homedb, hass_client_no_auth, hass_client, hass_read_only_access_token
) -> None:
    anonimo = await hass_client_no_auth()
    assert (await anonimo.get("/api/homedb/esporta")).status == 401

    lettore = await hass_client(hass_read_only_access_token)
    assert (await lettore.get("/api/homedb/esporta")).status == 200
    r = await lettore.post("/api/homedb/schede/device/d1", json={"modello": "dati_tecnici", "valori": {"marca": "x"}})
    assert r.status == 401  # require_admin -> Unauthorized
