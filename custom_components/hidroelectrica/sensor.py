"""
Definirea senzorilor pentru integrarea Hidroelectrica România.
"""

import logging
import datetime

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .const import DOMAIN, ATTRIBUTION

_LOGGER = logging.getLogger(__name__)

def _extract_year_from_dd_mm_yyyy(date_str: str) -> int:
    """
    Helper pentru a extrage anul dintr-un string gen "19/07/2023".
    Returnează un int (ex: 2023). În caz de eroare, returnează 0.
    """
    if not date_str or len(date_str.split("/")) < 3:
        return 0
    try:
        day, month, year = date_str.split("/")
        return int(year)
    except ValueError:
        return 0

async def async_setup_entry(hass, entry, async_add_entities):
    """
    Punctul de intrare pentru configurarea platformei 'sensor' în Home Assistant.
    """
    stored_data = hass.data[DOMAIN].get(entry.entry_id)
    if not stored_data:
        _LOGGER.error("Nu am găsit date pentru entry_id=%s", entry.entry_id)
        return

    coordinator = stored_data.get("coordinator")
    if not coordinator:
        _LOGGER.error("Nu am găsit coordinator pentru entry_id=%s", entry.entry_id)
        return

    entities = []

    # Pentru fiecare cont (uan, acc_no) creăm senzorii de bază:
    for account_info in coordinator.data.get("utility_accounts", []):
        uan = account_info["UtilityAccountNumber"]
        acc_no = account_info["AccountNumber"]

        # Senzorii de bază (exemplu, dacă ai deja aceste clase definite)
        entities.append(DateContractSensor(coordinator, entry, uan, acc_no))
        entities.append(FacturaRestantaSensor(coordinator, entry, uan, acc_no))
        entities.append(IndexCurentSensor(coordinator, entry, uan, acc_no))

        # -------------------------------------------------
        # 1. Creăm senzori ISTORIC FACTURI, câte unul per an
        # -------------------------------------------------
        # Protejăm accesul la "get_billing_history_list" prin fallback la {}
        facturi_data = coordinator.data["accounts_data"][uan].get("get_billing_history_list", {})
        result_block = facturi_data.get("result", {})
        facturi_list = result_block.get("objBillingPaymentHistoryEntity", [])

        if not facturi_list:
            _LOGGER.debug("Nu există plăți (sau objBillingPaymentHistoryEntity e gol) pentru UAN=%s", uan)
        else:
            # Grupăm plățile după an (extrag an din "paymentDate": dd/MM/yyyy)
            plati_pe_ani = {}
            for f in facturi_list:
                payment_date_str = f.get("paymentDate", "")  # ex: "19/07/2023"
                an = _extract_year_from_dd_mm_yyyy(payment_date_str)
                if an not in plati_pe_ani:
                    plati_pe_ani[an] = []
                plati_pe_ani[an].append(f)

            # Cream câte un sensor pt fiecare an găsit
            for an, lista_plati in plati_pe_ani.items():
                entities.append(ArhivaPlatiSensor(
                    coordinator,
                    entry,
                    uan,
                    acc_no,
                    an,
                    lista_plati
                ))

        # -------------------------------------------------
        # 2. Creăm senzori ISTORIC CONSUM, câte unul per an
        # -------------------------------------------------
        consum_data = coordinator.data["accounts_data"][uan].get("get_usage_generation", {})
        usage_result = consum_data.get("result", {})
        data_block = usage_result.get("Data", {})
        consum_list = data_block.get("objUsageGenerationResultSetTwo", [])

        if not consum_list:
            _LOGGER.debug("Nu există date de consum (sau objUsageGenerationResultSetTwo e gol) pentru UAN=%s", uan)
        else:
            consum_pe_ani = {}
            for c in consum_list:
                usage_date_str = c.get("UsageDate", "")  # ex: "31/10/2024"
                an_c = _extract_year_from_dd_mm_yyyy(usage_date_str)
                if an_c not in consum_pe_ani:
                    consum_pe_ani[an_c] = []
                consum_pe_ani[an_c].append(c)

    async_add_entities(entities, update_before_add=True)



