"""Validazione e normalizzazione dei valori dei campi HomeDB.

Solo libreria standard, così si può testare anche senza Home Assistant.
Ogni validatore accetta input "morbido" (stringhe dal pannello o da un CSV,
formati italiani come "1,5" o "31/12/2024") e restituisce un valore
normalizzato e serializzabile in JSON. Un valore vuoto restituisce None
(= nessun valore).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from datetime import date, datetime
import ipaddress
import math
import re
from typing import Any
from urllib.parse import urlparse

MAX_TESTO = 1024
MAX_TESTO_LUNGO = 10000
MAX_TAG = 64
MAX_ELEMENTI = 500

_VERO = {"true", "1", "yes", "y", "on", "si", "sì", "s", "vero"}
_FALSO = {"false", "0", "no", "n", "off", "falso"}
_ENTITY_ID = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")


class ValoreNonValido(ValueError):
    """Il valore non rispetta il tipo del campo."""


def vuoto(value: Any) -> bool:
    """True se il valore significa "nessun valore"."""
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    return False


def _dividi(value: Any, separatori: str = r"[,;\n]") -> list[str]:
    if isinstance(value, str):
        parti = re.split(separatori, value)
    elif isinstance(value, (list, tuple, set)):
        parti = [str(v) for v in value]
    else:
        parti = [str(value)]
    return [p.strip() for p in parti if p is not None and str(p).strip()]


def _senza_doppioni(items: Iterable[str]) -> list[str]:
    visti: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in visti:
            visti.add(item)
            out.append(item)
    return out


def _numero(value: Any) -> float:
    if isinstance(value, bool):
        raise ValoreNonValido("numero non valido")
    if isinstance(value, (int, float)):
        num = float(value)
    else:
        testo = str(value).strip().replace(" ", "").replace(" ", "")
        if "," in testo and "." in testo:
            testo = testo.replace(".", "").replace(",", ".")  # 1.234,5
        else:
            testo = testo.replace(",", ".")
        try:
            num = float(testo)
        except ValueError as err:
            raise ValoreNonValido(f"numero non valido: {value}") from err
    if math.isnan(num) or math.isinf(num):
        raise ValoreNonValido("numero non valido")
    return num


def _num_out(num: float) -> int | float:
    return int(num) if num.is_integer() and abs(num) < 2**53 else round(num, 9)


# --------------------------------------------------------------------------- tipi


def _testo(value: Any, campo: Mapping[str, Any]) -> str:
    testo = str(value).strip()
    if len(testo) > MAX_TESTO:
        raise ValoreNonValido(f"testo troppo lungo (massimo {MAX_TESTO} caratteri)")
    return testo


def _testo_lungo(value: Any, campo: Mapping[str, Any]) -> str:
    testo = str(value).strip()
    if len(testo) > MAX_TESTO_LUNGO:
        raise ValoreNonValido(f"testo troppo lungo (massimo {MAX_TESTO_LUNGO} caratteri)")
    return testo


def _numero_campo(value: Any, campo: Mapping[str, Any]) -> int | float:
    num = _numero(value)
    minimo, massimo = campo.get("min"), campo.get("max")
    if minimo is not None and num < minimo:
        raise ValoreNonValido(f"{_num_out(num)} è minore del minimo ({minimo})")
    if massimo is not None and num > massimo:
        raise ValoreNonValido(f"{_num_out(num)} è maggiore del massimo ({massimo})")
    return _num_out(num)


def _si_no(value: Any, campo: Mapping[str, Any]) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    testo = str(value).strip().lower()
    if testo in _VERO:
        return True
    if testo in _FALSO:
        return False
    raise ValoreNonValido(f"valore sì/no non valido: {value}")


def _opzione(item: str, opzioni: list[str]) -> str:
    if item in opzioni:
        return item
    basso = item.casefold()
    for opz in opzioni:
        if opz.casefold() == basso:
            return opz
    raise ValoreNonValido(f"'{item}' non è tra le opzioni ammesse ({', '.join(opzioni)})")


def _scelta(value: Any, campo: Mapping[str, Any]) -> str:
    return _opzione(str(value).strip(), list(campo.get("opzioni") or []))


def _scelta_multipla(value: Any, campo: Mapping[str, Any]) -> list[str]:
    opzioni = list(campo.get("opzioni") or [])
    return _senza_doppioni(_opzione(i, opzioni) for i in _dividi(value))


def _tag(value: Any, campo: Mapping[str, Any]) -> list[str]:
    items = _senza_doppioni(_dividi(value))
    for item in items:
        if len(item) > MAX_TAG:
            raise ValoreNonValido(f"etichetta troppo lunga: {item[:20]}…")
    return items


def _data(value: Any, campo: Mapping[str, Any]) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    testo = str(value).strip().split("T", 1)[0]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(testo, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValoreNonValido(f"data non valida (AAAA-MM-GG o GG/MM/AAAA): {value}")


def _coordinate(value: Any) -> list[int | float]:
    """Un punto: [x, y] o [x, y, z]. Accetta lista, dict o testo "x, y"."""
    if isinstance(value, Mapping):
        if "lat" in value or "latitude" in value:
            chiavi = ["lat", "lon"] if "lat" in value else ["latitude", "longitude"]
        else:
            chiavi = ["x", "y"]
        if "z" in value:
            chiavi.append("z")
        try:
            items: list[Any] = [value[k] for k in chiavi]
        except KeyError as err:
            raise ValoreNonValido("punto non valido") from err
    elif isinstance(value, str):
        testo = value.strip().strip("[]()")
        # "4,98; 1,75" -> virgola decimale, ';' separa. Altrimenti separa la ','.
        items = _dividi(testo, r";") if ";" in testo else _dividi(testo, r"[,\s]+")
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        raise ValoreNonValido("punto non valido")
    if len(items) not in (2, 3):
        raise ValoreNonValido(f"punto non valido: servono 2 o 3 numeri (x, y[, z]), ricevuto {value}")
    return [_num_out(_numero(i)) for i in items]


def _punto(value: Any, campo: Mapping[str, Any]) -> list[int | float]:
    return _coordinate(value)


def _righe(value: Any) -> list[Any]:
    if isinstance(value, str):
        return [r for r in (x.strip() for x in value.splitlines()) if r]
    if isinstance(value, (list, tuple)):
        return list(value)
    raise ValoreNonValido("elenco non valido")


def _punti(value: Any, campo: Mapping[str, Any]) -> list[list[int | float]]:
    righe = _righe(value)
    if len(righe) > MAX_ELEMENTI:
        raise ValoreNonValido(f"troppi punti (massimo {MAX_ELEMENTI})")
    return [_coordinate(r) for r in righe]


def _segmento(value: Any) -> dict[str, Any]:
    if isinstance(value, Mapping):
        if "posizione" not in value:
            raise ValoreNonValido("segmento senza posizione")
        out: dict[str, Any] = {"posizione": _coordinate(value["posizione"])}
        for chiave in ("lunghezza", "rotazione"):
            if not vuoto(value.get(chiave)):
                out[chiave] = _num_out(_numero(value[chiave]))
        return out
    # testo "x, y, lunghezza, rotazione" oppure lista di numeri
    numeri = _dividi(value, r";") if isinstance(value, str) and ";" in value else (
        _dividi(value, r"[,\s]+") if isinstance(value, str) else list(value)
    )
    if len(numeri) not in (2, 3, 4):
        raise ValoreNonValido(f"segmento non valido (x, y, lunghezza, rotazione): {value}")
    nums = [_num_out(_numero(n)) for n in numeri]
    out = {"posizione": nums[:2]}
    if len(nums) > 2:
        out["lunghezza"] = nums[2]
    if len(nums) > 3:
        out["rotazione"] = nums[3]
    return out


def _segmenti(value: Any, campo: Mapping[str, Any]) -> list[dict[str, Any]]:
    righe = _righe(value)
    if len(righe) > MAX_ELEMENTI:
        raise ValoreNonValido(f"troppi segmenti (massimo {MAX_ELEMENTI})")
    return [_segmento(r) for r in righe]


def _entita(value: Any, campo: Mapping[str, Any]) -> str:
    testo = str(value).strip().lower()
    if not _ENTITY_ID.match(testo):
        raise ValoreNonValido(f"id entità non valido (es. light.cucina): {value}")
    return testo


_HEX6 = re.compile(r"^#?([0-9a-fA-F]{6})$")
_HEX3 = re.compile(r"^#?([0-9a-fA-F]{3})$")


def _colore(value: Any, campo: Mapping[str, Any]) -> str:
    if isinstance(value, (list, tuple)) and len(value) == 3:
        try:
            rgb = [int(v) for v in value]
        except (TypeError, ValueError) as err:
            raise ValoreNonValido("colore RGB non valido") from err
        if any(c < 0 or c > 255 for c in rgb):
            raise ValoreNonValido("colore RGB non valido")
        return "#{:02x}{:02x}{:02x}".format(*rgb)
    testo = str(value).strip()
    if m := _HEX6.match(testo):
        return "#" + m.group(1).lower()
    if m := _HEX3.match(testo):
        return "#" + "".join(c * 2 for c in m.group(1)).lower()
    raise ValoreNonValido(f"colore non valido (atteso #RRGGBB): {value}")


def _ip(value: Any, campo: Mapping[str, Any]) -> str:
    testo = str(value).strip()
    try:
        if "/" in testo:
            return str(ipaddress.ip_interface(testo))
        return str(ipaddress.ip_address(testo))
    except ValueError as err:
        raise ValoreNonValido(f"indirizzo IP non valido: {value}") from err


def _mac(value: Any, campo: Mapping[str, Any]) -> str:
    raw = re.sub(r"[:\-.\s]", "", str(value).strip())
    if not re.fullmatch(r"[0-9a-fA-F]{12}", raw):
        raise ValoreNonValido(f"indirizzo MAC non valido: {value}")
    raw = raw.upper()
    return ":".join(raw[i : i + 2] for i in range(0, 12, 2))


def _knx_uno(item: str) -> str:
    def interi(parti: list[str]) -> list[int]:
        try:
            return [int(p) for p in parti]
        except ValueError as err:
            raise ValoreNonValido(f"indirizzo KNX non valido: {item}") from err

    if "/" in item:
        parti = interi(item.split("/"))
        if len(parti) == 3 and 0 <= parti[0] <= 31 and 0 <= parti[1] <= 7 and 0 <= parti[2] <= 255:
            return "/".join(map(str, parti))
        if len(parti) == 2 and 0 <= parti[0] <= 31 and 0 <= parti[1] <= 2047:
            return "/".join(map(str, parti))
    elif "." in item:
        parti = interi(item.split("."))
        if len(parti) == 3 and 0 <= parti[0] <= 15 and 0 <= parti[1] <= 15 and 0 <= parti[2] <= 255:
            return ".".join(map(str, parti))
    raise ValoreNonValido(
        f"indirizzo KNX non valido: {item} (di gruppo 0-31/0-7/0-255 o fisico 0-15.0-15.0-255)"
    )


def _knx(value: Any, campo: Mapping[str, Any]) -> list[str]:
    return _senza_doppioni(_knx_uno(i) for i in _dividi(value, r"[,;\n\s]+"))


def _url(value: Any, campo: Mapping[str, Any]) -> str:
    testo = str(value).strip()
    parsed = urlparse(testo)
    if not parsed.scheme or not (parsed.netloc or parsed.scheme in ("mailto", "tel")):
        raise ValoreNonValido(f"URL non valido: {value}")
    if len(testo) > MAX_TESTO:
        raise ValoreNonValido("URL troppo lungo")
    return testo


VALIDATORI: dict[str, Callable[[Any, Mapping[str, Any]], Any]] = {
    "testo": _testo,
    "testo_lungo": _testo_lungo,
    "numero": _numero_campo,
    "scelta": _scelta,
    "scelta_multipla": _scelta_multipla,
    "si_no": _si_no,
    "data": _data,
    "punto": _punto,
    "punti": _punti,
    "segmenti": _segmenti,
    "entita": _entita,
    "colore": _colore,
    "ip": _ip,
    "mac": _mac,
    "knx": _knx,
    "url": _url,
    "tag": _tag,
}


def normalizza(campo: Mapping[str, Any], value: Any) -> Any:
    """Valida e normalizza il valore di un campo. None se il valore è vuoto."""
    if vuoto(value):
        return None
    validatore = VALIDATORI.get(campo.get("tipo", ""))
    if validatore is None:
        raise ValoreNonValido(f"tipo di campo sconosciuto: {campo.get('tipo')}")
    risultato = validatore(value, campo)
    return None if vuoto(risultato) else risultato
