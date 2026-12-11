# HomeDB per Home Assistant

HomeDB aggiunge a ogni elemento della casa (**entità, dispositivi e aree**) una **scheda con campi personalizzati**: posizione sulla pianta, tipo di luce, colore, marca, modello, numero di serie, codice interno, indirizzo IP, MAC, indirizzi KNX, data di installazione, note… e qualunque altro campo tu voglia creare.

- Le schede si compilano da un **pannello "HomeDB"** nella barra laterale (solo amministratori).
- I campi sono organizzati in **modelli** (es. "Luce plancia", "Dati tecnici") che puoi creare e modificare in qualunque momento.
- I dati sono salvati **nell'archivio di Home Assistant** (`.storage/homedb`), come aree e dispositivi: entrano **nei backup**, si **ripristinano** con Home Assistant e restano validi dopo gli **aggiornamenti**.
- I valori sono **controllati** (un IP, un indirizzo KNX o una data sbagliati vengono rifiutati con un messaggio in italiano).
- Sono leggibili da **automazioni**, **template** (come attributi delle entità), **altri sistemi** (API REST) ed **esportabili** in JSON e CSV/Excel.

---

## Installazione

### Con HACS (consigliata)
1. In Home Assistant apri **HACS**.
2. In alto a destra **⋮ → Repository personalizzati**.
3. Incolla `https://github.com/mpatrix/PDomo-HomeDB`, scegli il tipo **Integrazione** e premi **Aggiungi**.
4. Cerca **HomeDB** in HACS, aprila e premi **Scarica**.
5. **Riavvia Home Assistant** (Impostazioni → Sistema → ⏻ → Riavvia).
6. Vai in **Impostazioni → Dispositivi e servizi → Aggiungi integrazione**, cerca **HomeDB** e conferma.
   Lascia attiva l'opzione "Crea i modelli iniziali" se vuoi partire con "Luce plancia" e "Dati tecnici".
7. Nella barra laterale compare **HomeDB** (visibile solo agli amministratori).

> HACS è pensato per repository pubblici. Se il repository è privato usa l'installazione manuale.

### Manuale
1. Scarica questo repository (pulsante verde **Code → Download ZIP**).
2. Copia la cartella `custom_components/homedb` dentro la cartella `custom_components` della configurazione di Home Assistant (la stessa dove si trova `configuration.yaml`; crea `custom_components` se non esiste). Per copiare puoi usare l'add-on **Samba share** o **Studio Code Server**.
3. Riavvia Home Assistant e segui i passi 6–7 qui sopra.

### Aggiornamenti
HACS segnala le nuove versioni: **Scarica** e poi riavvia. I dati non vengono toccati.

---

## Uso del pannello

**Schede** – elenco di entità, dispositivi o aree con ricerca (anche nei valori) e filtri per dominio, area, etichetta, modello e stato ("senza scheda", "scheda incompleta").
Il filtro **Mostra** nasconde di default gli elementi tecnici, poco attinenti agli oggetti della casa: aggiornamenti, app e servizi (backup, meteo, sole…), entità diagnostiche o di configurazione, entità nascoste, persone e posizioni, assistente vocale, automazioni, script e helper. Scegli "Tutti" o "Solo tecnici" per vederli: hanno un'etichetta col motivo. Un elemento tecnico che ha già una scheda resta sempre visibile. Tocca una riga per aprire la scheda: vedi un riquadro per ogni modello che si applica a quell'elemento. Per dispositivi ed entità legate a un dispositivo, **Importa da HA** compila marca, modello, numero di serie e MAC dal registro di Home Assistant.

**Modelli** – crea, modifica, riordina ed elimina modelli e campi. Per ogni modello scegli:
- a cosa si applica (entità, dispositivi, aree) ed eventualmente a quali domini (es. `light`);
- l'**attributo** con cui pubblicare i valori sulle entità (vuoto = non pubblicare);
- i campi: nome, tipo, opzioni, unità, minimo/massimo/passo, obbligatorio, "mostra come colonna".

Tipi di campo: testo, testo lungo, numero, scelta, scelta multipla, sì/no, data, punto (x, y), punti, segmenti, entità, colore, indirizzo IP, indirizzo MAC, indirizzi KNX, URL, etichette libere.

Se togli un campo o elimini un modello, **i valori già inseriti non si perdono**: restano conservati come "orfani" finché non decidi di eliminarli (Strumenti → Orfani).

**Strumenti** – stato degli attributi sulle entità, esporta/importa JSON, esporta/importa CSV per Excel, gestione degli orfani.