# ------------------------------------------------------------------------
# Baza pentru senzori
# ------------------------------------------------------------------------
class HidroelectricaBaseSensor(CoordinatorEntity, SensorEntity):
    """
    Clasă de bază pentru senzori Hidroelectrica.
    Conține logica comună pentru a se lega la Coordinator, 
    și definește un device_info pentru contul specific.
    """

    def __init__(self, coordinator, config_entry, utility_account_number, account_number):
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._uan = utility_account_number
        self._acc_no = account_number
        self._attr_entity_id = None  # îl setăm în subclase

    @property
    def entity_id(self):
        """Returnează identificatorul explicit al entității."""
        return self._attr_entity_id

    @entity_id.setter
    def entity_id(self, value):
        """Setează identificatorul explicit al entității."""
        self._attr_entity_id = value

    @staticmethod
    def _safe_address_parts(address_str, index, default="N/A"):
        """Extrage o componentă din adresă, cu fallback la default."""
        parts = address_str.split(", ") if address_str else []
        if index < len(parts):
            return parts[index]
        return default

    @property
    def device_info(self):
        """Grupăm senzorii într-un "device" pentru fiecare UAN."""
        val_data = self._validate_login_data()
        address = val_data.get("Address", "N/A")
        street = self._safe_address_parts(address, 1, "N/A").capitalize()
        number = self._safe_address_parts(address, 0, "N/A")
        city = self._safe_address_parts(address, 2, "N/A").capitalize()
        return {
            "identifiers": {(DOMAIN, f"{self._config_entry.entry_id}_{self._uan}")},
            "name": f"Hidroelectrica România - {street}, {number}, {city} ({self._uan})",
            "manufacturer": "Ciprian Nicolae (cnecrea)",
            "model": "Hidroelectrica România",
            "entry_type": "service",
        }

    def _acc_data(self):
        """Helper pentru sub-dicționarul acestui UAN în coordinator."""
        all_acc_data = self.coordinator.data.get("accounts_data", {})
        return all_acc_data.get(self._uan, {})

    def _validate_login_data(self):
        """Returnează sub-dicționarul validate_user_login (API_URL_VALIDATE_LOGIN)."""
        return self._acc_data().get("validate_user_login", {})

    def _get_user_setting_data(self):
        """Returnează sub-dicționarul get_user_setting (API_URL_GET_USER_SETTING)."""
        return self._acc_data().get("get_user_setting", {})

# ------------------------------------------------------------------------
# DateContractSensor
# ------------------------------------------------------------------------
class DateContractSensor(HidroelectricaBaseSensor):
    """
    Senzor care afișează date contractuale.
    - Folosește: validate_user_login (API_URL_VALIDATE_LOGIN) și get_user_setting (API_URL_GET_USER_SETTING)
    """
    def __init__(self, coordinator, config_entry, utility_account_number, account_number):
        super().__init__(coordinator, config_entry, utility_account_number, account_number)
        self._attr_name = "Date contract"
        self._attr_unique_id = f"{config_entry.entry_id}_{utility_account_number}_date_contract"
        self._attr_entity_id = f"sensor.{DOMAIN}_date_contract_{utility_account_number}"
        self._attr_icon = "mdi:file-document-edit-outline"

    @property
    def entity_id(self):
        """Returnează identificatorul explicit al entității."""
        return self._attr_entity_id

    @entity_id.setter
    def entity_id(self, value):
        """Setează identificatorul explicit al entității."""
        self._attr_entity_id = value

    @property
    def native_value(self):
        """
        Exemplu: Afișăm 'UserName' din validate_user_login ca stare principală (sau alt câmp dorit).
        """
        val_data = self._validate_login_data()
        if not val_data:
            return None
        return val_data.get("BPNumber", "N/A")

    @property
    def extra_state_attributes(self):
        """
        Ca atribute secundare, combinăm info din validate_user_login și get_user_setting.
        """
        val_data = self._validate_login_data()
        set_data = self._get_user_setting_data()

        address = val_data.get("Address", "N/A")
        street = self._safe_address_parts(address, 1, "N/A").capitalize()
        number = self._safe_address_parts(address, 0, "N/A")

        return {
            "Numele și prenumele": f"{val_data.get('FirstName', 'N/A').capitalize()} {val_data.get('LastName', 'N/A').capitalize()}",
            "Telefon de contact": val_data.get("PrimeryContactNumber", "N/A"),
            "Număr cont utilitate": val_data.get("UtilityAccountNumber", "N/A"),
            "Cod loc de consum (NLC)": val_data.get("BPNumber", "N/A"),
            "Tip client": val_data.get("CustomerTypeDesc", "N/A"),
            "Adresa de consum": f"Strada {street}, {number}",
            "Localitate": val_data.get("CityName", "N/A").capitalize(),
            "Țară": val_data.get("Country", "N/A").capitalize(),
            "Ultima actualizare de date": set_data.get("LastUpdate", "N/A"),
            "attribution": ATTRIBUTION,
        }


