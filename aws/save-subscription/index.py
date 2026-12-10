"""POST /subscribe — M2: new/unpaid subscriptions get an ECPay 定期定額 checkout (auto-submit HTML form);
paid (active) or cancelled-in-grace rows update their target price in place (JSON).
A cancelled-in-grace row sent with {"resubscribe": true} gets a NEW ECPay 定期定額 checkout (a cancelled ECPay
contract can't be resumed). The row stays `cancelled` (alerts continue) with the new order in `pending_trade_no`
until ecpay-return activates it; the new paid period then starts at the old current_period_end."""
import html, json, os, re, secrets, time
from decimal import Decimal
import boto3

import ecpay_common as ec

PLANS = {"tokyo": {"origin": "TPE", "destination": "TYO"}, "seoul": {"origin": "TPE", "destination": "SEL"},
         "london": {"origin": "TPE", "destination": "LON"}}
CITY = {"TPE": "台北", "TYO": "東京", "SEL": "首爾", "LON": "倫敦"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
API_BASE = os.environ.get("API_BASE", "https://fnldwopn73.execute-api.us-east-1.amazonaws.com").strip().rstrip("/")
SITE_URL = os.environ.get("SITE_URL", "https://pixel-perfect-match-one-delta.vercel.app").strip().rstrip("/")
# Monthly. To test renewals next day set env PERIOD_TYPE=D, EXEC_TIMES=2, then remove them.
PERIOD_TYPE = os.environ.get("PERIOD_TYPE", "M").strip()
EXEC_TIMES = os.environ.get("EXEC_TIMES", "999").strip()
ddb = boto3.resource("dynamodb").Table("subscriptions")


def resp(code, body):
    return {"statusCode": code, "headers": {"Content-Type": "application/json"}, "body": json.dumps(body)}


def _plain(v):
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    return v


def in_grace(row, now_s):
    return row.get("subscription_status") == "cancelled" and str(row.get("current_period_end", "")) >= now_s


def new_trade_no():
    # <= 20 alphanumerics, unique per checkout attempt
    return "FPN" + time.strftime("%y%m%d%H%M%S", time.gmtime()) + secrets.token_hex(3)[:5].upper()


def checkout_html(email, route, trade_no):
    cfg = ec.ecpay_cfg()
    amount = str(int(cfg["amount"]))
    o, d = route.split("-")
    params = {
        "MerchantID": str(cfg["merchant_id"]),
        "MerchantTradeNo": trade_no,
        "MerchantTradeDate": ec.now_utc().astimezone(ec.TW).strftime("%Y/%m/%d %H:%M:%S"),
        "PaymentType": "aio",
        "TotalAmount": amount,
        "TradeDesc": "Flight Price Notifier monthly plan",
        "ItemName": "機票降價通知月費 %s-%s %s" % (CITY.get(o, o), CITY.get(d, d), route),
        "ReturnURL": API_BASE + "/ecpay-return",
        "OrderResultURL": API_BASE + "/ecpay-result",
        "ClientBackURL": SITE_URL + "/app",
        "ChoosePayment": "Credit",
        "EncryptType": "1",
        "PeriodAmount": amount,
        "PeriodType": PERIOD_TYPE,
        "Frequency": "1",
        "ExecTimes": EXEC_TIMES,
        "PeriodReturnURL": API_BASE + "/ecpay-period",
        "CustomField1": email,
        "CustomField2": route,
    }
    params["CheckMacValue"] = ec.sign(params)
    inputs = "".join('<input type="hidden" name="%s" value="%s">' % (html.escape(k), html.escape(v))
                     for k, v in params.items())
    action = ec.base_url() + "/Cashier/AioCheckOut/V5"
    return ('<!DOCTYPE html><html><head><meta charset="utf-8"><title>前往綠界付款 / Redirecting to ECPay…</title></head>'
            '<body style="font-family:sans-serif;padding:40px;color:#0f172a"><p>正在前往綠界付款頁… / Redirecting to ECPay…</p>'
            '<form method="post" action="%s">%s<noscript><button type="submit">Continue</button></noscript></form>'
            '<script>document.forms[0].submit()</script></body></html>') % (action, inputs)


def handler(event, context):
    try:
        raw = event.get("body") if isinstance(event, dict) and "body" in event else event
        data = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except Exception:
        return resp(400, {"error": "invalid JSON body"})
    email = str(data.get("email", "")).strip().lower()
    plan_name = str(data.get("plan_name", "")).strip().lower()
    if not EMAIL_RE.match(email):
        return resp(400, {"error": "invalid email"})
    if plan_name not in PLANS:
        return resp(400, {"error": "plan_name must be tokyo, seoul or london"})
    try:
        target = Decimal(str(data.get("target_price")))
    except Exception:
        return resp(400, {"error": "target_price must be a number"})
    if not target.is_finite() or target <= 0 or target > 1000000:
        return resp(400, {"error": "target_price must be a positive TWD amount"})
    target = target.quantize(Decimal("1"))
    plan = PLANS[plan_name]
    route = plan["origin"] + "-" + plan["destination"]
    now = ec.ts(ec.now_utc())
    common = "plan_name=:p, origin=:o, destination=:d, target_price=:t, currency=:c, updated_at=:u, created_at=if_not_exists(created_at, :u)"
    vals = {":p": plan_name, ":o": plan["origin"], ":d": plan["destination"], ":t": target, ":c": "TWD", ":u": now}

    row = ddb.get_item(Key={"email": email, "route": route}).get("Item") or {}
    status = row.get("subscription_status")
    if data.get("resubscribe") is True and in_grace(row, now):
        # Keep `cancelled` + its period end so alerts never stop; only remember the new order.
        trade_no = new_trade_no()
        vals.update({":m": trade_no})
        ddb.update_item(Key={"email": email, "route": route},
                        UpdateExpression="SET " + common + ", pending_trade_no=:m",
                        ExpressionAttributeValues=vals)
        print("resubscribe checkout", route, trade_no, "grace until", row.get("current_period_end"))
        return {"statusCode": 200, "headers": {"Content-Type": "text/html; charset=utf-8"},
                "body": checkout_html(email, route, trade_no)}
    if status == "active" or in_grace(row, now):
        # Already paid: in-place target update, never knock a paid row back to pending_payment.
        new = ddb.update_item(Key={"email": email, "route": route}, UpdateExpression="SET " + common,
                              ExpressionAttributeValues=vals, ReturnValues="ALL_NEW")["Attributes"]
        print("target update", route, status, int(target))
        return resp(200, {"ok": True, "subscription": {k: _plain(v) for k, v in new.items()}})

    trade_no = new_trade_no()
    vals.update({":s": "pending_payment", ":m": trade_no})
    ddb.update_item(Key={"email": email, "route": route},
                    UpdateExpression="SET " + common + ", subscription_status=:s, merchant_trade_no=:m",
                    ExpressionAttributeValues=vals)
    print("checkout", route, trade_no, "prev status", status)
    return {"statusCode": 200, "headers": {"Content-Type": "text/html; charset=utf-8"},
            "body": checkout_html(email, route, trade_no)}
