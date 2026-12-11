"""API REST di HomeDB per i sistemi esterni.

Autenticazione: token di accesso a lunga durata di Home Assistant
(Profilo → Sicurezza → Token di accesso a lunga durata), header
"Authorization: Bearer <token>".

  GET  /api/homedb/esporta                            -> export completo JSON (modelli + schede)
  GET  /api/homedb/esporta?formato=csv&tipo=device    -> CSV (separatore ';', per Excel)
  GET  /api/homedb/modelli                            -> modelli
  GET  /api/homedb/schede/{tipo}                      -> schede di entity | device | area
  GET  /api/homedb/schede/{tipo}/{id}[?eredita=1]     -> scheda di un elemento
  POST /api/homedb/schede/{tipo}/{id}                 -> {"modello": "...", "valori": {...}} (solo admin)
"""

from __future__ import annotations

import csv
from http import HTTPStatus
import io
from typing import Any

from aiohttp import web

from homeassistant.components.http import HomeAssistantView, require_admin
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er

from .const import TIPI_ELEMENTO, TIPO_DISPOSITIVO, TIPO_ENTITA
from .store import HomeDBError, async_get_store


def _cella(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "sì" if value else "no"
    if isinstance(value, list):
        if value and isinstance(value[0], dict):  # segmenti
            return "\n".join(
                ", ".join(str(n) for n in [*s["posizione"], s.get("lunghezza", ""), s.get("rotazione", "")] if n != "")
                for s in value
            )
        if value and isinstance(value[0], list):  # punti
            return "\n".join(", ".join(str(n) for n in p) for p in value)
        return ", ".join(str(v) for v in value)
    return str(value)


def nome_e_area(hass: HomeAssistant, tipo: str, elem_id: str) -> tuple[str, str]:
    """(nome, nome dell'area) di un elemento, per quanto possibile."""
    aree = ar.async_get(hass)
    area_id: str | None = None
    if tipo == TIPO_ENTITA:
        voce = er.async_get(hass).async_get(elem_id)
        stato = hass.states.get(elem_id)
        nome = (stato.name if stato else None) or (voce and (voce.name or voce.original_name)) or elem_id
        if voce:
            area_id = voce.area_id
            if not area_id and voce.device_id:
                device = dr.async_get(hass).async_get(voce.device_id)
                area_id = device.area_id if device else None
    elif tipo == TIPO_DISPOSITIVO:
        device = dr.async_get(hass).async_get(elem_id)
        nome = (device.name_by_user or device.name or elem_id) if device else elem_id
        area_id = device.area_id if device else None
    else:
        area = aree.async_get_area(elem_id)
        return (area.name if area else elem_id), ""
    area = aree.async_get_area(area_id) if area_id else None
    return nome, area.name if area else ""


def genera_csv(hass: HomeAssistant, tipo: str) -> str:
    """CSV di tutte le schede di un tipo: una colonna 'modello.campo' per ogni campo."""
    store = async_get_store(hass)
    colonne = [
        (m["id"], c["id"]) for m in store.modelli.values() if tipo in m["ambiti"] for c in m["campi"]
    ]
    out = io.StringIO()
    scrittore = csv.writer(out, delimiter=";", lineterminator="\r\n")
    scrittore.writerow(["tipo", "id", "nome", "area", *[f"{m}.{c}" for m, c in colonne]])
    for elem_id, scheda in sorted(store.schede[tipo].items()):
        nome, area = nome_e_area(hass, tipo, elem_id)
        valori = scheda["valori"]
        scrittore.writerow(
            [tipo, elem_id, nome, area, *[_cella(valori.get(m, {}).get(c)) for m, c in colonne]]
        )
    return "﻿" + out.getvalue()  # BOM: Excel apre correttamente l'UTF-8


class _Base(HomeAssistantView):
    requires_auth = True


class VistaEsporta(_Base):
    url = "/api/homedb/esporta"
    name = "api:homedb:esporta"

    async def get(self, request: web.Request) -> web.Response:
        hass: HomeAssistant = request.app["hass"]
        try:
            store = async_get_store(hass)
            if request.query.get("formato") == "csv":
                tipo = request.query.get("tipo", TIPO_DISPOSITIVO)
                if tipo not in TIPI_ELEMENTO:
                    return self.json_message("tipo non valido (entity, device, area)", HTTPStatus.BAD_REQUEST)
                return web.Response(
                    text=genera_csv(hass, tipo),
                    content_type="text/csv",
                    charset="utf-8",
                    headers={"Content-Disposition": f'attachment; filename="homedb_{tipo}.csv"'},
                )
            return self.json(store.esporta())
        except HomeDBError as err:
            return self.json_message(str(err), HTTPStatus.SERVICE_UNAVAILABLE)


class VistaModelli(_Base):
    url = "/api/homedb/modelli"
    name = "api:homedb:modelli"

    async def get(self, request: web.Request) -> web.Response:
        try:
            return self.json(list(async_get_store(request.app["hass"]).modelli.values()))
        except HomeDBError as err:
            return self.json_message(str(err), HTTPStatus.SERVICE_UNAVAILABLE)


class VistaSchede(_Base):
    url = "/api/homedb/schede/{tipo}"
    name = "api:homedb:schede"

    async def get(self, request: web.Request, tipo: str) -> web.Response:
        if tipo not in TIPI_ELEMENTO:
            return self.json_message("tipo non valido (entity, device, area)", HTTPStatus.BAD_REQUEST)
        try:
            return self.json(async_get_store(request.app["hass"]).schede[tipo])
        except HomeDBError as err:
            return self.json_message(str(err), HTTPStatus.SERVICE_UNAVAILABLE)


class VistaScheda(_Base):
    url = "/api/homedb/schede/{tipo}/{elem_id}"
    name = "api:homedb:scheda"

    async def get(self, request: web.Request, tipo: str, elem_id: str) -> web.Response:
        try:
            store = async_get_store(request.app["hass"])
            if request.query.get("eredita") in ("1", "true") and tipo == TIPO_ENTITA:
                scheda = {"valori": store.valori_ereditati(elem_id)}
            else:
                scheda = store.scheda(tipo, elem_id)
            return self.json({"tipo": tipo, "id": elem_id, **scheda})
        except HomeDBError as err:
            return self.json_message(str(err), HTTPStatus.BAD_REQUEST)

    @require_admin
    async def post(self, request: web.Request, tipo: str, elem_id: str) -> web.Response:
        try:
            corpo = await request.json()
        except ValueError:
            return self.json_message("JSON non valido", HTTPStatus.BAD_REQUEST)
        if not isinstance(corpo, dict) or not isinstance(corpo.get("valori"), dict) or not corpo.get("modello"):
            return self.json_message(
                'Atteso {"modello": "...", "valori": {"campo": valore}}', HTTPStatus.BAD_REQUEST
            )
        try:
            scheda = async_get_store(request.app["hass"]).async_salva_scheda(
                tipo, elem_id, str(corpo["modello"]), corpo["valori"], bool(corpo.get("sostituisci", False))
            )
        except HomeDBError as err:
            return self.json_message(str(err), HTTPStatus.BAD_REQUEST)
        return self.json({"tipo": tipo, "id": elem_id, **scheda})


def async_register_http(hass: HomeAssistant) -> None:
    for vista in (VistaEsporta, VistaModelli, VistaSchede, VistaScheda):
        hass.http.register_view(vista())