# ------------------------------------------------------------------------
# FacturaRestantaSensor
# Responsabilitate: Facturi restante (depășite ca dată scadentă)
# Surse: get_bill (rembalance, duedate), get_billing_history_list (facturi individuale)
# Logica state: "Da" dacă rembalance > 0 ȘI duedate < azi
#               (diferit de native_value care verifică doar rembalance > 0)
# ------------------------------------------------------------------------
class FacturaRestantaSensor(HidroelectricaBaseSensor):
    """
    Senzor pentru afișarea facturilor restante (neplătite și scadente).
    """

    def __init__(self, coordinator, config_entry, utility_account_number, account_number):
        super().__init__(coordinator, config_entry, utility_account_number, account_number)
        self._attr_name = "Factura restantă"
        self._attr_unique_id = f"{config_entry.entry_id}_{utility_account_number}_factura_restanta"
        self._attr_entity_id = f"sensor.{DOMAIN}_factura_restanta_{utility_account_number}"
        self._attr_icon = "mdi:invoice-text-arrow-left"

    @property
    def entity_id(self):
        """Returnează identificatorul explicit al entității."""
        return self._attr_entity_id

    @entity_id.setter
    def entity_id(self, value):
        """Setează identificatorul explicit al entității."""
        self._attr_entity_id = value

    def _is_overdue(self):
        """Verifică dacă soldul este depășit ca termen de plată."""
        bill_data = self._get_bill_data()
        if not bill_data:
            return False

        result_block = bill_data.get("result", {})
        rembalance = result_block.get("rembalance", "0")

        try:
            val = float(str(rembalance).replace(",", "."))
            if val <= 0:
                return False
        except (ValueError, AttributeError):
            return False

        # Verificăm dacă data scadenței este depășită
        duedate = result_block.get("duedate", "")
        if duedate and len(duedate) == 8:
            try:
                due = datetime.datetime.strptime(duedate, "%Y%m%d")
                return datetime.datetime.now() > due
            except ValueError:
                pass

        # Dacă nu putem parsa duedate dar avem sold > 0,
        # nu considerăm restant
        return False

    @staticmethod
    def _format_duedate(duedate):
        """Formatează duedate din format yyyyMMdd în dd/MM/yyyy."""
        if not duedate or len(duedate) != 8:
            return duedate or "Necunoscut"
        try:
            parsed = datetime.datetime.strptime(duedate, "%Y%m%d")
            return parsed.strftime("%d/%m/%Y")
        except ValueError:
            return duedate

    @staticmethod
    def _format_ron(value):
        """Formatează un număr ca sumă în lei (format românesc)."""
        return f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    @property
    def native_value(self):
        """Returnează 'Da' dacă există factură restantă, 'Nu' altfel."""
        return "Da" if self._is_overdue() else "Nu"

    @property
    def extra_state_attributes(self):
        """
        Afișăm detalii adiționale despre factura restantă:
        - 'Total neachitat': Suma totală neachitată (mereu prezent).
        - 'Plată restantă': Detalii despre datorie și scadență (dacă e restantă).
        - Info ultima factură emisă din billing_history.
        """
        bill_data = self._get_bill_data()

        if not bill_data:
            return {
                "Total neachitat": "0,00 lei",
                "Detalii": "Nu există facturi restante",
                "attribution": ATTRIBUTION,
            }

        result_block = bill_data.get("result", {})
        attributes = {}

        if self._is_overdue():
            rembalance = result_block.get("rembalance", "0")
            try:
                val = float(str(rembalance).replace(",", "."))
                duedate_formatted = self._format_duedate(result_block.get("duedate", ""))
                formatted_val = self._format_ron(val)
                attributes["Plată restantă"] = (
                    f"Datorie de {formatted_val} lei (scadentă {duedate_formatted})"
                )
                attributes["Total neachitat"] = f"{formatted_val} lei"
            except (ValueError, AttributeError):
                attributes["Total neachitat"] = "Necunoscut"
        else:
            attributes["Total neachitat"] = "0,00 lei"

        # Ultima factură emisă din billing_history
        billing_data = self._acc_data().get("get_billing_history_list", {})
        billing_result = billing_data.get("result", {})
        billing_list = billing_result.get("objBillingHistoryEntity", [])

        if billing_list:
            def _parse_invoice_date(date_str):
                if not date_str:
                    return datetime.datetime.min
                try:
                    parts = date_str.split("/")
                    if len(parts) == 3:
                        return datetime.datetime(int(parts[2]), int(parts[1]), int(parts[0]))
                except (ValueError, IndexError):
                    pass
                return datetime.datetime.min

            latest = max(billing_list, key=lambda e: _parse_invoice_date(e.get("invoiceDate", "")))
            attributes["────"] = ""
            attributes["Ultima factură emisă"] = (
                f"{latest.get('amount', 'N/A')} lei din {latest.get('invoiceDate', 'N/A')}"
            )
            if latest.get("invoiceType"):
                attributes["Tip"] = latest["invoiceType"]
            if latest.get("dueDate"):
                attributes["Scadentă"] = latest["dueDate"]

        attributes["attribution"] = ATTRIBUTION
        return attributes

    def _get_bill_data(self):
        """Returnează sub-dicționarul get_bill (API_URL_GET_BILL)."""
        return self._acc_data().get("get_bill", {})



