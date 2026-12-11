"""Test dell'archivio: modelli, schede, persistenza, orfani, import."""

from __future__ import annotations

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er

from custom_components.homedb.const import DOMAIN
from custom_components.homedb.store import HomeDBError, HomeDBStore


async def test_modelli_predefiniti(store: HomeDBStore) -> None:
    assert list(store.modelli) == ["luce_plancia", "dati_tecnici"]
    luce = store.modelli["luce_plancia"]
    assert luce["attributo"] == "casa3d"
    assert luce["domini"] == ["light"]
    assert {c["id"] for c in luce["campi"]} >= {"tipo", "posizione", "altezza", "colore"}


async def test_senza_modelli_predefiniti(hass: HomeAssistant, config_entry, tmp_path) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    hass.config.config_dir = str(tmp_path)
    entry = MockConfigEntry(domain=DOMAIN, data={"modelli_predefiniti": False})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert hass.data[DOMAIN].modelli == {}


async def test_salva_e_sopravvive_al_riavvio(
    hass: HomeAssistant, store: HomeDBStore, setup_homedb, hass_storage
) -> None:
    store.async_salva_scheda(
        "entity", "light.cucina", "luce_plancia", {"tipo": "braccio", "posizione": "4.98, 1.75", "altezza": "1,6"}
    )
    await store.async_flush()
    assert hass_storage[DOMAIN]["data"]["schede"]["entity"]["light.cucina"]["valori"]["luce_plancia"] == {
        "tipo": "braccio", "posizione": [4.98, 1.75], "altezza": 1.6
    }

    # "riavvio": si ricarica la voce, l'archivio viene riletto da .storage
    assert await hass.config_entries.async_reload(setup_homedb.entry_id)
    await hass.async_block_till_done()
    nuovo = hass.data[DOMAIN]
    assert nuovo is not store
    scheda = nuovo.scheda("entity", "light.cucina")
    assert scheda["valori"]["luce_plancia"]["altezza"] == 1.6
    assert scheda["aggiornata"]


async def test_unione_e_cancellazione(store: HomeDBStore) -> None:
    store.async_salva_scheda("device", "dev1", "dati_tecnici", {"marca": "Gewiss", "ip": "192.168.1.5"})
    store.async_salva_scheda("device", "dev1", "dati_tecnici", {"modello": "GW1", "ip": ""})
    assert store.scheda("device", "dev1")["valori"]["dati_tecnici"] == {"marca": "Gewiss", "modello": "GW1"}
    store.async_salva_scheda("device", "dev1", "dati_tecnici", {"marca": "ABB"}, sostituisci=True)
    assert store.scheda("device", "dev1")["valori"]["dati_tecnici"] == {"marca": "ABB"}
    store.async_salva_scheda("device", "dev1", "dati_tecnici", {"marca": None})
    assert "dev1" not in store.schede["device"]


@pytest.mark.parametrize(
    ("tipo", "modello", "valori", "messaggio"),
    [
        ("entity", "luce_plancia", {"altezza": 9}, "Altezza: 9 è maggiore del massimo"),
        ("entity", "luce_plancia", {"tipo": "neon"}, "Tipo: 'neon' non è tra le opzioni"),
        ("entity", "luce_plancia", {"sconosciuto": 1}, "non esiste nel modello"),
        ("area", "dati_tecnici", {"marca": "x"}, "non si applica alle aree"),
        ("entity", "inesistente", {"a": 1}, "Modello 'inesistente' inesistente"),
        ("ufo", "dati_tecnici", {"marca": "x"}, "Tipo di elemento non valido"),
    ],
)
async def test_valori_fuori_schema_rifiutati(store: HomeDBStore, tipo, modello, valori, messaggio) -> None:
    with pytest.raises(HomeDBError, match=messaggio):
        store.async_salva_scheda(tipo, "light.cucina", modello, valori)
    assert store.schede["entity"] == {}


async def test_modelli_si_modificano_e_i_valori_diventano_orfani(hass: HomeAssistant, store: HomeDBStore) -> None:
    hass.states.async_set("light.cucina", "on")
    store.async_salva_scheda("entity", "light.cucina", "dati_tecnici", {"marca": "Gewiss", "seriale": "S1"})

    modello = dict(store.modelli["dati_tecnici"])
    modello["campi"] = [c for c in modello["campi"] if c["id"] != "seriale"]
    modello["campi"].append({"nome": "Codice KNX app", "tipo": "testo"})
    store.async_salva_modello(modello, nuovo=False)
    assert store.modelli["dati_tecnici"]["campi"][-1]["id"] == "codice_knx_app"

    # il valore del campo tolto è conservato e segnalato
    assert store.scheda("entity", "light.cucina")["valori"]["dati_tecnici"]["seriale"] == "S1"
    assert store.orfani() == [
        {"tipo": "entity", "id": "light.cucina", "motivo": "campo", "modello": "dati_tecnici", "valori": {"seriale": "S1"}}
    ]
    assert store.async_elimina_orfani() == 1
    assert store.scheda("entity", "light.cucina")["valori"]["dati_tecnici"] == {"marca": "Gewiss"}


