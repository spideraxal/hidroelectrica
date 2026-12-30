"""Integrarea Hidroelectrica România pentru Home Assistant."""

from __future__ import annotations

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import HidroelectricaClient
from .const import CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL
from .coordinator import HidroelectricaConfigEntry, HidroelectricaCoordinator

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(
    hass: HomeAssistant, entry: HidroelectricaConfigEntry
) -> bool:
    """Configurează integrarea."""
    client = HidroelectricaClient(
        async_get_clientsession(hass),
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
    )
    coordinator = HidroelectricaCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: HidroelectricaConfigEntry
) -> bool:
    """Descarcă integrarea."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_migrate_entry(
    hass: HomeAssistant, entry: HidroelectricaConfigEntry
) -> bool:
    """Migrează intrările create de versiunile anterioare."""
    if entry.version > 1:
        return False

    if entry.minor_version < 2:
        # Până la 3.1.x intervalul din opțiuni era salvat, dar ignorat
        data = dict(entry.data)
        interval = data.pop(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL)
        hass.config_entries.async_update_entry(
            entry,
            data=data,
            options={
                CONF_UPDATE_INTERVAL: int(
                    entry.options.get(CONF_UPDATE_INTERVAL, interval)
                )
            },
            minor_version=2,
        )
    return True
