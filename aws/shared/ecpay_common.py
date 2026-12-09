"""Shared ECPay helpers (stdlib only). Bundled next to index.py in every ECPay Lambda zip."""
import base64, calendar, hashlib, json, time, urllib.parse
from datetime import datetime, timedelta, timezone

import boto3

TS_FMT = "%Y-%m-%dT%H:%M:%SZ"  # fixed-width UTC; the parser grace check compares these as strings
CASHIER = {"stage": "https://payment-stage.ecpay.com.tw", "prod": "https://payment.ecpay.com.tw"}
TW = timezone(timedelta(hours=8))

_sm = boto3.client("secretsmanager")
_cfg = None


def ecpay_cfg():
    global _cfg
    if _cfg is None:
        _cfg = json.loads(_sm.get_secret_value(SecretId="flight/ecpay")["SecretString"])
    return _cfg


def base_url():
    return CASHIER.get(ecpay_cfg().get("env", "stage"), CASHIER["stage"])


# ---------- CheckMacValue (SHA256, AIO) ----------
def ecpay_url_encode(s):
    e = urllib.parse.quote_plus(str(s)).replace("~", "%7E").lower()
    for o, n in (("%2d", "-"), ("%5f", "_"), ("%2e", "."), ("%21", "!"), ("%2a", "*"), ("%28", "("), ("%29", ")")):
        e = e.replace(o, n)
    return e


def gen_cmv(params, hash_key, hash_iv):
    items = {k: v for k, v in params.items() if k != "CheckMacValue"}  # KEEP empty-string values
    body = "&".join("%s=%s" % (k, items[k]) for k in sorted(items, key=str.lower))
    raw = "HashKey=%s&%s&HashIV=%s" % (hash_key, body, hash_iv)
    return hashlib.sha256(ecpay_url_encode(raw).encode("utf-8")).hexdigest().upper()


def sign(params):
    c = ecpay_cfg()
    return gen_cmv(params, c["hash_key"], c["hash_iv"])


def verify(params):
    c = ecpay_cfg()
    got = str(params.get("CheckMacValue", "")).upper()
    want = gen_cmv(params, c["hash_key"], c["hash_iv"])
    return bool(got) and got == want and str(params.get("MerchantID", "")) == str(c["merchant_id"])


# ---------- HTTP helpers ----------
def form_body(event):
    """ECPay callbacks are application/x-www-form-urlencoded (API Gateway may base64 them)."""
    raw = (event or {}).get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    return dict(urllib.parse.parse_qsl(raw, keep_blank_values=True))


def text(body, status=200):
    return {"statusCode": status, "headers": {"Content-Type": "text/plain; charset=utf-8"}, "body": body}


# ---------- time ----------
def now_utc():
    return datetime.now(timezone.utc)


def ts(dt):
    return dt.astimezone(timezone.utc).strftime(TS_FMT)


def parse_ts(s):
    return datetime.strptime(s, TS_FMT).replace(tzinfo=timezone.utc)


def add_period(dt, period_type="M", frequency=1):
    period_type = (period_type or "M").upper()
    frequency = int(frequency or 1)
    if period_type == "D":
        return dt + timedelta(days=frequency)
    months = 12 * frequency if period_type == "Y" else frequency
    k = dt.year * 12 + (dt.month - 1) + months
    y, m = k // 12, k % 12 + 1
    return dt.replace(year=y, month=m, day=min(dt.day, calendar.monthrange(y, m)[1]))


def date_tw(dt):
    return dt.astimezone(TW).strftime("%Y-%m-%d")


def safe_log(params):
    """Log callback fields without card data."""
    keep = ("MerchantTradeNo", "RtnCode", "RtnMsg", "TradeNo", "TradeAmt", "Amount", "PaymentDate", "ProcessDate",
            "PaymentType", "PeriodType", "Frequency", "ExecTimes", "TotalSuccessTimes", "SimulatePaid", "Gwsr",
            "CustomField2")
    return {k: params.get(k) for k in keep if k in params}