async def test_nuovo_modello_ed_eliminazione(hass: HomeAssistant, store: HomeDBStore) -> None:
    hass.states.async_set("sensor.t", "1")
    m = store.async_salva_modello(
        {"nome": "Sensore", "ambiti": ["entity"], "campi": [{"nome": "Posizione", "tipo": "scelta", "opzioni": "a, b"}]},
        nuovo=True,
    )
    assert m["id"] == "sensore"
    assert m["campi"][0]["opzioni"] == ["a", "b"]
    with pytest.raises(HomeDBError, match="servono le opzioni"):
        store.async_salva_modello({"nome": "X", "campi": [{"nome": "S", "tipo": "scelta"}]}, nuovo=True)
    with pytest.raises(HomeDBError, match="minimo maggiore del massimo"):
        store.async_salva_modello({"nome": "X", "campi": [{"nome": "N", "tipo": "numero", "min": 5, "max": 1}]}, nuovo=True)

    store.async_salva_scheda("entity", "sensor.t", "sensore", {"posizione": "a"})
    store.async_elimina_modello("sensore")
    assert [o["motivo"] for o in store.orfani()] == ["modello"]
    store.async_ordina_modelli(["dati_tecnici", "luce_plancia"])
    assert list(store.modelli) == ["dati_tecnici", "luce_plancia"]


async def test_la_scheda_segue_la_rinomina(hass: HomeAssistant, store: HomeDBStore) -> None:
    registro = er.async_get(hass)
    voce = registro.async_get_or_create("light", "test", "u1", suggested_object_id="cucina")
    store.async_salva_scheda("entity", voce.entity_id, "luce_plancia", {"tipo": "faretto"})
    registro.async_update_entity(voce.entity_id, new_entity_id="light.cucina_nuova")
    await hass.async_block_till_done()
    assert voce.entity_id not in store.schede["entity"]
    assert store.scheda("entity", "light.cucina_nuova")["valori"]["luce_plancia"] == {"tipo": "faretto"}


async def test_orfano_elemento_sparito(store: HomeDBStore) -> None:
    store.async_salva_scheda("entity", "light.fantasma", "luce_plancia", {"tipo": "arco"})
    assert store.orfani()[0]["motivo"] == "elemento"
    assert store.async_elimina_orfani() == 1
    assert store.schede["entity"] == {}


async def test_valori_ereditati(hass: HomeAssistant, store: HomeDBStore, setup_homedb) -> None:
    area = ar.async_get(hass).async_create("Cucina")
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=setup_homedb.entry_id, identifiers={("test", "d1")}, name="Attuatore"
    )
    dr.async_get(hass).async_update_device(device.id, area_id=area.id)
    voce = er.async_get(hass).async_get_or_create("light", "test", "u2", device_id=device.id)

    store.async_salva_modello(
        {"id": "posto", "nome": "Posto", "ambiti": ["area", "device", "entity"], "campi": [
            {"id": "piano", "nome": "Piano", "tipo": "testo"}, {"id": "nota", "nome": "Nota", "tipo": "testo"}]},
        nuovo=True,
    )
    store.async_salva_scheda("area", area.id, "posto", {"piano": "terra", "nota": "area"})
    store.async_salva_scheda("device", device.id, "dati_tecnici", {"marca": "ABB"})
    store.async_salva_scheda("entity", voce.entity_id, "posto", {"nota": "entità"})

    assert store.valori_ereditati(voce.entity_id) == {
        "posto": {"piano": "terra", "nota": "entità"},
        "dati_tecnici": {"marca": "ABB"},
    }


async def test_import_annullato_se_errori_e_sostituzione(store: HomeDBStore) -> None:
    store.async_salva_scheda("device", "d1", "dati_tecnici", {"marca": "A"})
    export = store.esporta()

    errato = {**export, "schede": {"device": {"d2": {"valori": {"dati_tecnici": {"ip": "999.1.1.1"}}}}}}
    with pytest.raises(HomeDBError, match="Import annullato"):
        store.async_importa(errato, "unisci")
    assert store.scheda("device", "d2") == {"valori": {}}

    with pytest.raises(HomeDBError, match="non è un export"):
        store.async_importa({"modelli": []}, "unisci")

    nuovo = {**export, "schede": {"device": {"d9": {"valori": {"dati_tecnici": {"marca": "Z"}}}}}}
    assert store.async_importa(nuovo, "sostituisci") == {"modelli": 2, "valori": 1}
    assert list(store.schede["device"]) == ["d9"]


async def test_salva_blocco(store: HomeDBStore) -> None:
    esito = store.async_salva_blocco(
        [
            {"tipo": "device", "id": "d1", "modello": "dati_tecnici", "valori": {"marca": "A", "ip": ""}},
            {"tipo": "device", "id": "d2", "modello": "dati_tecnici", "valori": {"ip": "nope"}},
            {"tipo": "device", "id": "", "modello": "dati_tecnici", "valori": {"marca": "B"}},
        ],
        vuote_cancellano=False,
    )
    assert esito["salvate"] == 1
    assert [e["riga"] for e in esito["errori"]] == [1, 2]
    assert store.scheda("device", "d1")["valori"]["dati_tecnici"] == {"marca": "A"}