# ------------------------------------------------------------------------
# IndexCurentSensor
# ------------------------------------------------------------------------
class IndexCurentSensor(HidroelectricaBaseSensor):
    """
    Senzor care afișează indexul curent al contorului (ultima citire).
    Folosește datele din GetMeterCounterSeries și GetMeterReadHistory.
    """

    def __init__(self, coordinator, config_entry, utility_account_number, account_number):
        super().__init__(coordinator, config_entry, utility_account_number, account_number)
        self._attr_name = "Index curent"
        self._attr_unique_id = f"{config_entry.entry_id}_{utility_account_number}_index_curent"
        self._attr_entity_id = f"sensor.{DOMAIN}_index_curent_{utility_account_number}"
        self._attr_icon = "mdi:counter"
        self._attr_native_unit_of_measurement = "kWh"
        self._attr_state_class = "total_increasing"
        self._attr_device_class = "energy"

    @property
    def entity_id(self):
        return self._attr_entity_id

    @entity_id.setter
    def entity_id(self, value):
        self._attr_entity_id = value

    @property
    def native_value(self):
        """Returnează ultimul index (cea mai recentă citire)."""
        cs_data = self._acc_data().get("get_meter_counter_series", {})
        data_list = cs_data.get("result", {}).get("Data", [])
        if not data_list:
            return None
        index_str = data_list[0].get("Index", "")
        if not index_str:
            return None
        values = index_str.split(",")
        try:
            return int(values[-1])
        except (ValueError, IndexError):
            return None

    @property
    def extra_state_attributes(self):
        """Atribute cu detalii despre POD, contor și istoric citiri."""
        acc = self._acc_data()
        attributes = {}

        # POD info
        pods_data = acc.get("get_pods", {})
        pods_list = pods_data.get("result", {}).get("Data", [])
        if pods_list:
            pod_info = pods_list[0]
            attributes["POD"] = pod_info.get("pod", "N/A")
            attributes["Instalație"] = pod_info.get("installation", "N/A")

        # Counter series info
        cs_data = acc.get("get_meter_counter_series", {})
        cs_list = cs_data.get("result", {}).get("Data", [])
        if cs_list:
            cs = cs_list[0]
            attributes["Serie contor"] = cs.get("CounterSeries", "N/A")
            mr_date = cs.get("MrDate", "")
            if mr_date:
                try:
                    dt = datetime.datetime.fromisoformat(mr_date.replace("Z", "+00:00"))
                    attributes["Data ultimei citiri"] = dt.strftime("%d/%m/%Y")
                except ValueError:
                    attributes["Data ultimei citiri"] = mr_date

        # Previous meter read info
        prev_data = acc.get("get_previous_meter_read", {})
        prev_list = prev_data.get("result", {}).get("Data", [])
        if prev_list:
            prev = prev_list[0]
            attributes["Index anterior"] = prev.get("prevMRResult", "N/A")
            prev_date = prev.get("prevMRDate", "")
            if prev_date:
                try:
                    dt = datetime.datetime.fromisoformat(prev_date.replace("Z", "+00:00"))
                    attributes["Data citirii anterioare"] = dt.strftime("%d/%m/%Y")
                except ValueError:
                    attributes["Data citirii anterioare"] = prev_date
            attributes["Unitate"] = prev.get("uom", "N/A")
            attributes["Tip registru"] = prev.get("registerCat", "N/A")
            attributes["Distribuitor"] = prev.get("distributor", "N/A")
            attributes["Furnizor"] = prev.get("supplier", "N/A")
            attributes["Client distribuitor"] = prev.get("distCustomer", "N/A")
            attributes["Interval citire"] = prev.get("meterInterval", "N/A")

        # Read history (last entries)
        hist_data = acc.get("get_meter_read_history", {})
        hist_list = hist_data.get("result", {}).get("Data", [])
        if hist_list:
            attributes["---------------"] = ""
            attributes["Istoric citiri"] = len(hist_list)
            for idx, entry in enumerate(hist_list):
                date_str = entry.get("Date", "N/A")
                index_val = entry.get("Index", "N/A")
                reading_type = entry.get("ReadingType", "")
                attr_key = f"#{idx + 1} {date_str} ({reading_type})"
                attributes[attr_key] = f"{index_val} kWh"

        attributes["attribution"] = ATTRIBUTION
        return attributes


