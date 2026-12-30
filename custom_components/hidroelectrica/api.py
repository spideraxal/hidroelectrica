"""Client pentru API-ul Hidroelectrica România (iHidro)."""

from __future__ import annotations

import base64
from datetime import date, datetime
import logging
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import (
    URL_BILL,
    URL_BILL_HISTORY,
    URL_COUNTER_SERIES,
    URL_GET_ID,
    URL_PODS,
    URL_PREVIOUS_READ,
    URL_READ_HISTORY,
    URL_USAGE,
    URL_USER_SETTING,
    URL_VALIDATE_LOGIN,
    URL_WINDOW,
    URL_WINDOW_ENC,
)

_LOGGER = logging.getLogger(__name__)

_TIMEOUT = ClientTimeout(total=30)


class HidroelectricaError(Exception):
    """Eroare generică Hidroelectrica."""


class HidroelectricaConnectionError(HidroelectricaError):
    """Serverul nu poate fi contactat sau a răspuns neașteptat."""


class HidroelectricaAuthError(HidroelectricaError):
    """Utilizatorul sau parola nu sunt acceptate."""


class _SessionExpired(HidroelectricaError):
    """Serverul a răspuns cu 401."""


class HidroelectricaClient:
    """Client asincron; sesiunea serverului expiră după mai puțin de o oră."""

    def __init__(self, session: ClientSession, username: str, password: str) -> None:
        """Inițializare client."""
        self._session = session
        self._username = username
        self._password = password
        self._user_id = ""
        self._headers: dict[str, str] | None = None
        self._login_rows: list[dict[str, Any]] = []

    async def async_login(self) -> None:
        """Autentificare: GetId, apoi ValidateUserLogin."""
        self._headers = None
        try:
            result = await self._request(URL_GET_ID, {}, _headers("0"))
            keys = result.get("Data") or {}
            result = await self._request(
                URL_VALIDATE_LOGIN,
                self._login_payload(),
                _headers("0", keys.get("key"), keys.get("tokenId")),
            )
        except _SessionExpired as err:
            raise HidroelectricaConnectionError("Autentificare refuzată (401)") from err

        rows = _rows(result, "Table")
        if not rows:
            # O parolă greșită vine tot cu status 200, dar cu Status 0 și un mesaj
            message = str(result.get("Message") or "Răspuns de autentificare gol")
            if "parol" in message.lower():
                raise HidroelectricaAuthError(message)
            raise HidroelectricaConnectionError(message)

        self._login_rows = rows
        self._user_id = str(rows[0].get("UserID") or "")
        self._headers = _headers("1", self._user_id, rows[0].get("SessionToken"))

    async def async_get_accounts(self) -> dict[str, dict[str, Any]]:
        """Conturile, indexate după UtilityAccountNumber."""
        result = await self._post(URL_USER_SETTING, {"UserID": self._user_id})
        logins = {
            str(row["UtilityAccountNumber"]): row
            for row in reversed(self._login_rows)
            if row.get("UtilityAccountNumber")
        }
        accounts: dict[str, dict[str, Any]] = {}
        for row in _rows(result, "Table1") + _rows(result, "Table2"):
            uan = str(row.get("UtilityAccountNumber") or "")
            if uan and row.get("AccountNumber") and uan not in accounts:
                accounts[uan] = {"setting": row, "login": logins.get(uan, {})}
        if not accounts:
            # Un răspuns gol nu trebuie să treacă drept „contul nu mai există”
            raise HidroelectricaConnectionError("Serverul nu a trimis niciun cont")
        return accounts

    async def async_get_bill(self, uan: str, account: str) -> dict[str, Any]:
        """Soldul și scadența curente."""
        return await self._post(
            URL_BILL,
            {
                "LanguageCode": "RO",
                "UserID": self._user_id,
                "IsBillPDF": "0",
                "UtilityAccountNumber": uan,
                "AccountNumber": account,
            },
        )

    async def async_get_bill_history(
        self, uan: str, account: str, start: date, end: date
    ) -> dict[str, Any]:
        """Facturile și plățile din interval."""
        return await self._post(
            URL_BILL_HISTORY,
            {
                "LanguageCode": "RO",
                "UserID": self._user_id,
                "UtilityAccountNumber": uan,
                "AccountNumber": account,
                "FromDate": start.isoformat(),
                "ToDate": end.isoformat(),
            },
        )

    async def async_get_pod(self, uan: str) -> dict[str, Any]:
        """Primul punct de livrare al contului."""
        return _first(await self._post(URL_PODS, {"utilityAccountNumber": uan}))

    async def async_get_counter_series(
        self, uan: str, installation: str, pod: str
    ) -> dict[str, Any]:
        """Contorul montat la punctul de livrare."""
        return _first(
            await self._post(
                URL_COUNTER_SERIES,
                {
                    "utilityAccountNumber": uan,
                    "InstallationNumber": installation,
                    "podValue": pod,
                    "LanguageCode": "RO",
                },
            )
        )

    async def async_get_read_history(
        self, uan: str, installation: str, pod: str, serial: str
    ) -> list[dict[str, Any]]:
        """Istoricul citirilor contorului."""
        result = await self._post(
            URL_READ_HISTORY,
            {
                "utilityAccountNumber": uan,
                "podValue": pod,
                "LanguageCode": "RO",
                "InstallationNumber": installation,
                "SerialNumber": serial,
            },
        )
        return _dicts(result.get("Data"))

    async def async_get_previous_read(
        self, uan: str, installation: str, pod: str, customer: str
    ) -> dict[str, Any]:
        """Ultima citire facturată și datele distribuitorului."""
        return _first(
            await self._post(
                URL_PREVIOUS_READ,
                {
                    "UtilityAccountNumber": uan,
                    "InstallationNumber": installation,
                    "podValue": pod,
                    "LanguageCode": "RO",
                    "UserID": int(self._user_id) if self._user_id.isdigit() else 0,
                    "BasicValue": "",
                    "CustomerNumber": customer,
                    "Distributor": "",
                },
            )
        )

    async def async_get_window(self, uan: str, account: str) -> dict[str, Any]:
        """Perioada de autocitire; varianta ENC are aceleași date, cu starea criptată."""
        payload = {
            "MeterType": "E",
            "UserID": self._user_id,
            "UtilityAccountNumber": uan,
            "AccountNumber": account,
        }
        try:
            data = (await self._post(URL_WINDOW, payload)).get("Data")
        except HidroelectricaConnectionError as err:
            _LOGGER.debug("GetWindowDates indisponibil: %s", err)
            data = None
        if not isinstance(data, dict) or not data:
            data = (await self._post(URL_WINDOW_ENC, payload)).get("Data")
        return data if isinstance(data, dict) else {}

    async def async_get_usage(self, uan: str, account: str) -> list[dict[str, Any]]:
        """Consumul facturat pe luni."""
        return _rows(
            await self._post(
                URL_USAGE,
                {
                    "date": "",
                    "IsCSR": False,
                    "IsUSD": False,
                    "Mode": "M",
                    "HourlyType": "H",
                    "UsageType": "e",
                    "UsageOrGeneration": False,
                    "GroupId": 0,
                    "LanguageCode": "RO",
                    "Type": "D",
                    "MeterNumber": "",
                    "IsEnterpriseUser": False,
                    "SeasonType": 0,
                    "DateFromDaily": "",
                    "IsNetUsage": False,
                    "TimeOffset": "120",
                    "UserType": "Residential",
                    "DateToDaily": "",
                    "UtilityId": 0,
                    "IsLastTendays": False,
                    "UserID": self._user_id,
                    "UtilityAccountNumber": uan,
                    "AccountNumber": account,
                },
            ),
            "objUsageGenerationResultSetTwo",
        )

    async def _post(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Cerere autentificată, cu cel mult o re-autentificare la 401."""
        if self._headers is None:
            await self.async_login()
        try:
            return await self._request(url, payload, self._headers)
        except _SessionExpired:
            _LOGGER.debug("Sesiune expirată, re-autentificare")
        await self.async_login()
        try:
            return await self._request(url, payload, self._headers)
        except _SessionExpired as err:
            self._headers = None
            raise HidroelectricaConnectionError(
                f"{url} respinge sesiunea nouă (401)"
            ) from err

    async def _request(
        self, url: str, payload: dict[str, Any], headers: dict[str, str] | None
    ) -> dict[str, Any]:
        """Execută un POST și returnează blocul `result`."""
        try:
            async with self._session.post(
                url, json=payload, headers=headers, timeout=_TIMEOUT
            ) as response:
                if response.status == 401:
                    raise _SessionExpired
                if response.status != 200:
                    raise HidroelectricaConnectionError(
                        f"{url} a răspuns cu status {response.status}"
                    )
                data = await response.json(content_type=None)
        except (ClientError, TimeoutError, ValueError) as err:
            raise HidroelectricaConnectionError(
                f"Eroare la accesarea {url}: {err or type(err).__name__}"
            ) from err
        result = data.get("result") if isinstance(data, dict) else None
        return result if isinstance(result, dict) else {}

    def _login_payload(self) -> dict[str, Any]:
        """Câmpurile trimise de aplicația mobilă la autentificare."""
        now = datetime.now().strftime("%m/%d/%Y %H:%M:%S")
        return {
            "deviceType": "MobileApp",
            "OperatingSystem": "Android",
            "UpdatedDate": now,
            "Deviceid": "",
            "SessionCode": "",
            "LanguageCode": "RO",
            "password": self._password,
            "UserId": self._username,
            "TFADeviceid": "",
            "OSVersion": 14,
            "TimeOffSet": "120",
            "LUpdHideShow": now,
            "Browser": "NA",
        }


def _headers(source: str, user: Any = None, secret: Any = None) -> dict[str, str]:
    """Anteturile cererii, opțional cu autentificare Basic."""
    headers = {"SourceType": source, "User-Agent": "okhttp/4.9.0"}
    if user is not None:
        token = base64.b64encode(f"{user}:{secret}".encode()).decode()
        headers["Authorization"] = f"Basic {token}"
    return headers


def _dicts(value: Any) -> list[dict[str, Any]]:
    """Doar elementele de tip dict; null sau alt tip înseamnă listă goală."""
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _first(result: dict[str, Any]) -> dict[str, Any]:
    """Primul element din `Data`."""
    return next(iter(_dicts(result.get("Data"))), {})


def _rows(result: dict[str, Any], table: str) -> list[dict[str, Any]]:
    """Rândurile unui tabel din `Data`."""
    data = result.get("Data")
    return _dicts(data.get(table)) if isinstance(data, dict) else []
