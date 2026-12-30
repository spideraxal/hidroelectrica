"""Teste cu un server iHidro simulat."""

import base64
from datetime import timedelta

from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMockResponse,
)
import pytest

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.helpers import entity_registry as er

DOMAIN = "hidroelectrica"
BASE = "https://hidroelectrica-svc.smartcmobile.com"
UAN = "8000000001"
LOGIN = {"username": "u@x.ro", "password": "good"}
OPTIONS = {"update_interval": 3600}
PATHS = (
    "API/UserLogin/GetId",
    "API/UserLogin/ValidateUserLogin",
    "API/UserLogin/GetUserSetting",
    "Service/Billing/GetBill",
    "Service/Billing/GetBillingHistoryList",
    "Service/Usage/GetUsageGeneration",
    "Service/SelfMeterReading/GetWindowDates",
    "Service/SelfMeterReading/GetWindowDatesENC",
    "Service/SelfMeterReading/GetPods",
    "Service/SelfMeterReading/GetPreviousMeterRead",
    "Service/IndexHistory/GetMeterCounterSeries",
    "Service/IndexHistory/GetMeterReadHistory",
)
INDEX = f"sensor.{DOMAIN}_index_curent_{UAN}"
BILL = f"sensor.{DOMAIN}_factura_restanta_{UAN}"
BALANCE = f"sensor.{DOMAIN}_sold_{UAN}"
WINDOW = f"sensor.{DOMAIN}_citire_permisa_{UAN}"
USAGE = f"sensor.{DOMAIN}_consum_lunar_{UAN}"


def reading(date, index):
    return {"Date": date, "Index": index, "ReadingType": "Autocitire"}


class FakeServer:
    """Imită iHidro: o parolă greșită primește tot status 200."""

    def __init__(self, mock):
        self.password = "good"
        self.status = 200
        self.login_message = "Nume de utilizator sau parola incorecte."
        self.token = 0
        self.reject_sessions = False
        self.fail = set()
        self.window = {"OpeningDate": "20", "ClosingDate": "26", "Is_Window_Open": "0"}
        self.usage = [
            {"Year": 2025, "Month": 12, "value": 90, "UsageValue": 120.5},
            {"Year": 2026, "Month": 11, "value": 143.0, "UsageValue": 200.4},
            {"Year": 2026, "Month": 10, "value": "150,5", "UsageValue": None},
        ]
        self.calls = []
        self.accounts = [{"UtilityAccountNumber": UAN, "AccountNumber": "55", "LastUpdate": "azi"}]
        self.bill = {"rembalance": "0,00", "duedate": "20261104"}
        self.payments = [
            {"paymentDate": "10/02/2026", "amount": "1.100,50"},
            {"paymentDate": "10/12/2025", "amount": "99,50"},
        ]
        self.invoices = [
            {"invoiceDate": "05/11/2026", "amount": "180,00", "dueDate": "05/12/2026"},
            {"invoiceDate": "05/12/2026", "amount": "200,40", "dueDate": "04/01/2027"},
        ]
        self.pods = [{"pod": "RO1", "installation": "I1", "accountID": "C1"}]
        self.series = [{"CounterSeries": "S1", "Index": "3000,2500,1000", "MrDate": "2026-11-15T00:00:00Z"}]
        self.readings = [reading("15/11/2026", "3000"), reading("15/08/2026", "2500"), reading("15/05/2025", "1000")]
        for path in PATHS:
            mock.post(f"{BASE}/{path}", side_effect=self.handle)

    async def handle(self, method, url, data):
        name = url.path.rsplit("/", 1)[-1]
        self.calls.append(name)

        def reply(result, status=200):
            return AiohttpClientMockResponse(method, url, status=status, json={"result": result})

        if self.status != 200:
            return reply(None, self.status)
        if name == "GetId":
            return reply({"Data": {"key": "k", "tokenId": "t"}})
        if name == "ValidateUserLogin":
            if data["password"] != self.password:
                return reply({"Status": 0, "Message": self.login_message, "Data": {}})
            self.token += 1
            return reply({"Data": {"Table": [{
                "UserID": "9", "SessionToken": f"s{self.token}", "UtilityAccountNumber": UAN,
                "BPNumber": "NLC1", "FirstName": "ION", "LastName": "POP",
                "Address": "10, STRADA EXEMPLU, ORAS", "CityName": "ORAS", "Country": None,
            }]}})
        if name in self.fail:
            return reply(None, 400)
        if self.reject_sessions:
            return reply(None, 401)
        return reply({
            "GetUserSetting": {"Data": {"Table1": self.accounts, "Table2": None}},
            "GetBill": self.bill,
            "GetBillingHistoryList": {
                "objBillingPaymentHistoryEntity": self.payments,
                "objBillingHistoryEntity": self.invoices,
            },
            "GetPods": {"Data": self.pods},
            "GetUsageGeneration": {"Data": {"objUsageGenerationResultSetTwo": self.usage}},
            "GetWindowDates": {"Data": self.window},
            "GetWindowDatesENC": {"Data": {"OpeningDate": "20", "Is_Window_Open": "Zm9v"}},
            "GetPreviousMeterRead": {"Data": [{"prevMRResult": "2500", "prevMRDate": "2026-08-15T00:00:00Z"}]},
            "GetMeterCounterSeries": {"Data": self.series},
            "GetMeterReadHistory": {"Data": self.readings},
        }[name])


