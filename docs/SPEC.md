# HomeDB (ex "Registro casa") — specifiche

## Decisioni tappa 1 (prevalgono sul resto del documento)
- Nome: dominio **`homedb`**, nome "HomeDB" (al posto di `registro_casa`); archivio `.storage/homedb`.
- Schede anche per **dispositivi e aree**, non solo entità. Un elemento può avere **più modelli**:
  `schede[tipo][id] = {"valori": {modello_id: {campo: valore}}, "aggiornata": iso}`.
- Modello: `id, nome, icona, descrizione, ambiti [entity|device|area], domini, attributo, campi`.
  Campo: `id, nome, tipo, opzioni, unita, min, max, passo, obbligatorio, in_elenco, descrizione`.
- Tipi in più: `testo_lungo`, `scelta_multipla`, `colore`, `ip`, `mac`, `knx`, `url`, `tag`.
- Modelli iniziali: "Luce plancia" (attributo `casa3d`, compatibile con le card legacy) e
  "Dati tecnici" (entità + dispositivi, attributo `dati_tecnici`).
- §3.3 attributi: **file customize generato** `homedb_customize.yaml` + `homeassistant.reload_core_config`
  + `async_update_entity` sulle sole entità cambiate (il ricaricamento da solo non riscrive gli stati).
  Solo API pubbliche. Funziona anche come package (`packages: homedb: homeassistant: customize: !include …`).
- Interfacce effettive (sostituiscono i nomi del §3):
  WebSocket `homedb/modelli`, `homedb/modello/salva|elimina|ordina`, `homedb/schede`, `homedb/scheda`,
  `homedb/scheda/salva|elimina` (parametri `tipo`, `elemento`, `modello`, `valori`), `homedb/salva_blocco`,
  `homedb/iscriviti`, `homedb/esporta`, `homedb/importa`, `homedb/orfani[/elimina]`, `homedb/customize/stato|aggiorna`.
  Azioni `homedb.leggi` (risposta, `eredita`), `homedb.imposta`, `homedb.elimina`, `homedb.esporta`.
  REST `/api/homedb/esporta[?formato=csv&tipo=…]`, `/api/homedb/modelli`, `/api/homedb/schede/{tipo}[/{id}]`.
- Export/import già in tappa 1: JSON (backup) e CSV per Excel (colonne `modello.campo`). YAML resta per la tappa 3.

---

## 1. Obiettivo
Dare a ogni entità di Home Assistant una **scheda con campi personalizzati**, gestita da un menu
proprio nella barra laterale, salvata dentro HA (non in una dashboard), così che i dati restino validi
anche se le plance o la logica cambiano. Primo uso: le schede delle luci per le plance grafiche.

## 2. Modello dei dati
### 2.1 Modelli di scheda (definiti dall'utente)
Un *modello* descrive i campi di un tipo di oggetto.
```json
{
  "id": "luce_plancia",
  "nome": "Luce plancia",
  "domini": ["light"],            // a quali entità si propone di default (facoltativo)
  "campi": [
    {"id": "tipo", "nome": "Tipo", "tipo": "scelta",
     "opzioni": ["plafoniera","sospensione","applique","lampada","striscia","faretto","braccio","arco","led_giu","led_su","binario"]},
    {"id": "posizione", "nome": "Posizione", "tipo": "punto"},          // [x, y] metri sulla pianta
    {"id": "punti", "nome": "Punti del gruppo", "tipo": "punti"},       // [[x,y], ...] (faretti)
    {"id": "segmenti", "nome": "Segmenti", "tipo": "segmenti"},         // [{posizione:[x,y], lunghezza, rotazione}]
    {"id": "altezza", "nome": "Altezza", "tipo": "numero", "unita": "m", "min": 0, "max": 4, "passo": 0.05},
    {"id": "rotazione", "nome": "Rotazione", "tipo": "numero", "unita": "°", "min": 0, "max": 359, "passo": 1},
    {"id": "lunghezza", "nome": "Lunghezza", "tipo": "numero", "unita": "m", "min": 0.1, "max": 10, "passo": 0.05},
    {"id": "inclinazione", "nome": "Inclinazione", "tipo": "numero", "unita": "°", "min": 0, "max": 90},
    {"id": "portata", "nome": "Portata", "tipo": "numero", "unita": "m", "min": 0.2, "max": 5, "passo": 0.05},
    {"id": "luce", "nome": "Luce", "tipo": "scelta", "opzioni": ["giu","su","diffusa"]},
    {"id": "colore", "nome": "Colore", "tipo": "numero", "unita": "K", "min": 2000, "max": 6500, "passo": 100}
  ]
}
```
Tipi di campo: `testo`, `numero` (unita, min, max, passo), `scelta` (opzioni), `si_no`, `data`,
`punto`, `punti`, `segmenti`, `entita` (riferimento a un'altra entità).
Il modello **"Luce plancia"** viene creato alla prima installazione (sopra). L'utente può aggiungere
campi o modelli in qualunque momento; i valori già salvati restano anche se un campo viene tolto
(segnalati come "orfani" nel pannello).

### 2.2 Schede
```json
{ "light.cucina_piano_lavoro": { "modello": "luce_plancia",
    "valori": {"tipo": "braccio", "posizione": [4.98, 1.75], "altezza": 1.6, "rotazione": 180},
    "aggiornata": "2026-12-11T00:00:00+01:00" } }
```
Chiave = `entity_id`. Se l'entità viene rinominata (evento `entity_registry_updated` con
`old_entity_id`) la scheda segue il nuovo id.

