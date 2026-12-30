"""Coordonator de date pentru integrarea Hidroelectrica România."""

from __future__ import annotations

from collections.abc import Awaitable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    HidroelectricaAuthError,
    HidroelectricaClient,
    HidroelectricaConnectionError,
)
from .const import (
    CONF_UPDATE_INTERVAL,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    RETRY_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

type HidroelectricaConfigEntry = ConfigEntry[HidroelectricaCoordinator]


@dataclass(slots=True)
class AccountData:
    """Datele unui cont (cod de încasare)."""

    login: dict[str, Any]
    setting: dict[str, Any]
    bill: dict[str, Any]
    invoices: list[dict[str, Any]]
    payments: dict[int, list[dict[str, Any]]]
    pod: dict[str, Any] = field(default_factory=dict)
    meter: dict[str, Any] = field(default_factory=dict)
    previous_read: dict[str, Any] = field(default_factory=dict)
    # Perioada de autocitire; gol dacă serverul nu a trimis-o
    window: dict[str, Any] = field(default_factory=dict)
    # Consumul lunar, de la cea mai nouă lună la cea mai veche
    usage: list[dict[str, Any]] = field(default_factory=list)
    # Citirile, de la cea mai nouă la cea mai veche
    readings: list[dict[str, Any]] = field(default_factory=list)


class HidroelectricaCoordinator(DataUpdateCoordinator[dict[str, AccountData]]):
    """Citește periodic datele tuturor conturilor."""

    config_entry: HidroelectricaConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: HidroelectricaConfigEntry,
        client: HidroelectricaClient,
    ) -> None:
        """Inițializare coordonator."""
        self._normal_interval = timedelta(
            seconds=int(entry.options.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL))
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=self._normal_interval,
        )
        self._client = client

    async def _async_update_data(self) -> dict[str, AccountData]:
        """Citește toate datele; la erori de conexiune reîncearcă mai repede."""
        try:
            # Sesiunea nu supraviețuiește până la următoarea actualizare
            await self._client.async_login()
            data = {
                uan: await self._async_get_account(uan, account)
                for uan, account in (await self._client.async_get_accounts()).items()
            }
        except HidroelectricaAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except HidroelectricaConnectionError as err:
            self.update_interval = min(
                self._normal_interval, timedelta(seconds=RETRY_INTERVAL)
            )
            raise UpdateFailed(str(err)) from err

        self.update_interval = self._normal_interval
        return data

    async def _async_get_account(
        self, uan: str, account: dict[str, Any]
    ) -> AccountData:
        """Citește facturile, plățile și indexul unui cont."""
        client = self._client
        number = account["setting"]["AccountNumber"]
        today = dt_util.now().date()
        # De la 1 ianuarie, ca arhiva unui an să nu piardă luni pe parcurs
        history = await client.async_get_bill_history(
            uan, number, date(today.year - 2, 1, 1), today
        )
        payments: dict[int, list[dict[str, Any]]] = {}
        for payment in history.get("objBillingPaymentHistoryEntity") or []:
            if paid := parse_date(payment.get("paymentDate")):
                payments.setdefault(paid.year, []).append(payment)

        data = AccountData(
            login=account["login"],
            setting=account["setting"],
            bill=await client.async_get_bill(uan, number),
            invoices=history.get("objBillingHistoryEntity") or [],
            payments=payments,
            pod=await client.async_get_pod(uan),
        )
        old = self.data.get(uan) if self.data else None
        # Fără valoarea veche: o perioadă închisă între timp ar apărea deschisă
        data.window = await self._async_optional(
            "perioada de citire", client.async_get_window(uan, number), {}
        )
        data.usage = sorted(
            await self._async_optional(
                "consumul lunar",
                client.async_get_usage(uan, number),
                old.usage if old else [],
            ),
            key=usage_month,
            reverse=True,
        )
        _LOGGER.debug("Perioada de citire: %s; consum: %s", data.window, data.usage[:1])

        installation, pod = data.pod.get("installation"), data.pod.get("pod")
        if installation and pod:
            data.meter = await client.async_get_counter_series(uan, installation, pod)
            if serial := data.meter.get("CounterSeries"):
                # Serverul a schimbat deja o dată ordinea citirilor
                data.readings = sorted(
                    [
                        item
                        for item in await client.async_get_read_history(
                            uan, installation, pod, serial
                        )
                        # La prosumatori, 1.8.0_P este energia produsă
                        if item.get("Registers") != "1.8.0_P"
                    ],
                    key=lambda item: (
                        parse_date(item.get("Date")) or date.min,
                        parse_number(item.get("Index")) or 0,
                    ),
                    reverse=True,
                )
            # Serverul poate refuza cererea cât timp perioada de citire este închisă
            data.previous_read = await self._async_optional(
                "citirea anterioară",
                client.async_get_previous_read(
                    uan, installation, pod, data.pod.get("accountID", "")
                ),
                old.previous_read if old else {},
            )
        return data

    async def _async_optional[T](
        self, name: str, request: Awaitable[T], fallback: T
    ) -> T:
        """Date secundare: lipsa lor nu oprește actualizarea celorlalte."""
        try:
            return await request
        except HidroelectricaConnectionError as err:
            _LOGGER.debug("Nu s-a putut citi %s: %s", name, err)
            return fallback


def usage_month(item: dict[str, Any]) -> tuple[int, int]:
    """Anul și luna unui rând de consum; (0, 0) dacă lipsesc."""
    year, month = parse_number(item.get("Year")), parse_number(item.get("Month"))
    if year and month and 1 <= month <= 12:
        return int(year), int(month)
    return 0, 0


def parse_date(value: Any) -> date | None:
    """Citește o dată dd/MM/yyyy."""
    try:
        return datetime.strptime(str(value), "%d/%m/%Y").date()
    except ValueError:
        return None


def parse_number(value: Any) -> float | None:
    """Citește un număr în format românesc ("1.580,10") sau simplu ("1580.10")."""
    text = str(value).strip()
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None