@pytest.fixture
def server(aioclient_mock):
    return FakeServer(aioclient_mock)


@pytest.fixture(autouse=True)
async def _clock(hass, freezer):
    await hass.config.async_set_time_zone("Europe/Bucharest")
    freezer.move_to("2026-12-30T10:00:00+02:00")


async def setup(hass, **kwargs):
    entry = MockConfigEntry(**{
        "domain": DOMAIN, "data": LOGIN, "options": OPTIONS, "version": 1, "minor_version": 2,
    } | kwargs)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def tick(hass, freezer, seconds):
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.mark.parametrize("reverse", [False, True])
async def test_index_is_latest_by_date(hass, server, reverse):
    """Regresie: 3.1.0 lua ultimul element, adică cea mai veche citire."""
    if reverse:
        server.readings.reverse()
        server.series[0]["Index"] = "1000,2500,3000"
    await setup(hass)
    state = hass.states.get(INDEX)
    assert state.state == "3000"
    assert state.attributes["Data ultimei citiri"] == "15/11/2026"
    assert state.attributes["#1 15/11/2026 (Autocitire)"] == "3000 kWh"
    assert state.attributes["#3 15/05/2025 (Autocitire)"] == "1000 kWh"
    assert state.attributes["state_class"] == "total_increasing"


async def test_index_without_history(hass, server):
    server.readings = None
    await setup(hass)
    assert hass.states.get(INDEX).state == "3000"
    assert hass.states.get(INDEX).attributes["Data ultimei citiri"] == "15/11/2026"


async def test_new_meter_uses_newest_reading(hass, server):
    """La schimbarea contorului indexul nou este mai mic, dar mai recent."""
    server.readings.insert(0, reading("20/12/2026", "12"))
    await setup(hass)
    assert hass.states.get(INDEX).state == "12"


async def test_account_without_meter(hass, server):
    server.pods = None
    await setup(hass)
    assert hass.states.get(INDEX).state == "unknown"
    assert hass.states.get(BILL).state == "Nu"


@pytest.mark.parametrize(
    ("balance", "due", "state", "unpaid", "number"),
    [
        ("0,00", "20261104", "Nu", "0,00 lei", "0.0"),
        ("200,40", "20270104", "Nu", "0,00 lei", "200.4"),
        ("1.200,40", "20261230", "Da", "1.200,40 lei", "1200.4"),
        ("200.40", "20261229", "Da", "200,40 lei", "200.4"),
        ("-20,00", "20261229", "Nu", "0,00 lei", "-20.0"),
        (None, None, "Nu", "0,00 lei", "unknown"),
    ],
)
async def test_bill(hass, server, balance, due, state, unpaid, number):
    server.bill = {"rembalance": balance, "duedate": due}
    await setup(hass)
    assert hass.states.get(BILL).state == state
    assert hass.states.get(BILL).attributes["Total neachitat"] == unpaid
    assert hass.states.get(BILL).attributes["Ultima factură emisă"] == "200,40 lei din 05/12/2026"
    assert hass.states.get(BALANCE).state == number


