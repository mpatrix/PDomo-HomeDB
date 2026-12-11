"""Archivio di HomeDB, basato sull'helper Store di Home Assistant.

I dati stanno in <config>/.storage/homedb: Home Assistant lo include nei
backup e lo ripristina come i registri di aree, dispositivi ed entità.

Struttura:
{
  "modelli": [ {modello}, ... ],                      # in ordine
  "schede": {
    "entity": {"light.cucina": {"valori": {"luce_plancia": {...}, "dati_tecnici": {...}},
                                "aggiornata": "2026-12-11T10:00:00+01:00"}},
    "device": {"<device_id>": {...}},
    "area":   {"<area_id>": {...}}
  },
  "inizializzato": true
}
"""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
import logging
import re
from typing import Any

try:
    import probatio as vol  # Home Assistant 2026.x e successivi
except ImportError:  # pragma: no cover - versioni precedenti
    import voluptuous as vol

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util, slugify

from .const import (
    DOMAIN,
    EVENT_UPDATED,
    EXPORT_FORMAT,
    MODELLI_PREDEFINITI,
    SAVE_DELAY,
    STORAGE_KEY,
    STORAGE_MINOR_VERSION,
    STORAGE_VERSION,
    TIPI_CAMPO,
    TIPI_CON_OPZIONI,
    TIPI_ELEMENTO,
    TIPO_AREA,
    TIPO_DISPOSITIVO,
    TIPO_ENTITA,
    VERSION,
)
from .validation import ValoreNonValido, normalizza

_LOGGER = logging.getLogger(__name__)

NOMI_TIPO = {TIPO_ENTITA: "entità", TIPO_DISPOSITIVO: "dispositivi", TIPO_AREA: "aree"}


class HomeDBError(Exception):
    """Errore da mostrare all'utente (in italiano)."""


# --------------------------------------------------------------------------- schemi