# ------------------------------------------------------------------------
# ArhivaPlatiSensor
# ------------------------------------------------------------------------
class ArhivaPlatiSensor(HidroelectricaBaseSensor):
    """
    Senzor care afișează numărul de plăți (PaymentHistory) pentru un an specific.
    Exemplu: 'Arhivă plăți - 2023'
    """

    def __init__(self, coordinator, config_entry, utility_account_number, account_number, an, facturi_list_an):
        super().__init__(coordinator, config_entry, utility_account_number, account_number)
        self._an = an  # de ex. 2023
        self._facturi_list_an = facturi_list_an  # toate plățile din acel an

        self._attr_name = f"Arhivă plăți - {an}"
        self._attr_unique_id = f"{config_entry.entry_id}_{utility_account_number}_arhiva_plati_{an}"
        self._attr_entity_id = f"sensor.{DOMAIN}_arhiva_plati_{utility_account_number}_{an}"
        self._attr_icon = "mdi:cash-register"

    @staticmethod
    def _parse_amount(amount_str):
        """
        Convertește o sumă în format european în float.
        Exemplu: '1.580,10' -> 1580.10
        """
        try:
            # Înlocuiește punctul pentru separarea miilor și virgula cu punct pentru zecimale
            return float(amount_str.replace(".", "").replace(",", "."))
        except ValueError:
            _LOGGER.error("Eroare la parsarea sumei: %s", amount_str)
            return 0.0

    @property
    def native_value(self):
        """
        Afișăm numărul total de plăți pentru acest an.
        """
        return len(self._facturi_list_an)

    @property
    def extra_state_attributes(self):
        if not self._facturi_list_an:
            return {}

        # Dicționar în care vom pune atributele
        attributes = {}

        # Mapare numerică -> lunile în română
        MONTHS_RO = {
            "01": "ianuarie", "02": "februarie", "03": "martie",
            "04": "aprilie", "05": "mai", "06": "iunie",
            "07": "iulie", "08": "august", "09": "septembrie",
            "10": "octombrie", "11": "noiembrie", "12": "decembrie"
        }

        # Inițializăm totaluri
        total_suma = 0.0
        total_facturi = len(self._facturi_list_an)

        for idx, payment in enumerate(self._facturi_list_an, start=1):
            raw_date = payment.get("paymentDate", "")
            luna_str = "00"
            if len(raw_date.split("/")) == 3:
                _, month, _ = raw_date.split("/")
                luna_str = month

            luna_text = MONTHS_RO.get(luna_str, "necunoscută")
            amount_str = payment.get("amount", "0.00")

            # Adăugăm la total suma achitată
            total_suma += self._parse_amount(amount_str)

            attr_key = f"Plată #{idx} factură luna {luna_text}"
            attributes[attr_key] = amount_str

        # Adăugăm totaluri și atribuire
        attributes["---------------"] = ""
        attributes["Plăți efectuate"] = total_facturi
        attributes["Total suma achitată"] = f"{total_suma:.2f} lei"
        attributes["attribution"] = ATTRIBUTION

        return attributes