@pytest.mark.parametrize(("flag", "state"), [("1", "Da"), (0, "Nu"), (True, "Da"), ("Zm9v", "unknown"), (None, "unknown")])
async def test_reading_window(hass, server, flag, state):
    server.window["Is_Window_Open"] = flag
    await setup(hass)
    assert hass.states.get(WINDOW).state == state
    assert hass.states.get(WINDOW).attributes["Sfârșit perioadă"] == "26"


async def test_reading_window_falls_back_for_dates(hass, server):
    """Varianta ENC are datele, dar starea ei criptată nu se ghicește."""
    server.fail = {"GetWindowDates"}
    await setup(hass)
    assert hass.states.get(WINDOW).state == "unknown"
    assert hass.states.get(WINDOW).attributes["Început perioadă"] == "20"


async def test_monthly_usage(hass, server):
    await setup(hass)
    state = hass.states.get(USAGE)
    assert float(state.state) == 143
    assert state.attributes["Luna"] == "noiembrie 2026"
    assert state.attributes["Consum noiembrie 2026"] == "143 kWh (200,40 lei)"
    assert state.attributes["Consum octombrie 2026"] == "150.5 kWh"


@pytest.mark.parametrize("usage", [None, [], [{"Year": None, "Month": 13, "value": 5}]])
async def test_monthly_usage_missing(hass, server, usage):
    server.usage = usage
    await setup(hass)
    assert hass.states.get(USAGE).state == "unknown"


async def test_optional_data_does_not_break_the_rest(hass, server, freezer):
    """GetPreviousMeterRead poate răspunde 400 în afara perioadei de citire."""
    await setup(hass)
    server.fail = {"GetPreviousMeterRead", "GetUsageGeneration", "GetWindowDates", "GetWindowDatesENC"}
    server.readings.insert(0, reading("20/12/2026", "3100"))
    await tick(hass, freezer, 3601)
    assert hass.states.get(INDEX).state == "3100"
    assert hass.states.get(INDEX).attributes["Index anterior"] == "2500"
    assert float(hass.states.get(USAGE).state) == 143
    assert hass.states.get(WINDOW).state == "unknown"


async def test_optional_data_missing_at_startup(hass, server):
    server.fail = {"GetPreviousMeterRead", "GetUsageGeneration", "GetWindowDates", "GetWindowDatesENC"}
    assert (await setup(hass)).state is ConfigEntryState.LOADED
    assert hass.states.get(INDEX).state == "3000"


async def test_produced_energy_is_not_the_index(hass, server):
    server.readings.insert(0, reading("20/12/2026", "77") | {"Registers": "1.8.0_P"})
    await setup(hass)
    assert hass.states.get(INDEX).state == "3000"


async def test_payments_update_and_new_year(hass, server, freezer):
    """Regresie: arhiva era calculată o singură dată, la pornire."""
    await setup(hass)
    entity = f"sensor.{DOMAIN}_arhiva_plati_{UAN}_2026"
    assert hass.states.get(entity).state == "1"
    assert hass.states.get(entity).attributes["Total suma achitată"] == "1100.50 lei"
    server.payments = [
        {"paymentDate": "05/01/2027", "amount": "10,00"},
        {"paymentDate": "30/12/2026", "amount": "20,00"},
        *server.payments,
    ]
    await tick(hass, freezer, 3601)
    assert hass.states.get(entity).state == "2"
    assert hass.states.get(f"sensor.{DOMAIN}_arhiva_plati_{UAN}_2027").state == "1"


async def test_no_expired_session_on_poll(hass, server, freezer):
    """O autentificare pe actualizare, fără 401 și fără cereri repetate."""
    await setup(hass)
    first = len(server.calls)
    await tick(hass, freezer, 3601)
    assert len(server.calls) == 2 * first == 22
    assert server.token == 2


