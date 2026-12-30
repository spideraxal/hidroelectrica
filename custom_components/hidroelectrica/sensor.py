"""Senzorii integrării Hidroelectrica România."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import ATTRIBUTION, DOMAIN, URL_PORTAL
from .coordinator import (
    AccountData,
    HidroelectricaConfigEntry,
    HidroelectricaCoordinator,
    parse_date,
    parse_number,
    usage_month,
)

PARALLEL_UPDATES = 0

NA = "N/A"

MONTHS_RO = (
    "ianuarie",
    "februarie",
    "martie",
    "aprilie",
    "mai",
    "iunie",
    "iulie",
    "august",
    "septembrie",
    "octombrie",
    "noiembrie",
    "decembrie",
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HidroelectricaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Creează senzorii, inclusiv pe cei care apar ulterior (an sau cont nou)."""
    coordinator = entry.runtime_data
    known: set[tuple[str, int | None]] = set()

    @callback
    def _add_new_entities() -> None:
        entities: list[SensorEntity] = []
        for uan, data in coordinator.data.items():
            if (uan, None) not in known:
                known.add((uan, None))
                entities += [
                    DateContractSensor(coordinator, uan),
                    FacturaRestantaSensor(coordinator, uan),
                    SoldSensor(coordinator, uan),
                    IndexCurentSensor(coordinator, uan),
                    CitirePermisaSensor(coordinator, uan),
                    ConsumLunarSensor(coordinator, uan),
                ]
            for year in data.payments:
                if (uan, year) not in known:
                    known.add((uan, year))
                    entities.append(ArhivaPlatiSensor(coordinator, uan, year))
        async_add_entities(entities)

    _add_new_entities()
    entry.async_on_unload(coordinator.async_add_listener(_add_new_entities))


class HidroelectricaEntity(CoordinatorEntity[HidroelectricaCoordinator], SensorEntity):
    """Bază comună: un dispozitiv pentru fiecare cod de încasare."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: HidroelectricaCoordinator,
        uan: str,
        key: str,
        object_id: str | None = None,
    ) -> None:
        """Inițializare: `key` este unic în cadrul contului."""
        super().__init__(coordinator)
        self._uan = uan
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{uan}_{key}"
        self.entity_id = f"sensor.{DOMAIN}_{object_id or f'{key}_{uan}'}"
        street, number, city = self._address
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{uan}")},
            name=f"Hidroelectrica România - {street}, {number}, {city} ({uan})",
            manufacturer="Hidroelectrica România",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=URL_PORTAL,
        )

    @property
    def available(self) -> bool:
        """Indisponibil și când contul a dispărut din răspuns."""
        return super().available and self._uan in self.coordinator.data

    @property
    def _account(self) -> AccountData:
        """Datele contului."""
        return self.coordinator.data[self._uan]

    @property
    def _address(self) -> tuple[str, str, str]:
        """Strada, numărul și orașul din "număr, stradă, oraș"."""
        parts = str(self._account.login.get("Address") or "").split(", ")
        number, street, city = (parts + ["", "", ""])[:3]
        return street.capitalize() or NA, number or NA, city.capitalize() or NA


class DateContractSensor(HidroelectricaEntity):
    """Datele contractuale; starea este codul locului de consum."""

    _attr_icon = "mdi:file-document-edit-outline"
    _attr_name = "Date contract"

    def __init__(self, coordinator: HidroelectricaCoordinator, uan: str) -> None:
        """Inițializare senzor."""
        super().__init__(coordinator, uan, "date_contract")

    @property
    def native_value(self) -> str | None:
        """Codul locului de consum (NLC)."""
        return self._account.login.get("BPNumber")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Datele titularului."""
        login = self._account.login
        street, number, _ = self._address
        first, last = (
            str(login.get(key) or NA).capitalize() for key in ("FirstName", "LastName")
        )
        return {
            "Numele și prenumele": f"{first} {last}",
            "Telefon de contact": login.get("PrimeryContactNumber") or NA,
            "Număr cont utilitate": login.get("UtilityAccountNumber") or NA,
            "Cod loc de consum (NLC)": login.get("BPNumber") or NA,
            "Tip client": login.get("CustomerTypeDesc") or NA,
            "Adresa de consum": f"Strada {street}, {number}",
            "Localitate": str(login.get("CityName") or NA).capitalize(),
            "Țară": str(login.get("Country") or NA).capitalize(),
            "Ultima actualizare de date": self._account.setting.get("LastUpdate") or NA,
        }