def _testo(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _lista_testi(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = re.split(r"[,\n]", value)
    return [str(v).strip() for v in value if str(v).strip()]


_NUMERO_O_NULLA = vol.Any(None, vol.All(vol.Any(int, float), vol.Coerce(float)))

CAMPO_SCHEMA = vol.Schema(
    {
        vol.Optional("id"): vol.Any(None, str),
        vol.Required("nome"): vol.All(str, vol.Strip, vol.Length(min=1, max=100)),
        vol.Required("tipo"): vol.In(TIPI_CAMPO),
        vol.Optional("opzioni", default=list): _lista_testi,
        vol.Optional("unita", default=""): _testo,
        vol.Optional("descrizione", default=""): _testo,
        vol.Optional("min", default=None): _NUMERO_O_NULLA,
        vol.Optional("max", default=None): _NUMERO_O_NULLA,
        vol.Optional("passo", default=None): _NUMERO_O_NULLA,
        vol.Optional("obbligatorio", default=False): bool,
        vol.Optional("in_elenco", default=False): bool,
    },
    extra=vol.REMOVE_EXTRA,
)

MODELLO_SCHEMA = vol.Schema(
    {
        vol.Optional("id"): vol.Any(None, str),
        vol.Required("nome"): vol.All(str, vol.Strip, vol.Length(min=1, max=100)),
        vol.Optional("icona", default=""): _testo,
        vol.Optional("descrizione", default=""): _testo,
        vol.Optional("ambiti", default=lambda: [TIPO_ENTITA]): vol.All(
            [vol.In(TIPI_ELEMENTO)], vol.Length(min=1, msg="scegliere almeno un tipo di elemento")
        ),
        vol.Optional("domini", default=list): _lista_testi,
        vol.Optional("attributo", default=""): vol.All(
            _testo,
            vol.Match(r"^[a-z0-9_]*$", msg="nome attributo: solo lettere minuscole, numeri e _"),
        ),
        vol.Optional("campi", default=list): [dict],
    },
    extra=vol.REMOVE_EXTRA,
)


def _pulisci_numero(value: float | None) -> int | float | None:
    if value is None:
        return None
    return int(value) if float(value).is_integer() else value


def _valida_campo(raw: dict[str, Any], ids_usati: set[str]) -> dict[str, Any]:
    try:
        campo = CAMPO_SCHEMA(raw)
    except vol.Invalid as err:
        raise HomeDBError(f"Campo '{raw.get('nome', '?')}' non valido: {err}") from err
    campo_id = slugify(campo.get("id") or "") or slugify(campo["nome"]) or "campo"
    base, n = campo_id, 2
    while campo_id in ids_usati and not campo.get("id"):
        campo_id, n = f"{base}_{n}", n + 1
    if campo_id in ids_usati:
        raise HomeDBError(f"Due campi hanno lo stesso id '{campo_id}'")
    ids_usati.add(campo_id)
    campo["id"] = campo_id
    if campo["tipo"] in TIPI_CON_OPZIONI:
        if not campo["opzioni"]:
            raise HomeDBError(f"Il campo '{campo['nome']}' è una scelta: servono le opzioni")
        if len(set(campo["opzioni"])) != len(campo["opzioni"]):
            raise HomeDBError(f"Il campo '{campo['nome']}' ha opzioni ripetute")
    else:
        campo["opzioni"] = []
    for chiave in ("min", "max", "passo"):
        campo[chiave] = _pulisci_numero(campo[chiave])
    if campo["min"] is not None and campo["max"] is not None and campo["min"] > campo["max"]:
        raise HomeDBError(f"Il campo '{campo['nome']}' ha il minimo maggiore del massimo")
    return campo


def valida_modello(raw: dict[str, Any]) -> dict[str, Any]:
    """Valida un modello e i suoi campi. L'id viene dal nome se manca."""
    try:
        modello = MODELLO_SCHEMA(raw)
    except vol.Invalid as err:
        raise HomeDBError(f"Modello non valido: {err}") from err
    modello["id"] = slugify(modello.get("id") or "") or slugify(modello["nome"]) or "modello"
    ids: set[str] = set()
    modello["campi"] = [_valida_campo(c, ids) for c in modello["campi"]]
    modello["domini"] = sorted({d.lower() for d in modello["domini"]})
    return modello


class _Archivio(Store[dict[str, Any]]):
    """Store con il punto d'aggancio per le migrazioni future."""

    async def _async_migrate_func(
        self, old_major_version: int, old_minor_version: int, old_data: dict[str, Any]
    ) -> dict[str, Any]:
        # Versione 1 = prima versione. Le migrazioni future andranno qui,
        # in base a old_major_version / old_minor_version.
        return old_data


# --------------------------------------------------------------------------- archivio


class HomeDBStore:
    """Dati in memoria e salvataggio."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store = _Archivio(
            hass, STORAGE_VERSION, STORAGE_KEY, minor_version=STORAGE_MINOR_VERSION, atomic_writes=True
        )
        self.modelli: dict[str, dict[str, Any]] = {}
        self.schede: dict[str, dict[str, dict[str, Any]]] = {t: {} for t in TIPI_ELEMENTO}
        self._inizializzato = False
        self._ascoltatori: list[Callable[[dict[str, Any]], None]] = []

    # ------------------------------------------------------------------ salvataggio

    async def async_load(self, modelli_predefiniti: bool) -> None:
        data = await self._store.async_load()
        if data:
            for raw in data.get("modelli", []):
                try:
                    modello = valida_modello(raw)
                except HomeDBError as err:
                    _LOGGER.warning("Modello salvato ignorato (%s): %s", raw.get("id"), err)
                    continue
                self.modelli[modello["id"]] = modello
            salvate = data.get("schede", {})
            for tipo in TIPI_ELEMENTO:
                self.schede[tipo] = {
                    eid: scheda for eid, scheda in salvate.get(tipo, {}).items() if scheda.get("valori")
                }
            self._inizializzato = data.get("inizializzato", True)

        if not self._inizializzato:
            if modelli_predefiniti and not self.modelli:
                for raw in MODELLI_PREDEFINITI:
                    modello = valida_modello(deepcopy(raw))
                    self.modelli[modello["id"]] = modello
            self._inizializzato = True
            self._schedule_save()

    @callback
    def _dati(self) -> dict[str, Any]:
        return {
            "modelli": list(self.modelli.values()),
            "schede": self.schede,
            "inizializzato": self._inizializzato,
        }

    @callback
    def _schedule_save(self) -> None:
        self._store.async_delay_save(self._dati, SAVE_DELAY)

    async def async_flush(self) -> None:
        """Scrive subito le modifiche in sospeso."""
        await self._store.async_save(self._dati())

    @callback
    def async_add_listener(self, cb: Callable[[dict[str, Any]], None]) -> Callable[[], None]:
        """Registra una funzione chiamata a ogni modifica. Restituisce la funzione per toglierla."""
        self._ascoltatori.append(cb)

        @callback
        def _rimuovi() -> None:
            if cb in self._ascoltatori:
                self._ascoltatori.remove(cb)

        return _rimuovi

    @callback
    def _modificato(self, **evento: Any) -> None:
        self._schedule_save()
        self.hass.bus.async_fire(EVENT_UPDATED, evento)
        for cb in list(self._ascoltatori):
            try:
                cb(evento)
            except Exception:  # noqa: BLE001 - un ascoltatore guasto non deve bloccare il salvataggio
                _LOGGER.exception("Errore in un ascoltatore HomeDB")

    # ------------------------------------------------------------------ modelli

    @callback
    def async_salva_modello(self, raw: dict[str, Any], nuovo: bool) -> dict[str, Any]:
        """Crea (nuovo=True) o aggiorna un modello."""
        modello = valida_modello(raw)
        if nuovo:
            if modello["id"] in self.modelli:
                if raw.get("id"):
                    raise HomeDBError(f"Esiste già un modello con id '{modello['id']}'")
                base, n = modello["id"], 2
                while f"{base}_{n}" in self.modelli:
                    n += 1
                modello["id"] = f"{base}_{n}"
        elif modello["id"] not in self.modelli:
            raise HomeDBError(f"Modello '{modello['id']}' inesistente")
        self.modelli[modello["id"]] = modello
        self._modificato(modelli=True, modello=modello["id"])
        return deepcopy(modello)

    @callback
    def async_elimina_modello(self, modello_id: str) -> None:
        """Elimina un modello. I valori già inseriti restano come orfani."""
        if modello_id not in self.modelli:
            raise HomeDBError(f"Modello '{modello_id}' inesistente")
        del self.modelli[modello_id]
        self._modificato(modelli=True, modello=modello_id)

    @callback
    def async_ordina_modelli(self, ids: list[str]) -> None:
        if sorted(ids) != sorted(self.modelli):
            raise HomeDBError("L'elenco dei modelli da ordinare non corrisponde")
        self.modelli = {i: self.modelli[i] for i in ids}
        self._modificato(modelli=True)

    # ------------------------------------------------------------------ schede

    @staticmethod
    def _controlla_tipo(tipo: str) -> None:
        if tipo not in TIPI_ELEMENTO:
            raise HomeDBError(f"Tipo di elemento non valido: {tipo}")

    def _modello_per(self, tipo: str, modello_id: str) -> dict[str, Any]:
        modello = self.modelli.get(modello_id)
        if modello is None:
            raise HomeDBError(f"Modello '{modello_id}' inesistente")
        if tipo not in modello["ambiti"]:
            raise HomeDBError(f"Il modello '{modello['nome']}' non si applica alle {NOMI_TIPO[tipo]}")
        return modello

    @staticmethod
    def _valida_valori(modello: dict[str, Any], valori: dict[str, Any]) -> dict[str, Any]:
        """{campo: valore normalizzato o None}. Errore se anche un solo valore non va."""
        campi = {c["id"]: c for c in modello["campi"]}
        out: dict[str, Any] = {}
        errori: list[str] = []
        for chiave, raw in valori.items():
            campo = campi.get(chiave)
            if campo is None:
                errori.append(f"il campo '{chiave}' non esiste nel modello '{modello['nome']}'")
                continue
            try:
                out[chiave] = normalizza(campo, raw)
            except ValoreNonValido as err:
                errori.append(f"{campo['nome']}: {err}")
        if errori:
            raise HomeDBError("; ".join(errori))
        return out

    @callback
    def _applica(
        self, tipo: str, elem_id: str, modello: dict[str, Any], normalizzati: dict[str, Any], sostituisci: bool
    ) -> None:
        scheda = self.schede[tipo].setdefault(elem_id, {"valori": {}})
        attuali = dict(scheda["valori"].get(modello["id"], {}))
        if sostituisci:
            # i campi del modello non inviati vengono svuotati; gli orfani restano
            noti = {c["id"] for c in modello["campi"]}
            attuali = {k: v for k, v in attuali.items() if k not in noti}
        for chiave, valore in normalizzati.items():
            if valore is None:
                attuali.pop(chiave, None)
            else:
                attuali[chiave] = valore
        if attuali:
            scheda["valori"][modello["id"]] = attuali
        else:
            scheda["valori"].pop(modello["id"], None)
        if scheda["valori"]:
            scheda["aggiornata"] = dt_util.now().isoformat()
        else:
            del self.schede[tipo][elem_id]

    @callback
    def scheda(self, tipo: str, elem_id: str) -> dict[str, Any]:
        self._controlla_tipo(tipo)
        return deepcopy(self.schede[tipo].get(elem_id, {"valori": {}}))

    @callback
    def async_salva_scheda(
        self,
        tipo: str,
        elem_id: str,
        modello_id: str,
        valori: dict[str, Any],
        sostituisci: bool = False,
    ) -> dict[str, Any]:
        """Salva i valori di un modello per un elemento.

        Unione con i valori esistenti; un valore vuoto (None, "") cancella il campo.
        Con sostituisci=True i campi del modello non inviati vengono svuotati.
        """
        self._controlla_tipo(tipo)
        if not elem_id:
            raise HomeDBError("Elemento non specificato")
        modello = self._modello_per(tipo, modello_id)
        normalizzati = self._valida_valori(modello, valori)
        self._applica(tipo, elem_id, modello, normalizzati, sostituisci)
        self._modificato(tipo=tipo, id=elem_id)
        return self.scheda(tipo, elem_id)

    @callback
    def async_elimina_scheda(self, tipo: str, elem_id: str, modello_id: str | None = None) -> None:
        """Elimina la scheda intera o solo i valori di un modello."""
        self._controlla_tipo(tipo)
        scheda = self.schede[tipo].get(elem_id)
        if scheda is None:
            return
        if modello_id:
            scheda["valori"].pop(modello_id, None)
            if not scheda["valori"]:
                del self.schede[tipo][elem_id]
        else:
            del self.schede[tipo][elem_id]
        self._modificato(tipo=tipo, id=elem_id)

    @callback
    def async_salva_blocco(self, voci: list[dict[str, Any]], vuote_cancellano: bool) -> dict[str, Any]:
        """Molte schede insieme (es. import CSV). Le righe valide vengono salvate, le altre segnalate."""
        salvate = 0
        errori: list[dict[str, Any]] = []
        for indice, voce in enumerate(voci):
            tipo = voce.get("tipo")
            elem_id = str(voce.get("id") or "").strip()
            valori = dict(voce.get("valori") or {})
            if not vuote_cancellano:
                valori = {k: v for k, v in valori.items() if v not in (None, "") and v != []}
            try:
                self._controlla_tipo(tipo)
                if not elem_id:
                    raise HomeDBError("Elemento non specificato")
                modello = self._modello_per(tipo, str(voce.get("modello") or ""))
                if not valori:
                    continue
                normalizzati = self._valida_valori(modello, valori)
            except HomeDBError as err:
                errori.append({"riga": indice, "id": elem_id, "errore": str(err)})
                continue
            self._applica(tipo, elem_id, modello, normalizzati, False)
            salvate += 1
        if salvate:
            self._modificato(blocco=True)
        return {"salvate": salvate, "errori": errori}

    @callback
    def async_rinomina(self, tipo: str, vecchio: str, nuovo: str) -> None:
        """Sposta la scheda quando un elemento cambia id (rinomina di entity_id)."""
        per_tipo = self.schede[tipo]
        if vecchio not in per_tipo or vecchio == nuovo:
            return
        spostata = per_tipo.pop(vecchio)
        if nuovo in per_tipo:  # c'era già una scheda: unisce, prevale la più recente (nuovo)
            for mod, valori in per_tipo[nuovo]["valori"].items():
                spostata["valori"][mod] = {**spostata["valori"].get(mod, {}), **valori}
        per_tipo[nuovo] = spostata
        _LOGGER.debug("Scheda HomeDB spostata %s %s -> %s", tipo, vecchio, nuovo)
        self._modificato(tipo=tipo, id=nuovo, vecchio_id=vecchio)

    @callback
    def valori_ereditati(self, entity_id: str) -> dict[str, dict[str, Any]]:
        """Valori dell'entità uniti sopra quelli del suo dispositivo e della sua area."""
        voce = er.async_get(self.hass).async_get(entity_id)
        area_id = voce.area_id if voce else None
        device_id = voce.device_id if voce else None
        if device_id and not area_id:
            device = dr.async_get(self.hass).async_get(device_id)
            area_id = device.area_id if device else None
        unione: dict[str, dict[str, Any]] = {}
        for tipo, elem_id in ((TIPO_AREA, area_id), (TIPO_DISPOSITIVO, device_id), (TIPO_ENTITA, entity_id)):
            if not elem_id:
                continue
            for mod, valori in self.schede[tipo].get(elem_id, {}).get("valori", {}).items():
                unione.setdefault(mod, {}).update(valori)
        return deepcopy(unione)

    # ------------------------------------------------------------------ orfani

    @callback
    def esiste(self, tipo: str, elem_id: str) -> bool:
        if tipo == TIPO_ENTITA:
            return er.async_get(self.hass).async_get(elem_id) is not None or self.hass.states.get(elem_id) is not None
        if tipo == TIPO_DISPOSITIVO:
            return dr.async_get(self.hass).async_get(elem_id) is not None
        return ar.async_get(self.hass).async_get_area(elem_id) is not None

    @callback
    def orfani(self) -> list[dict[str, Any]]:
        """Dati senza più un riferimento: elemento sparito, modello eliminato, campo tolto."""
        out: list[dict[str, Any]] = []
        for tipo in TIPI_ELEMENTO:
            for elem_id, scheda in self.schede[tipo].items():
                if not self.esiste(tipo, elem_id):
                    out.append({"tipo": tipo, "id": elem_id, "motivo": "elemento", "valori": deepcopy(scheda["valori"])})
                    continue
                for mod_id, valori in scheda["valori"].items():
                    modello = self.modelli.get(mod_id)
                    if modello is None:
                        out.append({"tipo": tipo, "id": elem_id, "motivo": "modello", "modello": mod_id,
                                    "valori": deepcopy(valori)})
                        continue
                    noti = {c["id"] for c in modello["campi"]}
                    extra = {k: v for k, v in valori.items() if k not in noti}
                    if extra:
                        out.append({"tipo": tipo, "id": elem_id, "motivo": "campo", "modello": mod_id,
                                    "valori": deepcopy(extra)})
        return out

    @callback
    def async_elimina_orfani(self) -> int:
        orfani = self.orfani()
        for o in orfani:
            per_tipo = self.schede[o["tipo"]]
            if o["motivo"] == "elemento":
                per_tipo.pop(o["id"], None)
                continue
            scheda = per_tipo.get(o["id"])
            if scheda is None:
                continue
            if o["motivo"] == "modello":
                scheda["valori"].pop(o["modello"], None)
            else:
                valori = scheda["valori"].get(o["modello"], {})
                for chiave in o["valori"]:
                    valori.pop(chiave, None)
                if not valori:
                    scheda["valori"].pop(o["modello"], None)
            if not scheda["valori"]:
                del per_tipo[o["id"]]
        if orfani:
            self._modificato(blocco=True)
        return len(orfani)

    # ------------------------------------------------------------------ esporta / importa

    @callback
    def esporta(self) -> dict[str, Any]:
        return {
            "formato": EXPORT_FORMAT,
            "versione": STORAGE_VERSION,
            "versione_homedb": VERSION,
            "esportato": dt_util.now().isoformat(),
            "modelli": deepcopy(list(self.modelli.values())),
            "schede": deepcopy(self.schede),
        }

    @callback
    def async_importa(self, data: dict[str, Any], modo: str) -> dict[str, int]:
        """Importa un export HomeDB. modo: 'unisci' oppure 'sostituisci' (svuota prima).

        Tutto viene validato prima di cambiare qualcosa: in caso di errori non cambia nulla.
        """
        if data.get("formato") != EXPORT_FORMAT:
            raise HomeDBError("Il file non è un export di HomeDB")
        if modo not in ("unisci", "sostituisci"):
            raise HomeDBError("Modalità di import non valida")

        modelli = {} if modo == "sostituisci" else deepcopy(self.modelli)
        for raw in data.get("modelli", []):
            if not raw.get("id"):
                raise HomeDBError(f"Modello senza id nell'import: {raw.get('nome')}")
            modello = valida_modello(raw)
            modelli[modello["id"]] = modello

        schede = {t: {} for t in TIPI_ELEMENTO} if modo == "sostituisci" else deepcopy(self.schede)
        errori: list[str] = []
        conteggio = 0
        for tipo, per_tipo in (data.get("schede") or {}).items():
            if tipo not in TIPI_ELEMENTO:
                errori.append(f"tipo di elemento sconosciuto: {tipo}")
                continue
            for elem_id, scheda in per_tipo.items():
                for mod_id, valori in (scheda.get("valori") or {}).items():
                    modello = modelli.get(mod_id)
                    campi = {c["id"]: c for c in modello["campi"]} if modello else {}
                    for chiave, raw_val in (valori or {}).items():
                        campo = campi.get(chiave)
                        try:
                            # i valori senza modello/campo si conservano così come sono (orfani)
                            valore = normalizza(campo, raw_val) if campo else raw_val
                        except ValoreNonValido as err:
                            errori.append(f"{elem_id} / {campo['nome']}: {err}")
                            continue
                        if valore is None:
                            continue
                        dest = schede[tipo].setdefault(elem_id, {"valori": {}})
                        dest["valori"].setdefault(mod_id, {})[chiave] = valore
                        dest["aggiornata"] = scheda.get("aggiornata") or dt_util.now().isoformat()
                        conteggio += 1
        if errori:
            mostrati = "; ".join(errori[:10])
            altri = f" (e altri {len(errori) - 10})" if len(errori) > 10 else ""
            raise HomeDBError(f"Import annullato, errori: {mostrati}{altri}")

        self.modelli = modelli
        self.schede = schede
        self._modificato(modelli=True, blocco=True)
        return {"modelli": len(modelli), "valori": conteggio}


@callback
def async_get_store(hass: HomeAssistant) -> HomeDBStore:
    store: HomeDBStore | None = hass.data.get(DOMAIN)
    if store is None:
        raise HomeDBError("HomeDB non è configurato")
    return store
