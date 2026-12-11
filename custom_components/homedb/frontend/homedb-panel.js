/*
 * HomeDB — pannello per Home Assistant.
 * Web component senza dipendenze né build. Parla con l'integrazione via WebSocket
 * (homedb/*) e usa i registri già presenti nell'oggetto hass (entità, dispositivi, aree).
 */

const NOMI_TIPO = { entity: "Entità", device: "Dispositivi", area: "Aree" };
const NOMI_TIPO_SING = { entity: "Entità", device: "Dispositivo", area: "Area" };
const NOMI_CAMPO = {
  testo: "Testo", testo_lungo: "Testo lungo", numero: "Numero", scelta: "Scelta",
  scelta_multipla: "Scelta multipla", si_no: "Sì / No", data: "Data", punto: "Punto (x, y)",
  punti: "Punti", segmenti: "Segmenti", entita: "Entità", colore: "Colore", ip: "Indirizzo IP",
  mac: "Indirizzo MAC", knx: "Indirizzi KNX", url: "URL", tag: "Etichette libere",
};
const SUGGERIMENTI = {
  punto: "x, y  (metri)", punti: "un punto per riga: x, y", segmenti: "un segmento per riga: x, y, lunghezza, rotazione",
  ip: "192.168.1.10", mac: "AA:BB:CC:DD:EE:FF", knx: "1/2/3, 1/2/4  oppure  1.1.10", url: "https://…",
  entita: "light.cucina", tag: "separate da virgola", colore: "#ffaa00",
};
// campi che "Importa da HA" può riempire, cercati per id in qualunque modello
const DA_HA = {
  marca: (d) => d.manufacturer, modello: (d) => d.model, seriale: (d) => d.serial_number,
  mac: (d) => (d.connections || []).find((c) => c[0] === "mac")?.[1],
};
const MAX_COLONNE = 6;

/* Elementi "tecnici": poco attinenti agli oggetti fisici della casa. Nascosti di default
   (filtro "Mostra"), ma sempre visibili se hanno già una scheda. */
const DOMINI_TECNICI = {
  update: "aggiornamento", conversation: "assistente", tts: "voce", stt: "voce", wake_word: "voce",
  ai_task: "assistente", zone: "zona", sun: "sistema", person: "persona", device_tracker: "posizione",
  weather: "servizio", calendar: "servizio", todo: "servizio", notify: "servizio", image_processing: "servizio",
  geo_location: "servizio", tag: "sistema", automation: "automazione", script: "automazione",
  scene: "automazione", schedule: "helper", counter: "helper", timer: "helper", group: "helper",
  persistent_notification: "sistema",
};
const PIATTAFORME_TECNICHE = ["hassio", "backup", "sun", "hacs", "cloud", "analytics", "homeassistant_alerts"];
const MOSTRA = [["casa", "Elementi della casa"], ["tutti", "Tutti"], ["tecnici", "Solo tecnici"]];

function motivoTecnico(el) {
  const d = el.dispositivo;
  if (el.tipo === "area") return "";
  if (d && (d.entry_type === "service" || (d.identifiers || []).some((i) => PIATTAFORME_TECNICHE.includes(i[0]))))
    return (d.identifiers || []).some((i) => i[0] === "hassio") ? "app" : "servizio";
  if (el.tipo === "device") return "";
  if (DOMINI_TECNICI[el.dominio]) return DOMINI_TECNICI[el.dominio];
  if (el.dominio.startsWith("input_")) return "helper";
  const e = el.registro;
  if (e?.entity_category === "diagnostic") return "diagnostica";
  if (e?.entity_category === "config") return "configurazione";
  if (e?.hidden) return "nascosta";
  if (PIATTAFORME_TECNICHE.includes(e?.platform)) return "sistema";
  return "";
}

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const vuoto = (v) => v === null || v === undefined || v === "" || (Array.isArray(v) && v.length === 0);

function aTesto(campo, v) {
  if (vuoto(v)) return "";
  if (campo.tipo === "punti") return v.map((p) => p.join(", ")).join("\n");
  if (campo.tipo === "segmenti")
    return v.map((s) => [...s.posizione, s.lunghezza ?? "", s.rotazione ?? ""].filter((x) => x !== "").join(", ")).join("\n");
  if (Array.isArray(v)) return v.join(", ");
  if (typeof v === "boolean") return v ? "true" : "false";
  return String(v);
}

function mostra(campo, v) {
  if (vuoto(v)) return "";
  if (typeof v === "boolean") return v ? "Sì" : "No";
  if (campo?.tipo === "punti") return `${v.length} punti`;
  if (campo?.tipo === "segmenti") return `${v.length} segmenti`;
  if (Array.isArray(v)) return v.join(", ");
  return String(v) + (campo?.unita ? ` ${campo.unita}` : "");
}

function scarica(nome, contenuto, tipo) {
  const blob = contenuto instanceof Blob ? contenuto : new Blob([contenuto], { type: tipo });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = nome;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}

function leggiFile(file) {
  return new Promise((ok, ko) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result));
    r.onerror = () => ko(r.error);
    r.readAsText(file, "utf-8");
  });
}

/* CSV con virgolette, separatore ';' o ',' (rilevato dalla prima riga) */
function parseCSV(testo) {
  testo = testo.replace(/^﻿/, "");
  const primaRiga = testo.split(/\r?\n/, 1)[0] || "";
  const sep = (primaRiga.match(/;/g) || []).length >= (primaRiga.match(/,/g) || []).length ? ";" : ",";
  const righe = [];
  let riga = [], cella = "", virgolette = false;
  for (let i = 0; i < testo.length; i++) {
    const c = testo[i];
    if (virgolette) {
      if (c === '"' && testo[i + 1] === '"') { cella += '"'; i++; }
      else if (c === '"') virgolette = false;
      else cella += c;
    } else if (c === '"') virgolette = true;
    else if (c === sep) { riga.push(cella); cella = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && testo[i + 1] === "\n") i++;
      riga.push(cella); righe.push(riga); riga = []; cella = "";
    } else cella += c;
  }
  if (cella !== "" || riga.length) { riga.push(cella); righe.push(riga); }
  return righe.filter((r) => r.some((x) => x.trim() !== ""));
}