---

## Attributi sulle entità (template e card)

I modelli con un **attributo** pubblicano i valori come attributo delle entità, così li vedi in **Strumenti per sviluppatori → Stati** e li usi nei template:

```jinja
{{ state_attr('light.cucina', 'dati_tecnici').ip }}
{{ state_attr('light.cucina', 'casa3d').posizione }}
```

HomeDB scrive questi valori nel file `homedb_customize.yaml` (rigenerato a ogni modifica: **non modificarlo a mano**). Basta aggiungere **una volta sola** a `configuration.yaml`:

```yaml
homeassistant:
  customize: !include homedb_customize.yaml
```

e riavviare Home Assistant. Da quel momento ogni modifica viene pubblicata in pochi secondi, senza riavvii.

**Hai già un `customize:`?** Lascialo com'è e aggiungi HomeDB come *package*: Home Assistant unisce i due elenchi.

```yaml
homeassistant:
  customize: !include customize.yaml        # il tuo, invariato
  packages:
    homedb:
      homeassistant:
        customize: !include homedb_customize.yaml
```

Se la stessa entità compare in entrambi, per quell'entità vale il contenuto di HomeDB. Se usavi un file customize con l'attributo `casa3d` (es. `plancia/luci.yaml`), puoi toglierne le luci man mano che compili le schede "Luce plancia".

> Il modello "Luce plancia" pubblica l'attributo `casa3d`, quello letto dalle card `plancia-casa-card` e `casa-3d-card`: continuano a funzionare.

---

## Automazioni e script

Leggere una scheda (l'azione restituisce i valori in una variabile):

```yaml
actions:
  - action: homedb.leggi
    data:
      entity_id: light.cucina
      eredita: true   # unisce anche i valori del dispositivo e dell'area
    response_variable: scheda
  - action: notify.notify
    data:
      message: "IP della luce: {{ scheda.valori.dati_tecnici.ip }}"
```

Impostare valori (solo amministratori; i valori non indicati restano com'erano, un valore vuoto cancella il campo):

```yaml
action: homedb.imposta
data:
  device_id: 1a2b3c4d5e
  modello: dati_tecnici
  valori:
    marca: Gewiss
    knx: "1/2/3, 1/2/4"
```

Altre azioni: `homedb.elimina` (scheda intera o un solo modello), `homedb.esporta` (tutto, con risposta). Ogni modifica emette l'evento `homedb_updated`.

---

## Accesso da altri sistemi (API REST)

Crea un token in **Profilo → Sicurezza → Token di accesso a lunga durata** e usalo così:

```bash
# tutto (modelli + schede) in JSON
curl -H "Authorization: Bearer TOKEN" http://homeassistant.local:8123/api/homedb/esporta

# CSV dei dispositivi (separatore ;)
curl -H "Authorization: Bearer TOKEN" "http://homeassistant.local:8123/api/homedb/esporta?formato=csv&tipo=device"

# una scheda (con eredita=1 unisce dispositivo e area)
curl -H "Authorization: Bearer TOKEN" "http://homeassistant.local:8123/api/homedb/schede/entity/light.cucina?eredita=1"

# scrivere (token di un amministratore)
curl -X POST -H "Authorization: Bearer TOKEN" -H "Content-Type: application/json" \
  -d '{"modello": "dati_tecnici", "valori": {"ip": "192.168.1.50"}}' \
  http://homeassistant.local:8123/api/homedb/schede/entity/light.cucina
```

Altri indirizzi: `GET /api/homedb/modelli`, `GET /api/homedb/schede/{entity|device|area}`.
Sono disponibili anche i comandi WebSocket `homedb/*` (usati dal pannello).

---

## Dove sono i dati, backup e rimozione

- Dati: `<config>/.storage/homedb` (JSON). Inclusi in ogni backup di Home Assistant.
- Copia per gli attributi: `<config>/homedb_customize.yaml` (rigenerata, si può cancellare).
- **Rimuovere l'integrazione non cancella i dati**: reinstallandola li ritrovi. Per cancellarli del tutto elimina a mano `.storage/homedb`.

---

## Sviluppo

I test usano `pytest-homeassistant-custom-component` e richiedono Linux (Home Assistant non gira su Windows). Da Windows, con Docker:

```bash
docker run --rm -v "$PWD:/src:ro" python:3.14-slim bash -c \
  "cp -r /src /w && cd /w && pip install -q -r requirements_test.txt && python -m pytest -q"
```

La CI GitHub esegue test, `hassfest` e la validazione HACS a ogni push.