### 2.3 Archiviazione
`homeassistant.helpers.storage.Store` (`.storage/registro_casa`), con versione e migrazioni.
Finisce nei backup di HA. Esporta/importa in YAML dal pannello (tappa 3).

## 3. Interfacce
### 3.1 WebSocket (per pannello e card)
- `registro_casa/modelli` → elenco modelli
- `registro_casa/modello/salva`, `registro_casa/modello/elimina` (admin)
- `registro_casa/schede` (filtri facoltativi: dominio, area, modello) → schede
- `registro_casa/scheda/salva` `{entity_id, modello, valori}` (admin) — valida contro lo schema
- `registro_casa/scheda/elimina` (admin)
- `registro_casa/iscriviti` → eventi di modifica in tempo reale (per aggiornare pannello e card)

### 3.2 Servizi (per automazioni e script)
- `registro_casa.leggi` (con risposta) — `entity_id` → valori della scheda
- `registro_casa.imposta` — `entity_id`, `valori` (merge), `modello` facoltativo (admin)

### 3.3 Attributi sulle entità — DA VERIFICARE nella tappa 1
Obiettivo: vedere i valori come attributo (es. `registro: {...}`) in Strumenti → Stati e nei template.
Opzioni da valutare, in ordine di preferenza:
1. meccanismo **customize** di HA aggiornato a runtime dall'integrazione (verificare che non usi API
   interne instabili e come forzare la riscrittura dello stato dell'entità);
2. se la 1 non è solida: nessun attributo, ma una **funzione di template** non è possibile da custom
   integration → fornire i servizi con risposta + un sensore `sensor.registro_casa` con conteggi.
Documentare la scelta nel README.

### 3.4 Pannello "Registro casa" (barra laterale, solo admin)
- Elenco entità con filtri (area, dominio, etichetta, "senza scheda", "scheda incompleta").
- Modulo della scheda generato dallo schema del modello; campi `punto`/`punti` compilati
  toccando la **pianta-plastico** (immagine + scala da `legacy/plancia/casa.json`: `geo.x0`, `geo.y0`,
  `pxm`; conversione px→metri: `x = px/pxm + x0`, `y = -(py/pxm + y0)`).
- Editor dei modelli (aggiungi/rinomina/ordina campi).
- Modifica in blocco (tappa 3), esporta/importa YAML (tappa 3).
- Stile coerente con le plance: tema scuro, schede arrotondate, testi in italiano.

## 4. Collegamento alle plance (tappa 2)
- `plancia-casa-card.js` e `casa-3d-card.js` leggono le schede via `registro_casa/schede` +
  `registro_casa/iscriviti` invece dell'attributo `casa3d`; il loro tasto "Modifica" salva con
  `registro_casa/scheda/salva`. Rimuovere la dipendenza da Config Editor e dal file `plancia/luci.yaml`.
- Import iniziale: un'azione nel pannello che importa le schede da `casa3d` (attributi esistenti)
  e dalle posizioni di `assets/model.json`.

## 5. Tappe
1. **Base**: integrazione HACS, config flow, Store, modelli + schede, websocket, servizi, pannello con
   elenco e modulo (senza pianta), decisione sugli attributi (§3.3), test e CI.
2. **Pianta e plance**: campi punto sulla pianta nel pannello, plance collegate al registro, import.
3. **Comodità**: modifiche in blocco, esporta/importa YAML, campi orfani, traduzioni.

## 6. Criteri di accettazione (tappa 1)
- Installabile da HACS come repository personalizzato; si aggiunge da Impostazioni → Integrazioni.
- Dopo il riavvio compare "Registro casa" nella barra laterale solo per gli amministratori.
- Si crea/modifica una scheda per `light.*` con il modello "Luce plancia"; i valori sopravvivono al riavvio.
- Valori fuori schema rifiutati con messaggio chiaro in italiano.
- `registro_casa.leggi` restituisce i valori in un'automazione di prova.
- `pytest` verde; CI verde (test, hassfest, validazione HACS).