async def test_rejected_session_does_not_loop(hass, server):
    server.reject_sessions = True
    entry = await setup(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert server.calls.count("ValidateUserLogin") == 2


async def test_outage_recovers_quickly(hass, server, freezer):
    await setup(hass)
    server.status = 500
    await tick(hass, freezer, 3601)
    assert hass.states.get(INDEX).state == "unavailable"
    server.status = 200
    await tick(hass, freezer, 301)
    assert hass.states.get(INDEX).state == "3000"


async def test_empty_account_list_is_an_error(hass, server):
    server.accounts = []
    assert (await setup(hass)).state is ConfigEntryState.SETUP_RETRY


async def test_changed_password_starts_reauth(hass, server, freezer):
    entry = await setup(hass)
    server.password = "new"
    await tick(hass, freezer, 3601)
    flow = hass.config_entries.flow.async_progress()[0]
    assert flow["context"]["source"] == "reauth"
    calls = len(server.calls)
    await tick(hass, freezer, 3601)
    assert len(server.calls) - calls <= 2

    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"password": "bad"})
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"password": "new"})
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert entry.data["password"] == "new"
    assert hass.states.get(INDEX).state == "3000"


async def test_other_login_failure_is_not_reauth(hass, server):
    server.password = "x"
    server.login_message = "Serviciul este în mentenanță."
    assert (await setup(hass)).state is ConfigEntryState.SETUP_RETRY
    assert not hass.config_entries.flow.async_progress()


async def test_user_flow(hass, server):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN | {"password": "bad"})
    assert result["errors"] == {"base": "invalid_auth"}
    server.status = 500
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    assert result["errors"] == {"base": "cannot_connect"}
    server.status = 200
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    await hass.async_block_till_done()
    assert result["title"] == "Hidroelectrica (u@x.ro)"
    assert result["data"] == LOGIN
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    assert result["reason"] == "already_configured"


async def test_reconfigure_and_options(hass, server):
    entry = await setup(hass)
    flow = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"password": "good"})
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(flow["flow_id"], {"update_interval": 7200})
    await hass.async_block_till_done()
    assert entry.runtime_data.update_interval == timedelta(seconds=7200)


@pytest.mark.parametrize(("options", "expected"), [({}, 1800), ({"update_interval": 900}, 900)])
async def test_upgrade_from_3_1_keeps_entities(hass, server, options, expected):
    """ID-urile existente (inclusiv sufixul _2) și intervalul se păstrează."""
    entry = MockConfigEntry(
        domain=DOMAIN, data=LOGIN | {"update_interval": 1800}, options=options, version=1, minor_version=1
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    old = {
        key: registry.async_get_or_create(
            "sensor", DOMAIN, f"{entry.entry_id}_{UAN}_{key}", config_entry=entry, suggested_object_id=f"old_{key}_2"
        ).entity_id
        for key in ("date_contract", "factura_restanta", "index_curent", "arhiva_plati_2025", "arhiva_plati_2026")
    }
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.data == LOGIN
    assert entry.runtime_data.update_interval == timedelta(seconds=expected)
    for entity_id in old.values():
        assert hass.states.get(entity_id).state not in ("unavailable", "unknown")
    assert len(er.async_entries_for_config_entry(registry, entry.entry_id)) == 8  # + Sold de plată, Citire permisă, Consum lunar


async def test_unload_and_headers(hass, server, aioclient_mock):
    entry = await setup(hass)
    header = aioclient_mock.mock_calls[-1][3]["Authorization"]
    assert base64.b64decode(header.split()[1]) == b"9:s1"
    contract = hass.states.get(f"sensor.{DOMAIN}_date_contract_{UAN}")
    assert contract.state == "NLC1"
    assert contract.attributes["Adresa de consum"] == "Strada Strada exemplu, 10"
    assert contract.attributes["Numele și prenumele"] == "Ion Pop"
    assert await hass.config_entries.async_unload(entry.entry_id)