const STILE = `
:host { display:block; min-height:100%; background:var(--primary-background-color); color:var(--primary-text-color);
  font-family:var(--ha-font-family-body, Roboto, "Segoe UI", sans-serif); font-size:14px; }
* { box-sizing:border-box; }
.barra { display:flex; align-items:center; gap:8px; height:var(--header-height,56px); padding:0 12px;
  background:var(--app-header-background-color, var(--primary-color)); color:var(--app-header-text-color, #fff);
  border-bottom:var(--app-header-border-bottom, none); position:sticky; top:0; z-index:2; }
.barra h1 { font-size:20px; font-weight:400; margin:0 12px 0 4px; white-space:nowrap; }
.schede-nav { display:flex; gap:4px; overflow-x:auto; }
.schede-nav button { background:none; border:0; color:inherit; opacity:.75; padding:8px 14px; border-radius:18px; cursor:pointer; font:inherit; }
.schede-nav button.attiva { opacity:1; background:rgba(255,255,255,.18); font-weight:500; }
.contenuto { padding:16px; max-width:1400px; margin:0 auto; }
.card { background:var(--card-background-color, #fff); border-radius:var(--ha-card-border-radius,12px);
  border:1px solid var(--divider-color); box-shadow:var(--ha-card-box-shadow, none); padding:16px; margin-bottom:16px; }
.card h2 { font-size:16px; font-weight:500; margin:0 0 12px; }
.filtri { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:12px; }
.segmenti { display:inline-flex; border:1px solid var(--divider-color); border-radius:18px; overflow:hidden; }
.segmenti button { border:0; background:none; color:var(--primary-text-color); padding:6px 14px; cursor:pointer; font:inherit; }
.segmenti button.attiva { background:var(--primary-color); color:var(--text-primary-color, #fff); }
input, select, textarea { font:inherit; color:var(--primary-text-color); background:var(--input-fill-color, var(--secondary-background-color));
  border:1px solid var(--divider-color); border-radius:8px; padding:7px 9px; min-width:0; }
input:focus, select:focus, textarea:focus { outline:2px solid var(--primary-color); outline-offset:-1px; }
textarea { width:100%; min-height:70px; resize:vertical; }
input[type=checkbox] { width:18px; height:18px; accent-color:var(--primary-color); }
input[type=color] { padding:0; width:38px; height:34px; border-radius:8px; }
.cerca { flex:1 1 220px; }
button.btn { font:inherit; border-radius:18px; padding:7px 16px; cursor:pointer; border:1px solid var(--primary-color);
  background:var(--primary-color); color:var(--text-primary-color, #fff); white-space:nowrap; }
button.btn.sec { background:none; color:var(--primary-color); }
button.btn.peric { background:none; border-color:var(--error-color, #db4437); color:var(--error-color, #db4437); }
button.btn:disabled { opacity:.5; cursor:default; }
button.icona { background:none; border:0; cursor:pointer; color:var(--secondary-text-color); font-size:16px; padding:4px 6px; border-radius:6px; }
button.icona:hover { background:var(--secondary-background-color); }
table { width:100%; border-collapse:collapse; }
th, td { text-align:left; padding:8px; border-bottom:1px solid var(--divider-color); vertical-align:top; }
th { font-weight:500; color:var(--secondary-text-color); font-size:12px; text-transform:uppercase; letter-spacing:.03em; }
tbody tr.cliccabile { cursor:pointer; }
tbody tr.cliccabile:hover { background:var(--secondary-background-color); }
.sub { color:var(--secondary-text-color); font-size:12px; word-break:break-all; }
.badge { display:inline-block; font-size:11px; padding:2px 8px; border-radius:10px; margin:0 4px 2px 0;
  background:var(--secondary-background-color); border:1px solid var(--divider-color); }
.badge.ok { border-color:var(--success-color, #43a047); color:var(--success-color, #43a047); }
.badge.att { border-color:var(--warning-color, #ffa600); color:var(--warning-color, #ffa600); }
.swatch { display:inline-block; width:14px; height:14px; border-radius:4px; vertical-align:middle; margin-right:4px; border:1px solid var(--divider-color); }
.vuoto { color:var(--secondary-text-color); padding:24px; text-align:center; }
.altri { text-align:center; padding:12px; }
a { color:var(--primary-color); }
.msg { position:fixed; left:50%; bottom:24px; transform:translateX(-50%); background:var(--primary-text-color); color:var(--primary-background-color);
  padding:10px 18px; border-radius:8px; z-index:20; max-width:90vw; box-shadow:0 4px 12px rgba(0,0,0,.3); }
.msg.errore { background:var(--error-color, #db4437); color:#fff; }
dialog { border:0; border-radius:16px; padding:0; width:min(860px, 96vw); max-height:92vh; background:var(--card-background-color, #fff);
  color:var(--primary-text-color); box-shadow:0 10px 40px rgba(0,0,0,.4); }
dialog::backdrop { background:rgba(0,0,0,.5); }
.dlg-testa { padding:16px 20px 8px; border-bottom:1px solid var(--divider-color); }
.dlg-testa h2 { margin:0; font-size:18px; font-weight:500; }
.dlg-corpo:focus, .dlg-corpo:focus-visible { outline:none; }
.dlg-corpo { padding:12px 20px; overflow:auto; max-height:calc(92vh - 140px); }
.dlg-piede { display:flex; gap:8px; justify-content:flex-end; padding:12px 20px; border-top:1px solid var(--divider-color); flex-wrap:wrap; }
.dlg-piede .spazio { flex:1; }
details.sezione { border:1px solid var(--divider-color); border-radius:12px; margin:10px 0; }
details.sezione > summary { padding:10px 14px; cursor:pointer; font-weight:500; list-style:none; display:flex; gap:8px; align-items:center; }
details.sezione > summary::-webkit-details-marker { display:none; }
.griglia { display:grid; grid-template-columns:repeat(auto-fill, minmax(240px, 1fr)); gap:12px; padding:4px 14px 14px; }
.campo { display:flex; flex-direction:column; gap:4px; }
.campo.largo { grid-column:1 / -1; }
.campo label { font-size:12px; color:var(--secondary-text-color); }
.campo .riga { display:flex; gap:6px; align-items:center; }
.campo .riga input { flex:1; }
.campo .desc { font-size:11px; color:var(--secondary-text-color); }
.campo.errore input, .campo.errore select, .campo.errore textarea { border-color:var(--error-color, #db4437); }
.scelte { display:flex; flex-wrap:wrap; gap:4px 12px; }
.scelte label { display:flex; gap:4px; align-items:center; font-size:13px; color:var(--primary-text-color); }
.errori { color:var(--error-color, #db4437); padding:6px 14px; font-size:13px; white-space:pre-wrap; }
.orfani { padding:0 14px 12px; font-size:12px; color:var(--secondary-text-color); }
.form { display:grid; grid-template-columns:repeat(auto-fill, minmax(200px, 1fr)); gap:12px; }
.tabella-campi input, .tabella-campi select { width:100%; }
.tabella-campi td { padding:4px; }
.tabella-campi .num { width:70px; min-width:60px; }
.tabella-campi select[data-c=tipo] { min-width:150px; }
pre.codice { background:var(--secondary-background-color); padding:10px; border-radius:8px; overflow:auto; font-size:12px; }
.ok { color:var(--success-color, #43a047); } .ko { color:var(--warning-color, #ffa600); }
.azioni { display:flex; gap:8px; flex-wrap:wrap; align-items:center; margin-top:8px; }
@media (max-width:600px) { .contenuto { padding:8px; } .nasc-stretto { display:none; } }
`;

class HomeDBPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "schede";
    this._tipo = "entity";
    this._filtri = { testo: "", dominio: "", area: "", etichetta: "", stato: "", modello: "", mostra: localStorage.getItem("homedb.mostra") || "casa" };
    this._limite = 150;
    this._modelli = [];
    this._schede = { entity: {}, device: {}, area: {} };
    this._etichette = {};
    this._pronto = false;
  }

  /* ------------------------------------------------------------ proprietà da HA */

  set hass(hass) {
    const prima = this._hass;
    this._hass = hass;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) menu.hass = hass;
    if (!prima) { this._avvia(); return; }
    if (this._pronto && this._tab === "schede" &&
        (prima.entities !== hass.entities || prima.devices !== hass.devices || prima.areas !== hass.areas)) {
      this._programma(() => this._disegnaElenco(), "registri", 500);
    }
  }
  get hass() { return this._hass; }
  set narrow(v) { this._narrow = v; const m = this.shadowRoot.querySelector("ha-menu-button"); if (m) m.narrow = v; }
  set panel(_v) {}
  set route(_v) {}

  disconnectedCallback() {
    if (this._annullaIscrizione) { this._annullaIscrizione.then((f) => f && f()).catch(() => {}); this._annullaIscrizione = null; }
  }
  connectedCallback() {
    if (this._hass && this._pronto && !this._annullaIscrizione) this._iscriviti();
  }

  _programma(fn, chiave, ms) {
    this._timer = this._timer || {};
    clearTimeout(this._timer[chiave]);
    this._timer[chiave] = setTimeout(fn, ms);
  }

  async _avvia() {
    this._disegna();
    try {
      await this._carica();
      try {
        const labels = await this._hass.callWS({ type: "config/label_registry/list" });
        this._etichette = Object.fromEntries(labels.map((l) => [l.label_id, l.name]));
      } catch (_e) { this._etichette = {}; }
      this._pronto = true;
      this._iscriviti();
      this._disegnaContenuto();
    } catch (e) {
      this.shadowRoot.querySelector(".contenuto").innerHTML =
        `<div class="card"><h2>HomeDB non disponibile</h2><p>${esc(e.message || e)}</p></div>`;
    }
  }

  async _carica() {
    const [conf, schede] = await Promise.all([
      this._hass.callWS({ type: "homedb/modelli" }),
      this._hass.callWS({ type: "homedb/schede" }),
    ]);
    this._modelli = conf.modelli;
    this._tipiCampo = conf.tipi_campo;
    this._versione = conf.versione;
    this._schede = { entity: {}, device: {}, area: {}, ...schede };
  }

  _iscriviti() {
    this._annullaIscrizione = this._hass.connection.subscribeMessage(
      () => this._programma(async () => { await this._carica(); this._disegnaContenuto(true); }, "remoto", 300),
      { type: "homedb/iscriviti" },
    );
  }

  _ws(msg) { return this._hass.callWS(msg); }

  _avviso(testo, errore = false) {
    const vecchio = this.shadowRoot.querySelector(".msg, dialog .msg");
    if (vecchio) vecchio.remove();
    const d = document.createElement("div");
    d.className = "msg" + (errore ? " errore" : "");
    d.textContent = testo;
    // con una finestra aperta l'avviso va dentro la finestra, altrimenti resterebbe sotto
    const dlg = this.shadowRoot.querySelector("#dlg");
    (dlg?.open ? dlg : this.shadowRoot).appendChild(d);
    setTimeout(() => d.remove(), errore ? 8000 : 3500);
  }

  /* ------------------------------------------------------------ elementi di HA */

  _elementi(tipo) {
    const h = this._hass;
    const ent = h.entities || {}, dev = h.devices || {}, aree = h.areas || {};
    if (tipo === "entity") {
      const ids = new Set([...Object.keys(h.states), ...Object.keys(ent), ...Object.keys(this._schede.entity)]);
      return [...ids].map((id) => {
        const e = ent[id], s = h.states[id];
        const d = e?.device_id ? dev[e.device_id] : undefined;
        return {
          id, tipo, dominio: id.split(".")[0], esiste: !!(e || s),
          nome: s?.attributes?.friendly_name || e?.name || id,
          area: e?.area_id || d?.area_id || "", etichette: e?.labels || [], dispositivo: d, registro: e,
        };
      }).map((el) => ({ ...el, tecnico: motivoTecnico(el) }));
    }
    if (tipo === "device") {
      const ids = new Set([...Object.keys(dev), ...Object.keys(this._schede.device)]);
      return [...ids].map((id) => {
        const d = dev[id];
        return {
          id, tipo, dominio: "", esiste: !!d, nome: d ? d.name_by_user || d.name || id : id,
          sotto: d ? [d.manufacturer, d.model].filter(Boolean).join(" · ") : "",
          area: d?.area_id || "", etichette: d?.labels || [], dispositivo: d,
        };
      }).map((el) => ({ ...el, tecnico: motivoTecnico(el) }));
    }
    const ids = new Set([...Object.keys(aree), ...Object.keys(this._schede.area)]);
    return [...ids].map((id) => {
      const a = aree[id];
      return { id, tipo, dominio: "", esiste: !!a, nome: a?.name || id, area: id, etichette: a?.labels || [], tecnico: "" };
    });
  }

  _modelliPer(el) {
    return this._modelli.filter((m) => m.ambiti.includes(el.tipo) &&
      (el.tipo !== "entity" || !m.domini.length || m.domini.includes(el.dominio)));
  }

  _incompleta(el) {
    const valori = this._schede[el.tipo][el.id]?.valori || {};
    return this._modelliPer(el).some((m) => {
      const v = valori[m.id];
      if (!v && m.domini.length) return true; // modello specifico per questo dominio non compilato
      return m.campi.some((c) => c.obbligatorio && vuoto(v?.[c.id]));
    });
  }

  _nomeArea(id) { return this._hass.areas?.[id]?.name || ""; }

  /* ------------------------------------------------------------ struttura */

  _disegna() {
    this.shadowRoot.innerHTML = `
      <style>${STILE}</style>
      <div class="barra">
        <ha-menu-button></ha-menu-button>
        <h1>HomeDB</h1>
        <nav class="schede-nav">
          ${[["schede", "Schede"], ["modelli", "Modelli"], ["strumenti", "Strumenti"]]
            .map(([k, n]) => `<button data-tab="${k}" class="${this._tab === k ? "attiva" : ""}">${n}</button>`).join("")}
        </nav>
      </div>
      <div class="contenuto"><div class="vuoto">Caricamento…</div></div>
      <dialog id="dlg"></dialog>`;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    menu.hass = this._hass; menu.narrow = this._narrow;
    this.shadowRoot.querySelector(".schede-nav").addEventListener("click", (ev) => {
      const b = ev.target.closest("button[data-tab]");
      if (!b) return;
      this._tab = b.dataset.tab;
      this.shadowRoot.querySelectorAll(".schede-nav button").forEach((x) => x.classList.toggle("attiva", x === b));
      this._disegnaContenuto();
    });
  }

  _disegnaContenuto(daRemoto = false) {
    if (!this._pronto) return;
    const c = this.shadowRoot.querySelector(".contenuto");
    if (this._tab === "schede") {
      if (daRemoto && c.querySelector("#elenco")) { this._disegnaElenco(); return; }
      this._disegnaSchede(c);
    } else if (this._tab === "modelli") this._disegnaModelli(c);
    else if (!daRemoto) this._disegnaStrumenti(c);
  }

  /* ------------------------------------------------------------ tab Schede */

  _disegnaSchede(c) {
    const f = this._filtri;
    const domini = this._tipo === "entity"
      ? [...new Set(this._elementi("entity").filter((el) => this._passaMostra(el)).map((el) => el.dominio))].sort() : [];
    const aree = Object.values(this._hass.areas || {}).sort((a, b) => a.name.localeCompare(b.name));
    const etichette = Object.entries(this._etichette).sort((a, b) => a[1].localeCompare(b[1]));
    c.innerHTML = `
      <div class="card">
        <div class="filtri">
          <div class="segmenti">${Object.entries(NOMI_TIPO).map(([k, n]) =>
            `<button data-tipo="${k}" class="${this._tipo === k ? "attiva" : ""}">${n}</button>`).join("")}</div>
          <input class="cerca" id="f-testo" type="search" placeholder="Cerca per nome, id o valore…" value="${esc(f.testo)}">
        </div>
        <div class="filtri">
          ${this._tipo !== "area" ? `<select id="f-mostra" title="Gli elementi tecnici (aggiornamenti, servizi, diagnostica, helper…) sono nascosti di default">
            ${MOSTRA.map(([v, n]) => `<option value="${v}" ${f.mostra === v ? "selected" : ""}>${n}</option>`).join("")}</select>` : ""}
          ${this._tipo === "entity" ? `<select id="f-dominio"><option value="">Tutti i domini</option>
            ${domini.map((d) => `<option ${f.dominio === d ? "selected" : ""}>${esc(d)}</option>`).join("")}</select>` : ""}
          ${this._tipo !== "area" ? `<select id="f-area"><option value="">Tutte le aree</option>
            ${aree.map((a) => `<option value="${esc(a.area_id)}" ${f.area === a.area_id ? "selected" : ""}>${esc(a.name)}</option>`).join("")}</select>` : ""}
          ${etichette.length ? `<select id="f-etichetta"><option value="">Tutte le etichette</option>
            ${etichette.map(([id, n]) => `<option value="${esc(id)}" ${f.etichetta === id ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>` : ""}
          <select id="f-modello"><option value="">Tutti i modelli</option>
            ${this._modelli.filter((m) => m.ambiti.includes(this._tipo)).map((m) =>
              `<option value="${esc(m.id)}" ${f.modello === m.id ? "selected" : ""}>${esc(m.nome)}</option>`).join("")}</select>
          <select id="f-stato">
            ${[["", "Tutti"], ["con", "Con scheda"], ["senza", "Senza scheda"], ["incompleta", "Scheda incompleta"]]
              .map(([v, n]) => `<option value="${v}" ${f.stato === v ? "selected" : ""}>${n}</option>`).join("")}
          </select>
        </div>
        <div id="elenco"></div>
      </div>`;
    c.querySelector(".segmenti").addEventListener("click", (ev) => {
      const b = ev.target.closest("button[data-tipo]");
      if (!b) return;
      this._tipo = b.dataset.tipo; this._limite = 150;
      this._filtri = { ...this._filtri, dominio: "", modello: "" };
      this._disegnaSchede(c);
    });
    c.querySelector("#f-testo").addEventListener("input", (ev) => {
      this._filtri.testo = ev.target.value; this._limite = 150;
      this._programma(() => this._disegnaElenco(), "cerca", 150);
    });
    c.querySelector("#f-mostra")?.addEventListener("change", (ev) => {
      this._filtri.mostra = ev.target.value; this._filtri.dominio = ""; this._limite = 150;
      localStorage.setItem("homedb.mostra", ev.target.value);
      this._disegnaSchede(c);
    });
    for (const k of ["dominio", "area", "etichetta", "modello", "stato"]) {
      c.querySelector(`#f-${k}`)?.addEventListener("change", (ev) => {
        this._filtri[k] = ev.target.value; this._limite = 150; this._disegnaElenco();
      });
    }
    this._disegnaElenco();
  }

  _colonne() {
    const out = [];
    for (const m of this._modelli) {
      if (!m.ambiti.includes(this._tipo)) continue;
      if (this._filtri.modello && m.id !== this._filtri.modello) continue;
      for (const c of m.campi) if (c.in_elenco && out.length < MAX_COLONNE) out.push({ modello: m, campo: c });
    }
    return out;
  }

  _passaMostra(el) {
    const mostra = this._filtri.mostra;
    if (mostra === "tutti" || el.tipo === "area") return true;
    if (mostra === "tecnici") return !!el.tecnico;
    return !el.tecnico || !!this._schede[el.tipo][el.id]; // con una scheda resta sempre visibile
  }

  _filtrati() {
    const f = this._filtri, testo = f.testo.trim().toLowerCase();
    const tutti = this._elementi(this._tipo);
    this._nascostiTecnici = f.mostra === "casa" ? tutti.filter((el) => !this._passaMostra(el)).length : 0;
    return tutti.filter((el) => {
      const scheda = this._schede[el.tipo][el.id];
      if (!this._passaMostra(el)) return false;
      if (f.dominio && el.dominio !== f.dominio) return false;
      if (f.area && el.area !== f.area) return false;
      if (f.etichetta && !el.etichette.includes(f.etichetta)) return false;
      if (f.modello && !(scheda?.valori?.[f.modello] || this._modelliPer(el).some((m) => m.id === f.modello))) return false;
      if (f.stato === "con" && !scheda) return false;
      if (f.stato === "senza" && scheda) return false;
      if (f.stato === "incompleta" && !this._incompleta(el)) return false;
      if (testo) {
        const valori = scheda ? JSON.stringify(scheda.valori).toLowerCase() : "";
        if (!el.nome.toLowerCase().includes(testo) && !el.id.toLowerCase().includes(testo) && !valori.includes(testo)) return false;
      }
      return true;
    }).sort((a, b) => (!!this._schede[b.tipo][b.id] - !!this._schede[a.tipo][a.id]) || a.nome.localeCompare(b.nome));
  }

  _disegnaElenco() {
    const box = this.shadowRoot.querySelector("#elenco");
    if (!box) return;
    const elementi = this._filtrati();
    const colonne = this._colonne();
    if (!elementi.length) {
      box.innerHTML = `<div class="vuoto">Nessun elemento corrisponde ai filtri.${this._nascostiTecnici
        ? ` Ci sono ${this._nascostiTecnici} elementi tecnici nascosti: <a href="#" id="mostra-tutti">mostrali</a>.` : ""}</div>`;
      box.querySelector("#mostra-tutti")?.addEventListener("click", (ev) => {
        ev.preventDefault();
        this._filtri.mostra = "tutti"; localStorage.setItem("homedb.mostra", "tutti");
        this._disegnaSchede(this.shadowRoot.querySelector(".contenuto"));
      });
      return;
    }
    const visibili = elementi.slice(0, this._limite);
    box.innerHTML = `
      <div class="sub" style="margin-bottom:6px">${elementi.length} elementi · ${Object.keys(this._schede[this._tipo]).length} con scheda${
        this._nascostiTecnici ? ` · ${this._nascostiTecnici} tecnici nascosti (<a href="#" id="mostra-tutti">mostra</a>)` : ""}</div>
      <div style="overflow-x:auto"><table>
        <thead><tr><th>Nome</th>${this._tipo !== "area" ? `<th class="nasc-stretto">Area</th>` : ""}
          ${colonne.map((k) => `<th class="nasc-stretto">${esc(k.campo.nome)}</th>`).join("")}<th>Modelli</th></tr></thead>
        <tbody>${visibili.map((el) => {
          const valori = this._schede[el.tipo][el.id]?.valori || {};
          const compilati = Object.keys(valori);
          return `<tr class="cliccabile" data-id="${esc(el.id)}">
            <td><div>${esc(el.nome)}${el.esiste ? "" : ` <span class="badge att">non più in HA</span>`}${
              el.tecnico ? ` <span class="badge" title="Elemento tecnico">${esc(el.tecnico)}</span>` : ""}</div>
              <div class="sub">${esc(el.sotto || el.id)}</div></td>
            ${this._tipo !== "area" ? `<td class="nasc-stretto">${esc(this._nomeArea(el.area))}</td>` : ""}
            ${colonne.map((k) => {
              const v = valori[k.modello.id]?.[k.campo.id];
              const sw = k.campo.tipo === "colore" && v ? `<span class="swatch" style="background:${esc(v)}"></span>` : "";
              return `<td class="nasc-stretto">${sw}${esc(mostra(k.campo, v))}</td>`;
            }).join("")}
            <td>${compilati.map((id) => `<span class="badge ok">${esc(this._modelli.find((m) => m.id === id)?.nome || id)}</span>`).join("")}
              ${this._incompleta(el) ? `<span class="badge att">da completare</span>` : ""}</td>
          </tr>`;
        }).join("")}</tbody>
      </table></div>
      ${elementi.length > this._limite ? `<div class="altri"><button class="btn sec" id="altri">Mostra altri (${elementi.length - this._limite})</button></div>` : ""}`;
    box.querySelector("tbody").addEventListener("click", (ev) => {
      const tr = ev.target.closest("tr[data-id]");
      if (tr) this._apriScheda(elementi.find((e) => e.id === tr.dataset.id));
    });
    box.querySelector("#altri")?.addEventListener("click", () => { this._limite += 300; this._disegnaElenco(); });
    box.querySelector("#mostra-tutti")?.addEventListener("click", (ev) => {
      ev.preventDefault();
      this._filtri.mostra = "tutti"; localStorage.setItem("homedb.mostra", "tutti");
      this._disegnaSchede(this.shadowRoot.querySelector(".contenuto"));
    });
  }

  /* ------------------------------------------------------------ modulo scheda */

  _inputCampo(m, c, v) {
    const nome = `${m.id}::${c.id}`;
    const testo = esc(aTesto(c, v));
    const ph = esc(SUGGERIMENTI[c.tipo] || "");
    let input;
    switch (c.tipo) {
      case "testo_lungo": case "punti": case "segmenti":
        input = `<textarea name="${nome}" placeholder="${ph}">${testo}</textarea>`; break;
      case "numero":
        // testo + tastiera decimale: "2,5" e "2.5" arrivano entrambi al server, che li valida
        input = `<div class="riga"><input inputmode="decimal" name="${nome}" value="${testo}"
          placeholder="${c.min != null || c.max != null ? esc(`${c.min ?? "…"} – ${c.max ?? "…"}`) : ""}">${c.unita ? `<span>${esc(c.unita)}</span>` : ""}</div>`; break;
      case "scelta":
        input = `<select name="${nome}"><option value=""></option>${c.opzioni.map((o) =>
          `<option ${v === o ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`; break;
      case "scelta_multipla":
        input = `<div class="scelte" data-multi="${nome}">${c.opzioni.map((o) =>
          `<label><input type="checkbox" value="${esc(o)}" ${(v || []).includes(o) ? "checked" : ""}>${esc(o)}</label>`).join("")}</div>`; break;
      case "si_no":
        input = `<select name="${nome}"><option value=""></option><option value="true" ${v === true ? "selected" : ""}>Sì</option>
          <option value="false" ${v === false ? "selected" : ""}>No</option></select>`; break;
      case "data":
        input = `<input type="date" name="${nome}" value="${testo}">`; break;
      case "colore":
        input = `<div class="riga"><input type="color" data-colore="${nome}" value="${/^#[0-9a-f]{6}$/i.test(v || "") ? v : "#ffffff"}">
          <input name="${nome}" value="${testo}" placeholder="${ph}"></div>`; break;
      case "entita":
        input = `<input name="${nome}" value="${testo}" placeholder="${ph}" list="lista-entita">`; break;
      default:
        input = `<input name="${nome}" value="${testo}" placeholder="${ph}">`;
    }
    const largo = ["testo_lungo", "punti", "segmenti", "scelta_multipla"].includes(c.tipo);
    return `<div class="campo ${largo ? "largo" : ""}" data-campo="${nome}">
      <label>${esc(c.nome)}${c.obbligatorio ? " *" : ""}${c.unita && c.tipo !== "numero" ? ` (${esc(c.unita)})` : ""}</label>
      ${input}${c.descrizione ? `<span class="desc">${esc(c.descrizione)}</span>` : ""}</div>`;
  }

  _apriScheda(el) {
    if (!el) return;
    const dlg = this.shadowRoot.querySelector("#dlg");
    const scheda = this._schede[el.tipo][el.id] || { valori: {} };
    const applicabili = this._modelliPer(el);
    // anche i modelli compilati che non sarebbero più applicabili (es. dominio cambiato)
    const extra = this._modelli.filter((m) => scheda.valori[m.id] && !applicabili.includes(m) && m.ambiti.includes(el.tipo));
    const modelli = [...applicabili, ...extra];
    const puoImportare = el.dispositivo && modelli.some((m) => m.campi.some((c) => DA_HA[c.id]));
    const orfaniModelli = Object.keys(scheda.valori).filter((id) => !this._modelli.some((m) => m.id === id));
    dlg.innerHTML = `
      <div class="dlg-testa"><h2>${esc(el.nome)}</h2>
        <div class="sub">${NOMI_TIPO_SING[el.tipo]} · ${esc(el.id)}${el.area && el.tipo !== "area" ? " · " + esc(this._nomeArea(el.area)) : ""}
          ${scheda.aggiornata ? " · aggiornata " + esc(new Date(scheda.aggiornata).toLocaleString()) : ""}</div></div>
      <form class="dlg-corpo" id="modulo" autocomplete="off">
        ${modelli.length ? "" : `<div class="vuoto">Nessun modello si applica a questo elemento. Creane uno nella scheda "Modelli".</div>`}
        ${modelli.map((m) => {
          const v = scheda.valori[m.id] || {};
          const noti = new Set(m.campi.map((c) => c.id));
          const orfani = Object.keys(v).filter((k) => !noti.has(k));
          return `<details class="sezione" open data-modello="${esc(m.id)}">
            <summary>${esc(m.nome)} ${scheda.valori[m.id] ? `<span class="badge ok">compilato</span>` : ""}</summary>
            <div class="griglia">${m.campi.map((c) => this._inputCampo(m, c, v[c.id])).join("")}</div>
            ${orfani.length ? `<div class="orfani">Valori di campi non più presenti nel modello (conservati): ${orfani.map((k) =>
              `<b>${esc(k)}</b> = ${esc(JSON.stringify(v[k]))}`).join(", ")}</div>` : ""}
            <div class="errori" data-errori="${esc(m.id)}"></div>
          </details>`;
        }).join("")}
        ${orfaniModelli.length ? `<div class="orfani">Valori di modelli eliminati (conservati, gestibili in Strumenti → Orfani): ${orfaniModelli.map(esc).join(", ")}</div>` : ""}
        <datalist id="lista-entita">${Object.keys(this._hass.states).sort().map((id) => `<option value="${esc(id)}">`).join("")}</datalist>
      </form>
      <div class="dlg-piede">
        ${Object.keys(scheda.valori).length ? `<button class="btn peric" id="elimina">Elimina scheda</button>` : ""}
        ${puoImportare ? `<button class="btn sec" id="importa-ha" title="Marca, modello, seriale e MAC dal registro dispositivi">Importa da HA</button>` : ""}
        <span class="spazio"></span>
        <button class="btn sec" id="annulla">Annulla</button>
        <button class="btn" id="salva" ${modelli.length ? "" : "disabled"}>Salva</button>
      </div>`;
    const modulo = dlg.querySelector("#modulo");
    modulo.addEventListener("input", (ev) => {
      const col = ev.target.dataset?.colore;
      if (col) modulo.querySelector(`[name="${col}"]`).value = ev.target.value;
    });
    modulo.addEventListener("submit", (ev) => ev.preventDefault());
    dlg.querySelector("#annulla").onclick = () => dlg.close();
    dlg.querySelector("#importa-ha")?.addEventListener("click", () => {
      let n = 0;
      for (const m of modelli) for (const c of m.campi) {
        const valore = DA_HA[c.id]?.(el.dispositivo);
        const input = modulo.querySelector(`[name="${m.id}::${c.id}"]`);
        if (valore && input && !input.value) { input.value = valore; n++; }
      }
      this._avviso(n ? `${n} campi compilati dal registro di Home Assistant` : "Nessun campo vuoto da compilare");
    });
    dlg.querySelector("#elimina")?.addEventListener("click", async () => {
      if (!confirm(`Eliminare tutta la scheda di "${el.nome}"?`)) return;
      try { await this._ws({ type: "homedb/scheda/elimina", tipo: el.tipo, elemento: el.id }); dlg.close(); this._avviso("Scheda eliminata"); }
      catch (e) { this._avviso(e.message, true); }
    });
    dlg.querySelector("#salva").onclick = () => this._salvaScheda(el, modelli, scheda, modulo, dlg);
    dlg.showModal();
  }

  _leggiModulo(modulo, m) {
    const valori = {};
    for (const c of m.campi) {
      const nome = `${m.id}::${c.id}`;
      if (c.tipo === "scelta_multipla") {
        valori[c.id] = [...modulo.querySelectorAll(`[data-multi="${nome}"] input:checked`)].map((i) => i.value);
      } else {
        const v = modulo.querySelector(`[name="${nome}"]`)?.value ?? "";
        valori[c.id] = v.trim() === "" ? null : v;
      }
      if (vuoto(valori[c.id])) valori[c.id] = null;
    }
    return valori;
  }

  async _salvaScheda(el, modelli, scheda, modulo, dlg) {
    const btn = dlg.querySelector("#salva");
    btn.disabled = true;
    let errori = 0, salvati = 0;
    for (const m of modelli) {
      const valori = this._leggiModulo(modulo, m);
      const box = modulo.querySelector(`[data-errori="${m.id}"]`);
      box.textContent = "";
      const haValori = Object.values(valori).some((v) => v !== null);
      if (!haValori && !scheda.valori[m.id]) continue; // niente da salvare né da svuotare
      try {
        await this._ws({ type: "homedb/scheda/salva", tipo: el.tipo, elemento: el.id, modello: m.id, valori, sostituisci: true });
        salvati++;
      } catch (e) {
        errori++;
        box.textContent = e.message;
        box.closest("details").open = true;
      }
    }
    btn.disabled = false;
    if (!errori) { dlg.close(); this._avviso(salvati ? "Scheda salvata" : "Nessuna modifica"); }
    else this._avviso("Alcuni valori non sono validi: correggi i campi segnalati", true);
  }

  /* ------------------------------------------------------------ tab Modelli */

  _disegnaModelli(c) {
    c.innerHTML = `
      <div class="card">
        <div class="azioni" style="margin:0 0 12px"><h2 style="margin:0;flex:1">Modelli di scheda</h2>
          <button class="btn" id="nuovo">Nuovo modello</button></div>
        <p class="sub" style="margin-top:0">Un modello è un gruppo di campi. Puoi aggiungere, modificare e togliere modelli e campi quando vuoi:
          i valori già inseriti in campi tolti vengono conservati e segnalati come orfani.</p>
        ${this._modelli.length ? `<table><thead><tr><th></th><th>Nome</th><th class="nasc-stretto">Si applica a</th>
          <th class="nasc-stretto">Attributo</th><th>Campi</th><th></th></tr></thead><tbody>
          ${this._modelli.map((m, i) => `<tr data-id="${esc(m.id)}">
            <td style="white-space:nowrap"><button class="icona" data-az="su" ${i === 0 ? "disabled" : ""} title="Su">▲</button>
              <button class="icona" data-az="giu" ${i === this._modelli.length - 1 ? "disabled" : ""} title="Giù">▼</button></td>
            <td><div>${esc(m.nome)}</div><div class="sub">${esc(m.id)}${m.descrizione ? " · " + esc(m.descrizione) : ""}</div></td>
            <td class="nasc-stretto">${m.ambiti.map((a) => `<span class="badge">${NOMI_TIPO[a]}</span>`).join("")}
              ${m.domini.length ? `<div class="sub">domini: ${esc(m.domini.join(", "))}</div>` : ""}</td>
            <td class="nasc-stretto">${m.attributo ? `<code>${esc(m.attributo)}</code>` : `<span class="sub">—</span>`}</td>
            <td>${m.campi.length}</td>
            <td style="white-space:nowrap"><button class="btn sec" data-az="modifica">Modifica</button>
              <button class="icona" data-az="elimina" title="Elimina">🗑</button></td>
          </tr>`).join("")}</tbody></table>` : `<div class="vuoto">Nessun modello. Creane uno con "Nuovo modello".</div>`}
      </div>`;
    c.querySelector("#nuovo").onclick = () => this._apriModello(null);
    c.querySelector("tbody")?.addEventListener("click", async (ev) => {
      const b = ev.target.closest("button[data-az]");
      if (!b) return;
      const id = b.closest("tr").dataset.id;
      const i = this._modelli.findIndex((m) => m.id === id);
      const m = this._modelli[i];
      try {
        if (b.dataset.az === "modifica") this._apriModello(m);
        else if (b.dataset.az === "elimina") {
          const uso = ["entity", "device", "area"].reduce((n, t) =>
            n + Object.values(this._schede[t]).filter((s) => s.valori[id]).length, 0);
          if (!confirm(`Eliminare il modello "${m.nome}"?` + (uso ? `\n${uso} schede hanno valori di questo modello: resteranno conservati come orfani.` : ""))) return;
          await this._ws({ type: "homedb/modello/elimina", modello: id });
          this._avviso("Modello eliminato");
        } else {
          const ids = this._modelli.map((x) => x.id);
          const j = b.dataset.az === "su" ? i - 1 : i + 1;
          [ids[i], ids[j]] = [ids[j], ids[i]];
          await this._ws({ type: "homedb/modello/ordina", ids });
        }
      } catch (e) { this._avviso(e.message, true); }
    });
  }

  _apriModello(modello) {
    const nuovo = !modello;
    this._bozza = modello ? JSON.parse(JSON.stringify(modello)) : {
      nome: "", id: "", icona: "", descrizione: "", ambiti: ["entity"], domini: [], attributo: "",
      campi: [{ nome: "", tipo: "testo", opzioni: [], _nuovo: true }],
    };
    for (const c of this._bozza.campi) c._idOriginale = nuovo ? undefined : c.id;
    const dlg = this.shadowRoot.querySelector("#dlg");
    const b = this._bozza;
    dlg.innerHTML = `
      <div class="dlg-testa"><h2>${nuovo ? "Nuovo modello" : "Modifica modello: " + esc(b.nome)}</h2></div>
      <div class="dlg-corpo">
        <div class="form">
          <div class="campo"><label>Nome *</label><input data-m="nome" value="${esc(b.nome)}"></div>
          <div class="campo"><label>Id ${nuovo ? "(facoltativo, dal nome)" : "(non modificabile)"}</label>
            <input data-m="id" value="${esc(b.id)}" ${nuovo ? "" : "disabled"} pattern="[a-z0-9_]*"></div>
          <div class="campo"><label>Icona (mdi:…)</label><input data-m="icona" value="${esc(b.icona)}" placeholder="mdi:lightbulb"></div>
          <div class="campo"><label>Domini delle entità (facoltativo)</label><input data-m="domini" value="${esc(b.domini.join(", "))}" placeholder="light, switch"></div>
          <div class="campo"><label>Attributo pubblicato sulle entità</label><input data-m="attributo" value="${esc(b.attributo)}" placeholder="vuoto = non pubblicare">
            <span class="desc">I valori compaiono come attributo dell'entità (vedi Strumenti → Attributi).</span></div>
          <div class="campo"><label>Si applica a *</label><div class="scelte">${Object.entries(NOMI_TIPO).map(([k, n]) =>
            `<label><input type="checkbox" data-ambito="${k}" ${b.ambiti.includes(k) ? "checked" : ""}>${n}</label>`).join("")}</div></div>
          <div class="campo largo"><label>Descrizione</label><input data-m="descrizione" value="${esc(b.descrizione)}"></div>
        </div>
        <h3 style="font-size:15px;font-weight:500;margin:18px 0 6px">Campi</h3>
        <div style="overflow-x:auto"><table class="tabella-campi"><thead><tr><th></th><th>Nome *</th><th>Id</th><th>Tipo</th>
          <th>Opzioni / unità</th><th>Min</th><th>Max</th><th>Passo</th><th title="Obbligatorio">Obbl.</th><th title="Mostra come colonna nell'elenco">Col.</th><th>Descrizione</th><th></th></tr></thead>
          <tbody id="campi"></tbody></table></div>
        <div class="azioni"><button class="btn sec" id="aggiungi">Aggiungi campo</button></div>
        <div class="errori" id="errori-modello"></div>
      </div>
      <div class="dlg-piede"><span class="spazio"></span><button class="btn sec" id="annulla">Annulla</button>
        <button class="btn" id="salva">Salva modello</button></div>`;
    const corpo = dlg.querySelector(".dlg-corpo");
    corpo.addEventListener("input", (ev) => {
      const t = ev.target;
      if (t.dataset.m) b[t.dataset.m] = t.dataset.m === "domini" ? t.value.split(",").map((x) => x.trim()).filter(Boolean) : t.value;
      if (t.dataset.ambito) b.ambiti = [...corpo.querySelectorAll("[data-ambito]:checked")].map((x) => x.dataset.ambito);
      if (t.dataset.c !== undefined) {
        const campo = b.campi[+t.closest("tr").dataset.i];
        const k = t.dataset.c;
        if (t.type === "checkbox") campo[k] = t.checked;
        else if (k === "opzioni") campo.opzioni = t.value.split(",").map((x) => x.trim()).filter(Boolean);
        else if (["min", "max", "passo"].includes(k)) campo[k] = t.value === "" ? null : Number(t.value);
        else campo[k] = t.value;
        if (k === "tipo") this._disegnaRigheCampi(corpo);
      }
    });
    corpo.querySelector("#aggiungi").onclick = () => {
      b.campi.push({ nome: "", tipo: "testo", opzioni: [], _nuovo: true });
      this._disegnaRigheCampi(corpo);
      corpo.querySelector(`tr[data-i="${b.campi.length - 1}"] [data-c=nome]`)?.focus();
    };
    corpo.querySelector("#campi").addEventListener("click", (ev) => {
      const bt = ev.target.closest("button[data-az]");
      if (!bt) return;
      const i = +bt.closest("tr").dataset.i;
      if (bt.dataset.az === "togli") {
        if (b.campi[i]._idOriginale && !confirm(`Togliere il campo "${b.campi[i].nome}"? I valori già inseriti restano conservati come orfani.`)) return;
        b.campi.splice(i, 1);
      } else {
        const j = bt.dataset.az === "su" ? i - 1 : i + 1;
        if (j < 0 || j >= b.campi.length) return;
        [b.campi[i], b.campi[j]] = [b.campi[j], b.campi[i]];
      }
      this._disegnaRigheCampi(corpo);
    });
    dlg.querySelector("#annulla").onclick = () => dlg.close();
    dlg.querySelector("#salva").onclick = async () => {
      const err = dlg.querySelector("#errori-modello");
      err.textContent = "";
      const dati = {
        ...b,
        id: b.id || undefined,
        campi: b.campi.filter((c) => c.nome.trim()).map(({ _nuovo, _idOriginale, ...c }) => ({ ...c, id: c.id || undefined })),
      };
      try {
        await this._ws({ type: "homedb/modello/salva", modello: dati, nuovo });
        dlg.close();
        this._avviso("Modello salvato");
      } catch (e) { err.textContent = e.message; }
    };
    this._disegnaRigheCampi(corpo);
    dlg.showModal();
  }

  _disegnaRigheCampi(corpo) {
    const b = this._bozza;
    corpo.querySelector("#campi").innerHTML = b.campi.map((c, i) => {
      const conOpzioni = c.tipo === "scelta" || c.tipo === "scelta_multipla";
      const numerico = c.tipo === "numero";
      return `<tr data-i="${i}">
        <td style="white-space:nowrap"><button class="icona" data-az="su" title="Su">▲</button><button class="icona" data-az="giu" title="Giù">▼</button></td>
        <td><input data-c="nome" value="${esc(c.nome)}" style="min-width:130px"></td>
        <td><input data-c="id" value="${esc(c.id || "")}" ${c._idOriginale ? "disabled" : ""} placeholder="dal nome" style="min-width:90px"></td>
        <td><select data-c="tipo">${this._tipiCampo.map((t) => `<option value="${t}" ${c.tipo === t ? "selected" : ""}>${NOMI_CAMPO[t] || t}</option>`).join("")}</select></td>
        <td>${conOpzioni ? `<input data-c="opzioni" value="${esc((c.opzioni || []).join(", "))}" placeholder="a, b, c" style="min-width:140px">`
          : `<input data-c="unita" value="${esc(c.unita || "")}" placeholder="unità" class="num">`}</td>
        <td><input class="num" type="number" step="any" data-c="min" value="${c.min ?? ""}" ${numerico ? "" : "disabled"}></td>
        <td><input class="num" type="number" step="any" data-c="max" value="${c.max ?? ""}" ${numerico ? "" : "disabled"}></td>
        <td><input class="num" type="number" step="any" data-c="passo" value="${c.passo ?? ""}" ${numerico ? "" : "disabled"}></td>
        <td><input type="checkbox" data-c="obbligatorio" ${c.obbligatorio ? "checked" : ""}></td>
        <td><input type="checkbox" data-c="in_elenco" ${c.in_elenco ? "checked" : ""}></td>
        <td><input data-c="descrizione" value="${esc(c.descrizione || "")}" style="min-width:120px"></td>
        <td><button class="icona" data-az="togli" title="Togli campo">✕</button></td>
      </tr>`;
    }).join("");
  }

  /* ------------------------------------------------------------ tab Strumenti */

  async _disegnaStrumenti(c) {
    c.innerHTML = `
      <div class="card"><h2>Attributi sulle entità</h2><div id="customize" class="sub">Caricamento…</div></div>
      <div class="card"><h2>Backup completo (JSON)</h2>
        <p class="sub">I dati sono già nei backup di Home Assistant (<code>.storage/homedb</code>). Qui puoi esportarli o importarli a mano.</p>
        <div class="azioni"><button class="btn" id="esporta-json">Esporta JSON</button>
          <select id="modo-json"><option value="unisci">Importa: unisci ai dati esistenti</option><option value="sostituisci">Importa: sostituisci tutto</option></select>
          <input type="file" id="file-json" accept=".json,application/json"></div></div>
      <div class="card"><h2>Excel / CSV</h2>
        <p class="sub">Esporta in CSV (separatore <code>;</code>), modifica con Excel e reimporta. Le colonne si chiamano <code>modello.campo</code>; le colonne <code>tipo</code> e <code>id</code> identificano l'elemento.</p>
        <div class="azioni"><select id="tipo-csv">${Object.entries(NOMI_TIPO).map(([k, n]) => `<option value="${k}">${n}</option>`).join("")}</select>
          <button class="btn" id="esporta-csv">Esporta CSV</button></div>
        <div class="azioni"><input type="file" id="file-csv" accept=".csv,text/csv">
          <label><input type="checkbox" id="vuote-csv"> le celle vuote cancellano il valore</label></div>
        <div id="esito-csv" class="errori"></div></div>
      <div class="card"><h2>Orfani</h2>
        <p class="sub">Valori conservati di elementi non più presenti in Home Assistant, di modelli eliminati o di campi tolti.</p>
        <div id="orfani" class="sub">Caricamento…</div></div>
      <p class="sub" style="text-align:center">HomeDB ${esc(this._versione || "")}</p>`;
    c.querySelector("#esporta-json").onclick = async () => {
      const dati = await this._ws({ type: "homedb/esporta" });
      scarica(`homedb_${new Date().toISOString().slice(0, 10)}.json`, JSON.stringify(dati, null, 2), "application/json");
    };
    c.querySelector("#file-json").onchange = async (ev) => {
      const file = ev.target.files[0];
      if (!file) return;
      const modo = c.querySelector("#modo-json").value;
      try {
        const dati = JSON.parse(await leggiFile(file));
        if (modo === "sostituisci" && !confirm("Sostituire TUTTI i modelli e le schede con il contenuto del file?")) return;
        const r = await this._ws({ type: "homedb/importa", dati, modo });
        this._avviso(`Import completato: ${r.modelli} modelli, ${r.valori} valori`);
      } catch (e) { this._avviso(e.message, true); }
      ev.target.value = "";
    };
    c.querySelector("#esporta-csv").onclick = async () => {
      const tipo = c.querySelector("#tipo-csv").value;
      try {
        const r = await this._hass.fetchWithAuth(`/api/homedb/esporta?formato=csv&tipo=${tipo}`);
        if (!r.ok) throw new Error(`Errore ${r.status}`);
        scarica(`homedb_${tipo}.csv`, await r.blob());
      } catch (e) { this._avviso(e.message, true); }
    };
    c.querySelector("#file-csv").onchange = async (ev) => {
      const file = ev.target.files[0];
      if (!file) return;
      const esito = c.querySelector("#esito-csv");
      esito.textContent = "";
      try {
        const righe = parseCSV(await leggiFile(file));
        const voci = this._vociDaCSV(righe, c.querySelector("#tipo-csv").value);
        if (!voci.length) throw new Error("Nessun dato da importare: controlla le intestazioni (tipo, id, modello.campo)");
        const r = await this._ws({ type: "homedb/salva_blocco", voci, vuote_cancellano: c.querySelector("#vuote-csv").checked });
        this._avviso(`CSV importato: ${r.salvate} schede aggiornate` + (r.errori.length ? `, ${r.errori.length} errori` : ""), r.errori.length > 0);
        esito.textContent = r.errori.map((e) => `Riga ${voci[e.riga]?._riga ?? "?"} (${e.id}): ${e.errore}`).join("\n");
      } catch (e) { this._avviso(e.message, true); }
      ev.target.value = "";
    };
    this._disegnaCustomize(c.querySelector("#customize"));
    this._disegnaOrfani(c.querySelector("#orfani"));
  }

  _vociDaCSV(righe, tipoPredefinito) {
    if (righe.length < 2) return [];
    const testa = righe[0].map((h) => h.trim());
    const iTipo = testa.indexOf("tipo"), iId = testa.indexOf("id");
    if (iId < 0) throw new Error("Manca la colonna 'id'");
    const colonne = testa.map((h, i) => {
      const [m, c] = h.split(".");
      return c && this._modelli.some((x) => x.id === m) ? { i, modello: m, campo: c } : null;
    }).filter(Boolean);
    if (!colonne.length) throw new Error("Nessuna colonna 'modello.campo' riconosciuta");
    const voci = [];
    righe.slice(1).forEach((r, n) => {
      const id = (r[iId] || "").trim();
      if (!id) return;
      const tipo = iTipo >= 0 && r[iTipo]?.trim() ? r[iTipo].trim() : tipoPredefinito;
      const perModello = {};
      for (const col of colonne) (perModello[col.modello] ||= {})[col.campo] = r[col.i] ?? "";
      for (const [modello, valori] of Object.entries(perModello)) voci.push({ tipo, id, modello, valori, _riga: n + 2 });
    });
    return voci;
  }

  async _disegnaCustomize(box) {
    try {
      const s = await this._ws({ type: "homedb/customize/stato" });
      box.innerHTML = `
        <p>I modelli con un "attributo" pubblicano i valori come attributi delle entità (es. <code>state_attr('light.cucina', 'casa3d')</code>),
          attraverso il file generato <code>${esc(s.file)}</code>. Non modificarlo a mano: viene riscritto a ogni modifica.</p>
        <p>Stato: ${s.incluso ? `<span class="ok">✔ incluso in configuration.yaml</span>` : `<span class="ko">⚠ non ancora incluso</span>`}
          · ${s.voci} entità pubblicate${s.ultimo_aggiornamento ? " · aggiornato " + esc(new Date(s.ultimo_aggiornamento).toLocaleString()) : ""}</p>
        ${s.errore ? `<p class="errori">${esc(s.errore)}</p>` : ""}
        ${s.incluso ? "" : `<p>Aggiungi una volta sola a <code>configuration.yaml</code> e riavvia Home Assistant:</p><pre class="codice">${esc(s.riga_da_aggiungere)}</pre>`}
        <div class="azioni"><button class="btn sec" id="rigenera">Rigenera e ricarica ora</button></div>`;
      box.querySelector("#rigenera").onclick = async () => {
        try {
          const r = await this._ws({ type: "homedb/customize/aggiorna" });
          this._avviso(r.ricaricato ? "Attributi aggiornati" : "File rigenerato (non incluso: nessuna ricarica)");
          this._disegnaCustomize(box);
        } catch (e) { this._avviso(e.message, true); }
      };
    } catch (e) { box.textContent = e.message; }
  }

  async _disegnaOrfani(box) {
    try {
      const orfani = await this._ws({ type: "homedb/orfani" });
      const motivo = { elemento: "elemento non più in HA", modello: "modello eliminato", campo: "campi tolti dal modello" };
      box.innerHTML = orfani.length ? `
        <table><thead><tr><th>Elemento</th><th>Motivo</th><th>Valori</th></tr></thead><tbody>
        ${orfani.map((o) => `<tr><td>${NOMI_TIPO_SING[o.tipo]} · ${esc(o.id)}</td>
          <td>${motivo[o.motivo]}${o.modello ? ` (${esc(o.modello)})` : ""}</td>
          <td class="sub">${esc(JSON.stringify(o.valori)).slice(0, 300)}</td></tr>`).join("")}</tbody></table>
        <div class="azioni"><button class="btn peric" id="elimina-orfani">Elimina tutti gli orfani (${orfani.length})</button></div>`
        : `<span class="ok">Nessun orfano.</span>`;
      box.querySelector("#elimina-orfani")?.addEventListener("click", async () => {
        if (!confirm("Eliminare definitivamente tutti i valori orfani?")) return;
        try {
          const r = await this._ws({ type: "homedb/orfani/elimina" });
          this._avviso(`${r.eliminati} orfani eliminati`);
          this._disegnaOrfani(box);
        } catch (e) { this._avviso(e.message, true); }
      });
    } catch (e) { box.textContent = e.message; }
  }
}

if (!customElements.get("homedb-panel")) customElements.define("homedb-panel", HomeDBPanel);
