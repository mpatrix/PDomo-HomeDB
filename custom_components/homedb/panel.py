"""Registrazione del pannello "HomeDB" nella barra laterale (solo amministratori)."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN, PANEL_COMPONENT, PANEL_ICON, PANEL_TITLE, PANEL_URL_PATH, STATIC_URL, VERSION

CARTELLA_FRONTEND = Path(__file__).parent / "frontend"
FILE_PANNELLO = "homedb-panel.js"
_STATICI_REGISTRATI = f"{DOMAIN}_statici_registrati"


async def async_register_panel(hass: HomeAssistant) -> None:
    # I percorsi statici non si possono togliere: si registrano una volta per avvio di HA.
    if not hass.data.get(_STATICI_REGISTRATI):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(CARTELLA_FRONTEND), cache_headers=False)]
        )
        hass.data[_STATICI_REGISTRATI] = True

    mtime = await hass.async_add_executor_job(lambda: int((CARTELLA_FRONTEND / FILE_PANNELLO).stat().st_mtime))
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name=PANEL_COMPONENT,
        frontend_url_path=PANEL_URL_PATH,
        module_url=f"{STATIC_URL}/{FILE_PANNELLO}?v={VERSION}-{mtime}",  # evita la cache dopo gli aggiornamenti
        sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON,
        require_admin=True,
        config={},
    )


@callback
def async_unregister_panel(hass: HomeAssistant) -> None:
    frontend.async_remove_panel(hass, PANEL_URL_PATH)
