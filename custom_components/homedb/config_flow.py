"""Configurazione di HomeDB dall'interfaccia (una sola istanza)."""

from __future__ import annotations

from typing import Any

try:
    import probatio as vol  # Home Assistant 2026.x e successivi
except ImportError:  # pragma: no cover - versioni precedenti
    import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import CONF_SEED, DOMAIN, NAME


class HomeDBConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title=NAME, data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Optional(CONF_SEED, default=True): bool}),
        )
