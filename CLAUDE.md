# HomeDB — contesto per Claude Code

Integrazione personalizzata per **Home Assistant** (dominio `homedb`, nome "HomeDB") che fa da
"registro della casa": per ogni **entità, dispositivo e area** conserva **schede con campi
personalizzati** organizzati in **modelli**, gestite da un pannello nella barra laterale e disponibili
ad automazioni, template (attributi), card e sistemi esterni (REST).

Specifiche e decisioni: `docs/SPEC.md` (la sezione "Decisioni tappa 1" prevale sul resto).

## Chi è l'utente
- Proprietario della casa, parla **italiano**: interfaccia, messaggi, commit e documentazione in italiano.
- Home Assistant con HACS, luci KNX/varie, display **Shelly Wall Display XL** (browser lento).
- Non è uno sviluppatore: istruzioni di installazione passo-passo.

## Struttura
- `custom_components/homedb/`
  - `store.py` archivio (`Store` → `.storage/homedb`, versione + migrazioni), modelli, schede, orfani, import/export
  - `validation.py` validatori dei tipi di campo (solo stdlib)
  - `websocket.py` comandi `homedb/*` · `services.py` azioni `homedb.*` · `http_api.py` REST `/api/homedb/*`
  - `customize.py` genera `homedb_customize.yaml` + `reload_core_config` + aggiornamento entità cambiate
  - `panel.py` + `frontend/homedb-panel.js` pannello (web component vanilla, nessuna build, solo admin)
- `tests/` pytest-homeassistant-custom-component · `.github/workflows/` test, hassfest, HACS
- Repository: https://github.com/mpatrix/PDomo-HomeDB

## Regole
- Python secondo le pratiche attuali di HA; nessuna dipendenza esterna.
- `import probatio as vol` con ripiego su `voluptuous` (HA ≥ 2026 usa probatio).
- Nei comandi WebSocket non usare il parametro `id` (è l'id del messaggio): si usa `elemento`.
- Scritture solo per amministratori; ogni valore validato dallo schema del modello; messaggi in italiano.
- Nessun accesso a file fuori da `.storage/homedb` e `homedb_customize.yaml`.
- I valori di campi/modelli tolti non si cancellano mai da soli: diventano orfani.
- **Test**: HA non gira su Windows → eseguire i test in Docker (vedi README, sezione Sviluppo). Devono passare.
- Versionamento semantico (`manifest.json` + `const.VERSION`); ogni release = aggiornamento in HACS.