class FacturaRestantaSensor(HidroelectricaEntity):
    """"Da" dacă există sold neachitat și scadența a venit, altfel "Nu"."""

    _attr_icon = "mdi:invoice-text-arrow-left"
    _attr_name = "Factura restantă"

    def __init__(self, coordinator: HidroelectricaCoordinator, uan: str) -> None:
        """Inițializare senzor."""
        super().__init__(coordinator, uan, "factura_restanta")

    @property
    def _overdue(self) -> float:
        """Suma restantă; 0 dacă nu este nimic de plată sau nu a venit scadența."""
        balance = parse_number(self._account.bill.get("rembalance")) or 0
        due = _bill_due_date(self._account)
        # Inclusiv în ziua scadenței, ca notificarea să vină cât se mai poate plăti
        return balance if balance > 0 and due and due <= dt_util.now().date() else 0

    @property
    def native_value(self) -> str:
        """Da sau Nu."""
        return "Da" if self._overdue else "Nu"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Suma restantă și ultima factură emisă."""
        attributes: dict[str, Any] = {}
        overdue = self._overdue
        if overdue and (due := _bill_due_date(self._account)):
            attributes["Plată restantă"] = (
                f"Datorie de {_format_lei(overdue)} (scadentă {due:%d/%m/%Y})"
            )
        attributes["Total neachitat"] = _format_lei(overdue)

        if invoices := self._account.invoices:
            latest = max(
                invoices, key=lambda i: parse_date(i.get("invoiceDate")) or date.min
            )
            attributes["────"] = ""
            attributes["Ultima factură emisă"] = (
                f"{latest.get('amount', NA)} lei din {latest.get('invoiceDate', NA)}"
            )
            if latest.get("invoiceType"):
                attributes["Tip"] = latest["invoiceType"]
            if latest.get("dueDate"):
                attributes["Scadentă"] = latest["dueDate"]
        return attributes


class SoldSensor(HidroelectricaEntity):
    """Soldul neachitat ca număr, indiferent dacă a venit sau nu scadența."""

    _attr_icon = "mdi:cash"
    _attr_name = "Sold de plată"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_native_unit_of_measurement = "RON"
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: HidroelectricaCoordinator, uan: str) -> None:
        """Inițializare senzor."""
        super().__init__(coordinator, uan, "sold")

    @property
    def native_value(self) -> float | None:
        """Soldul în lei."""
        return parse_number(self._account.bill.get("rembalance"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Scadența soldului."""
        due = _bill_due_date(self._account)
        return {"Scadență": f"{due:%d/%m/%Y}" if due else NA}


