"""Costanti di HomeDB."""

from __future__ import annotations

from typing import Any

DOMAIN = "homedb"
NAME = "HomeDB"
VERSION = "0.1.0"

# Archivio: <config>/.storage/homedb -> incluso nei backup di Home Assistant.
STORAGE_KEY = DOMAIN
STORAGE_VERSION = 1
STORAGE_MINOR_VERSION = 1
SAVE_DELAY = 2  # secondi: le scritture vengono raggruppate

CONF_SEED = "modelli_predefiniti"

# Elementi di Home Assistant a cui si può associare una scheda.
TIPO_ENTITA = "entity"
TIPO_DISPOSITIVO = "device"
TIPO_AREA = "area"
TIPI_ELEMENTO = [TIPO_ENTITA, TIPO_DISPOSITIVO, TIPO_AREA]

# Tipi di campo (validati in validation.py).
TIPI_CAMPO = [
    "testo",
    "testo_lungo",
    "numero",
    "scelta",
    "scelta_multipla",
    "si_no",
    "data",
    "punto",
    "punti",
    "segmenti",
    "entita",
    "colore",
    "ip",
    "mac",
    "knx",
    "url",
    "tag",
]
TIPI_CON_OPZIONI = ("scelta", "scelta_multipla")

EVENT_UPDATED = f"{DOMAIN}_updated"

# File customize generato (attributi sulle entità).
CUSTOMIZE_FILE = "homedb_customize.yaml"
CUSTOMIZE_DELAY = 5  # secondi di attesa prima di riscrivere e ricaricare

# Pannello
PANEL_URL_PATH = DOMAIN
PANEL_COMPONENT = "homedb-panel"
PANEL_TITLE = NAME
PANEL_ICON = "mdi:database-cog"
STATIC_URL = "/homedb_static"

EXPORT_FORMAT = "homedb"

# --------------------------------------------------------------------------- modelli iniziali

MODELLI_PREDEFINITI: list[dict[str, Any]] = [
    {
        "id": "luce_plancia",
        "nome": "Luce plancia",
        "icona": "mdi:lightbulb-on-outline",
        "descrizione": "Posizione e forma delle luci per le plance grafiche",
        "ambiti": [TIPO_ENTITA],
        "domini": ["light"],
        # Le card legacy (plancia-casa-card, casa-3d-card) leggono l'attributo "casa3d".
        "attributo": "casa3d",
        "campi": [
            {"id": "tipo", "nome": "Tipo", "tipo": "scelta", "in_elenco": True,
             "opzioni": ["plafoniera", "sospensione", "applique", "lampada", "striscia", "faretto",
                         "braccio", "arco", "led_giu", "led_su", "binario"]},
            {"id": "posizione", "nome": "Posizione", "tipo": "punto",
             "descrizione": "x, y in metri sulla pianta"},
            {"id": "punti", "nome": "Punti del gruppo", "tipo": "punti",
             "descrizione": "Un punto x, y per riga (faretti)"},
            {"id": "segmenti", "nome": "Segmenti", "tipo": "segmenti",
             "descrizione": "Un segmento per riga: x, y, lunghezza, rotazione"},
            {"id": "altezza", "nome": "Altezza", "tipo": "numero", "unita": "m", "min": 0, "max": 4, "passo": 0.05},
            {"id": "rotazione", "nome": "Rotazione", "tipo": "numero", "unita": "°", "min": 0, "max": 359, "passo": 1},
            {"id": "lunghezza", "nome": "Lunghezza", "tipo": "numero", "unita": "m", "min": 0.1, "max": 10, "passo": 0.05},
            {"id": "inclinazione", "nome": "Inclinazione", "tipo": "numero", "unita": "°", "min": 0, "max": 90},
            {"id": "portata", "nome": "Portata", "tipo": "numero", "unita": "m", "min": 0.2, "max": 5, "passo": 0.05},
            {"id": "luce", "nome": "Luce", "tipo": "scelta", "opzioni": ["giu", "su", "diffusa"]},
            {"id": "colore", "nome": "Colore", "tipo": "numero", "unita": "K", "min": 2000, "max": 6500, "passo": 100},
        ],
    },
    {
        "id": "dati_tecnici",
        "nome": "Dati tecnici",
        "icona": "mdi:information-outline",
        "descrizione": "Identificazione, rete e installazione",
        "ambiti": [TIPO_ENTITA, TIPO_DISPOSITIVO],
        "domini": [],
        "attributo": "dati_tecnici",
        "campi": [
            {"id": "marca", "nome": "Marca", "tipo": "testo", "in_elenco": True},
            {"id": "modello", "nome": "Modello", "tipo": "testo", "in_elenco": True},
            {"id": "seriale", "nome": "Numero di serie", "tipo": "testo"},
            {"id": "codice_interno", "nome": "Codice interno", "tipo": "testo", "in_elenco": True},
            {"id": "ip", "nome": "Indirizzo IP", "tipo": "ip"},
            {"id": "mac", "nome": "Indirizzo MAC", "tipo": "mac"},
            {"id": "knx", "nome": "Indirizzi KNX", "tipo": "knx",
             "descrizione": "Di gruppo (1/2/3) o fisici (1.1.10), separati da virgola"},
            {"id": "potenza", "nome": "Potenza", "tipo": "numero", "unita": "W", "min": 0},
            {"id": "data_installazione", "nome": "Data installazione", "tipo": "data"},
            {"id": "note", "nome": "Note", "tipo": "testo_lungo"},
        ],
    },
]
