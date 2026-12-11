"""Pubblica i valori come attributi delle entità tramite un file customize generato.

I dati restano in .storage/homedb (unica fonte). Questo modulo ne rigenera una
copia in <config>/homedb_customize.yaml, che l'utente include una volta sola:

    homeassistant:
      customize: !include homedb_customize.yaml

Dopo ogni modifica (con un'attesa di qualche secondo per raggruppare le
modifiche) il file viene riscritto e, se è incluso, si chiama il servizio
pubblico homeassistant.reload_core_config. Il ricaricamento rilegge il
customize ma non riscrive gli stati: per le sole entità cambiate si chiama
poi l'helper pubblico async_update_entity, così l'attributo compare subito.
Non si usano API interne di HA.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.entity_component import async_update_entity
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util
from homeassistant.util.file import write_utf8_file_atomic
from homeassistant.util.yaml import dump

from .const import CUSTOMIZE_DELAY, CUSTOMIZE_FILE, TIPO_ENTITA
from .store import HomeDBStore

_LOGGER = logging.getLogger(__name__)

INTESTAZIONE = (
    "# File generato da HomeDB: NON modificarlo a mano, viene riscritto a ogni modifica.\n"
    "# I dati veri sono in .storage/homedb (pannello HomeDB nella barra laterale).\n"
    "# Per usarlo, in configuration.yaml:\n"
    "#   homeassistant:\n"
    f"#     customize: !include {CUSTOMIZE_FILE}\n"
)


def contenuto_customize(store: HomeDBStore) -> dict[str, dict[str, Any]]:
    """{entity_id: {attributo: {campo: valore}}} per i modelli con un attributo."""
    out: dict[str, dict[str, Any]] = {}
    for entity_id in sorted(store.schede[TIPO_ENTITA]):
        scheda = store.schede[TIPO_ENTITA][entity_id]
        attributi: dict[str, Any] = {}
        for mod_id, valori in scheda["valori"].items():
            modello = store.modelli.get(mod_id)
            if not modello or not modello["attributo"]:
                continue
            # solo i campi del modello, nel suo ordine (gli orfani non si pubblicano)
            pubblici = {c["id"]: valori[c["id"]] for c in modello["campi"] if c["id"] in valori}
            if pubblici:
                attributi.setdefault(modello["attributo"], {}).update(pubblici)
        if attributi:
            out[entity_id] = attributi
    return out


def testo_customize(dati: dict[str, Any]) -> str:
    return INTESTAZIONE + (dump(dati) if dati else "{}\n")


class PubblicatoreCustomize:
    """Mantiene allineato il file customize con l'archivio."""

    def __init__(self, hass: HomeAssistant, store: HomeDBStore) -> None:
        self.hass = hass
        self.store = store
        self.percorso = Path(hass.config.path(CUSTOMIZE_FILE))
        self.incluso = False
        self.voci = 0
        self.ultimo_aggiornamento: str | None = None
        self.errore: str | None = None
        self._annulla_timer: CALLBACK_TYPE | None = None
        self._annulla_ascolto: CALLBACK_TYPE | None = None
        self._pubblicato: dict[str, Any] | None = None

    # ------------------------------------------------------------------ ciclo di vita

    async def async_avvia(self) -> None:
        # All'avvio HA ha già letto il file: lo si riscrive solo se diverso
        # (es. dopo un ripristino) e in quel caso si ricarica.
        await self.async_aggiorna()
        self._annulla_ascolto = self.store.async_add_listener(self._su_modifica)

    async def async_ferma(self) -> None:
        if self._annulla_ascolto:
            self._annulla_ascolto()
            self._annulla_ascolto = None
        if self._annulla_timer:
            self._annulla_timer()
            self._annulla_timer = None
            await self.async_aggiorna()  # c'era una scrittura in attesa

    @callback
    def _su_modifica(self, evento: dict[str, Any]) -> None:
        if self._annulla_timer:
            self._annulla_timer()
        self._annulla_timer = async_call_later(self.hass, CUSTOMIZE_DELAY, self._scaduto)

    async def _scaduto(self, _now: Any) -> None:
        self._annulla_timer = None
        await self.async_aggiorna()

    # ------------------------------------------------------------------ lavoro

    def _verifica_include(self) -> bool:
        config = Path(self.hass.config.path("configuration.yaml"))
        try:
            return CUSTOMIZE_FILE in config.read_text(encoding="utf-8")
        except OSError:
            return False

    def _scrivi_se_diverso(self, testo: str) -> bool:
        try:
            if self.percorso.read_text(encoding="utf-8") == testo:
                return False
        except OSError:
            pass
        write_utf8_file_atomic(str(self.percorso), testo)
        return True

    async def async_aggiorna(self, forza_ricarica: bool = False) -> bool:
        """Rigenera il file; se è cambiato ed è incluso ricarica la configurazione.

        Restituisce True se è stata eseguita una ricarica.
        """
        dati = contenuto_customize(self.store)
        self.voci = len(dati)
        precedente = self._pubblicato
        try:
            self.incluso = await self.hass.async_add_executor_job(self._verifica_include)
            cambiato = await self.hass.async_add_executor_job(self._scrivi_se_diverso, testo_customize(dati))
        except OSError as err:
            self.errore = f"Impossibile scrivere {self.percorso.name}: {err}"
            _LOGGER.error(self.errore)
            return False
        self.errore = None
        self._pubblicato = dati
        if cambiato:
            self.ultimo_aggiornamento = dt_util.now().isoformat()
        if not self.incluso or not (cambiato or forza_ricarica):
            return False
        # 1) ricarica pubblica di HA: rilegge il customize (ma non riscrive gli stati)
        await self.hass.services.async_call("homeassistant", "reload_core_config", blocking=True)
        # 2) riscrive lo stato delle sole entità cambiate, così l'attributo compare subito
        if forza_ricarica or precedente is None:
            da_aggiornare = set(dati) | set(precedente or {})
        else:
            da_aggiornare = {
                eid for eid in set(dati) | set(precedente) if dati.get(eid) != precedente.get(eid)
            }
        await self._aggiorna_entita(da_aggiornare)
        return True

    async def _aggiorna_entita(self, entity_ids: set[str]) -> None:
        for entity_id in sorted(entity_ids):
            if self.hass.states.get(entity_id) is None:
                continue
            try:
                await async_update_entity(self.hass, entity_id)
            except Exception as err:  # noqa: BLE001 - un'entità guasta non deve fermare le altre
                _LOGGER.debug("Aggiornamento di %s non riuscito: %s", entity_id, err)

    @callback
    def stato(self) -> dict[str, Any]:
        return {
            "file": self.percorso.name,
            "incluso": self.incluso,
            "voci": self.voci,
            "ultimo_aggiornamento": self.ultimo_aggiornamento,
            "errore": self.errore,
            "riga_da_aggiungere": f"homeassistant:\n  customize: !include {CUSTOMIZE_FILE}",
        }