class IndexCurentSensor(HidroelectricaEntity):
    """Indexul contorului la cea mai recentă citire."""

    _attr_icon = "mdi:counter"
    _attr_name = "Index curent"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    def __init__(self, coordinator: HidroelectricaCoordinator, uan: str) -> None:
        """Inițializare senzor."""
        super().__init__(coordinator, uan, "index_curent")

    @property
    def native_value(self) -> int | None:
        """Cea mai recentă citire după dată, nu după poziția din răspuns."""
        for reading in self._account.readings:
            if (index := parse_number(reading.get("Index"))) is not None:
                return int(index)
        # Fără istoric: lista de indexuri a contorului, în care cel mai mare e ultimul
        series = str(self._account.meter.get("Index") or "").split(",")
        return max((int(i) for i in series if i.strip().isdigit()), default=None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Detaliile contorului și istoricul citirilor."""
        account = self._account
        attributes: dict[str, Any] = {}
        if account.pod:
            attributes["POD"] = account.pod.get("pod", NA)
            attributes["Instalație"] = account.pod.get("installation", NA)
        if account.meter:
            attributes["Serie contor"] = account.meter.get("CounterSeries", NA)
        if account.readings:
            attributes["Data ultimei citiri"] = account.readings[0].get("Date", NA)
        elif account.meter.get("MrDate"):
            attributes["Data ultimei citiri"] = _format_iso(account.meter["MrDate"])
        if previous := account.previous_read:
            attributes["Index anterior"] = previous.get("prevMRResult", NA)
            if previous.get("prevMRDate"):
                attributes["Data citirii anterioare"] = _format_iso(
                    previous["prevMRDate"]
                )
            attributes["Unitate"] = previous.get("uom", NA)
            attributes["Tip registru"] = previous.get("registerCat", NA)
            attributes["Distribuitor"] = previous.get("distributor", NA)
            attributes["Furnizor"] = previous.get("supplier", NA)
            attributes["Client distribuitor"] = previous.get("distCustomer", NA)
            attributes["Interval citire"] = previous.get("meterInterval", NA)
        if account.readings:
            attributes["---------------"] = ""
            attributes["Istoric citiri"] = len(account.readings)
            for number, item in enumerate(account.readings, start=1):
                label = f"#{number} {item.get('Date', NA)} ({item.get('ReadingType', '')})"
                attributes[label] = f"{item.get('Index', NA)} kWh"
        return attributes


class CitirePermisaSensor(HidroelectricaEntity):
    """"Da" cât timp indexul poate fi transmis, altfel "Nu"."""

    _attr_name = "Citire permisă"

    def __init__(self, coordinator: HidroelectricaCoordinator, uan: str) -> None:
        """Inițializare senzor."""
        super().__init__(coordinator, uan, "citire_permisa")

    @property
    def native_value(self) -> str | None:
        """Da sau Nu; necunoscut dacă serverul nu spune clar."""
        flag = str(self._account.window.get("Is_Window_Open")).lower()
        return {"1": "Da", "true": "Da", "0": "Nu", "false": "Nu"}.get(flag)

    @property
    def icon(self) -> str:
        """Icoana urmează starea."""
        if self.native_value == "Da":
            return "mdi:clock-check-outline"
        return "mdi:clock-alert-outline"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Perioadele, așa cum le trimite serverul."""
        window = self._account.window
        return {
            "Început perioadă": window.get("OpeningDate") or NA,
            "Sfârșit perioadă": window.get("ClosingDate") or NA,
            "Început perioada următoare": window.get("NextMonthOpeningDate") or NA,
            "Sfârșit perioada următoare": window.get("NextMonthClosingDate") or NA,
        }


class ConsumLunarSensor(HidroelectricaEntity):
    """Consumul facturat în cea mai recentă lună."""

    _attr_icon = "mdi:lightning-bolt"
    _attr_name = "Consum lunar"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    def __init__(self, coordinator: HidroelectricaCoordinator, uan: str) -> None:
        """Inițializare senzor."""
        super().__init__(coordinator, uan, "consum_lunar")

    @property
    def _months(self) -> list[tuple[str, float, float | None]]:
        """Luna, consumul în kWh și suma în lei, începând cu cea mai nouă."""
        months = []
        for item in self._account.usage:
            year, month = usage_month(item)
            # `value` este în kWh; `UsageValue`, în ciuda numelui, este suma în lei
            if year and (kwh := parse_number(item.get("value"))) is not None:
                label = f"{MONTHS_RO[month - 1]} {year}"
                months.append((label, kwh, parse_number(item.get("UsageValue"))))
        return months

    @property
    def native_value(self) -> float | None:
        """Consumul în kWh."""
        return next((kwh for _, kwh, _ in self._months), None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Lunile disponibile."""
        months = self._months
        attributes: dict[str, Any] = {"Luna": months[0][0] if months else NA}
        for label, kwh, amount in months:
            text = f"{kwh:g} kWh"
            if amount is not None:
                text += f" ({_format_lei(amount)})"
            attributes[f"Consum {label}"] = text
        return attributes


class ArhivaPlatiSensor(HidroelectricaEntity):
    """Plățile dintr-un an; starea este numărul lor."""

    _attr_icon = "mdi:cash-register"

    def __init__(
        self, coordinator: HidroelectricaCoordinator, uan: str, year: int
    ) -> None:
        """Inițializare senzor."""
        super().__init__(
            coordinator, uan, f"arhiva_plati_{year}", f"arhiva_plati_{uan}_{year}"
        )
        self._year = year
        self._attr_name = f"Arhivă plăți - {year}"

    @property
    def available(self) -> bool:
        """Indisponibil când anul nu mai este în istoricul trimis de server."""
        return super().available and self._year in self._account.payments

    @property
    def native_value(self) -> int:
        """Numărul de plăți."""
        return len(self._account.payments[self._year])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Fiecare plată și totalul anului."""
        attributes: dict[str, Any] = {}
        total = 0.0
        for number, payment in enumerate(self._account.payments[self._year], start=1):
            paid = parse_date(payment.get("paymentDate"))
            month = MONTHS_RO[paid.month - 1] if paid else "necunoscută"
            amount = payment.get("amount", "0,00")
            total += parse_number(amount) or 0
            attributes[f"Plată #{number} factură luna {month}"] = amount
        attributes["---------------"] = ""
        attributes["Plăți efectuate"] = self.native_value
        attributes["Total suma achitată"] = f"{total:.2f} lei"
        return attributes


def _bill_due_date(account: AccountData) -> date | None:
    """Scadența soldului (yyyyMMdd)."""
    try:
        return datetime.strptime(str(account.bill.get("duedate")), "%Y%m%d").date()
    except ValueError:
        return None


def _format_lei(value: float) -> str:
    """Formatează o sumă ca "1.234,56 lei"."""
    text = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{text} lei"


def _format_iso(value: str) -> str:
    """Transformă o dată ISO în dd/MM/yyyy."""
    try:
        return f"{datetime.fromisoformat(value):%d/%m/%Y}"
    except ValueError:
        return value
