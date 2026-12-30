"""Constante pentru integrarea Hidroelectrica România."""

DOMAIN = "hidroelectrica"

API_BASE_URL = "https://hidroelectrica-svc.smartcmobile.com"
URL_GET_ID = f"{API_BASE_URL}/API/UserLogin/GetId"
URL_VALIDATE_LOGIN = f"{API_BASE_URL}/API/UserLogin/ValidateUserLogin"
URL_USER_SETTING = f"{API_BASE_URL}/API/UserLogin/GetUserSetting"
URL_BILL = f"{API_BASE_URL}/Service/Billing/GetBill"
URL_BILL_HISTORY = f"{API_BASE_URL}/Service/Billing/GetBillingHistoryList"
URL_USAGE = f"{API_BASE_URL}/Service/Usage/GetUsageGeneration"
URL_WINDOW = f"{API_BASE_URL}/Service/SelfMeterReading/GetWindowDates"
URL_WINDOW_ENC = f"{API_BASE_URL}/Service/SelfMeterReading/GetWindowDatesENC"
URL_PODS = f"{API_BASE_URL}/Service/SelfMeterReading/GetPods"
URL_PREVIOUS_READ = f"{API_BASE_URL}/Service/SelfMeterReading/GetPreviousMeterRead"
URL_COUNTER_SERIES = f"{API_BASE_URL}/Service/IndexHistory/GetMeterCounterSeries"
URL_READ_HISTORY = f"{API_BASE_URL}/Service/IndexHistory/GetMeterReadHistory"
URL_PORTAL = "https://ihidro.ro/portal/"

CONF_UPDATE_INTERVAL = "update_interval"

# Intervale de actualizare (în secunde)
DEFAULT_UPDATE_INTERVAL = 3600
MIN_UPDATE_INTERVAL = 300
MAX_UPDATE_INTERVAL = 86400
# După o eroare de conexiune reîncercăm mai repede decât la intervalul normal
RETRY_INTERVAL = 300

ATTRIBUTION = "Date furnizate de Hidroelectrica România"
