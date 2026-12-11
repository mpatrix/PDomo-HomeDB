"""Test della pubblicazione degli attributi con il file customize generato."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.homedb.const import CUSTOMIZE_DELAY, DOMAIN
from custom_components.homedb.websocket import DATA_CUSTOMIZE

CONFIG = """
homeassistant:
  customize: !include homedb_customize.yaml
input_boolean:
  cucina:
"""


async def _avvia(hass: HomeAssistant, cartella: Path, config: str) -> MockConfigEntry:
    hass.config.config_dir = str(cartella)
    (cartella / "configuration.yaml").write_text(config, encoding="utf-8")
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "input_boolean", {"input_boolean": {"cucina": {}}})
    entry = MockConfigEntry(domain=DOMAIN, data={"modelli_predefiniti": True})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


CONFIG_PACKAGE = """
homeassistant:
  customize:
    input_boolean.altro:
      mio: 1
  packages:
    homedb:
      homeassistant:
        customize: !include homedb_customize.yaml
input_boolean:
  cucina:
"""


@pytest.mark.parametrize("config", [CONFIG, CONFIG_PACKAGE], ids=["include", "package"])
async def test_attributo_compare_sull_entita(hass: HomeAssistant, tmp_path: Path, config: str) -> None:
    await _avvia(hass, tmp_path, config)
    pubblicatore = hass.data[DATA_CUSTOMIZE]
    assert pubblicatore.stato()["incluso"] is True
    assert (tmp_path / "homedb_customize.yaml").exists()

    hass.data[DOMAIN].async_salva_scheda(
        "entity", "input_boolean.cucina", "dati_tecnici", {"marca": "Gewiss", "knx": "1/2/3"}
    )
    # dopo l'attesa il file viene riscritto, la configurazione ricaricata e lo stato aggiornato
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=CUSTOMIZE_DELAY + 1))
    await hass.async_block_till_done()

    testo = (tmp_path / "homedb_customize.yaml").read_text(encoding="utf-8")
    assert "input_boolean.cucina:" in testo and "marca: Gewiss" in testo
    stato = hass.states.get("input_boolean.cucina")
    assert stato.attributes["dati_tecnici"] == {"marca": "Gewiss", "knx": ["1/2/3"]}

    # cancellando la scheda l'attributo sparisce
    hass.data[DOMAIN].async_elimina_scheda("entity", "input_boolean.cucina")
    await pubblicatore.async_aggiorna()
    await hass.async_block_till_done()
    assert "dati_tecnici" not in hass.states.get("input_boolean.cucina").attributes


async def test_modello_senza_attributo_non_pubblica(hass: HomeAssistant, tmp_path: Path) -> None:
    await _avvia(hass, tmp_path, CONFIG)
    store = hass.data[DOMAIN]
    modello = {**store.modelli["dati_tecnici"], "attributo": ""}
    store.async_salva_modello(modello, nuovo=False)
    store.async_salva_scheda("entity", "input_boolean.cucina", "dati_tecnici", {"marca": "X"})
    await hass.data[DATA_CUSTOMIZE].async_aggiorna()
    assert hass.data[DATA_CUSTOMIZE].stato()["voci"] == 0
    assert "dati_tecnici" not in hass.states.get("input_boolean.cucina").attributes


async def test_file_non_incluso_nessuna_ricarica(hass: HomeAssistant, tmp_path: Path) -> None:
    await _avvia(hass, tmp_path, "input_boolean:\n  cucina:\n")
    pubblicatore = hass.data[DATA_CUSTOMIZE]
    stato = pubblicatore.stato()
    assert stato["incluso"] is False
    assert "customize: !include homedb_customize.yaml" in stato["riga_da_aggiungere"]
    hass.data[DOMAIN].async_salva_scheda("entity", "input_boolean.cucina", "dati_tecnici", {"marca": "X"})
    assert await pubblicatore.async_aggiorna() is False  # file scritto, ma niente ricarica
    assert "marca: X" in (tmp_path / "homedb_customize.yaml").read_text(encoding="utf-8")
    assert "dati_tecnici" not in hass.states.get("input_boolean.cucina").attributes
