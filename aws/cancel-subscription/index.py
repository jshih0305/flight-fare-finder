"""POST /cancel — stop ECPay renewals (CreditCardPeriodAction Action=Cancel); user keeps service until
current_period_end (status `cancelled`, the parser expires it later)."""
import json, time, urllib.error, urllib.parse, urllib.request
from decimal import Decimal
import boto3
from botocore.exceptions import ClientError

import ecpay_common as ec

UA = "Mozilla/5.0 (compatible; flight-notifier/1.0)"
ddb = boto3.resource("dynamodb").Table("subscriptions")
sqs = boto3.client("sqs")


def resp(code, body):
    return {"statusCode": code, "headers": {"Content-Type": "application/json"}, "body": json.dumps(body)}


def _plain(v):
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    return v


def ecpay_cancel(mtn):
    cfg = ec.ecpay_cfg()
    params = {"MerchantID": str(cfg["merchant_id"]), "MerchantTradeNo": mtn, "Action": "Cancel",
              "TimeStamp": str(int(time.time()))}
    params["CheckMacValue"] = ec.sign(params)
    req = urllib.request.Request(ec.base_url() + "/Cashier/CreditCardPeriodAction",
                                 data=urllib.parse.urlencode(params).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            body = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = "HTTP %s %s" % (e.code, (e.read() or b"")[:200].decode("utf-8", "replace"))
    except Exception as e:
        body = "error " + repr(e)
    res = dict(urllib.parse.parse_qsl(body, keep_blank_values=True))
    print("CreditCardPeriodAction", mtn, "RtnCode", res.get("RtnCode"), "RtnMsg", res.get("RtnMsg") or body[:200])
    return res


def handler(event, context):
    # NOTE: trusts a client-supplied email (course scope, same as /subscribe). Production would verify the Supabase JWT.
    try:
        raw = event.get("body") if isinstance(event, dict) and "body" in event else event
        data = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except Exception:
        return resp(400, {"error": "invalid JSON body"})
    email, route = str(data.get("email", "")).strip().lower(), str(data.get("route", "")).strip().upper()
    if not email or not route:
        return resp(400, {"error": "email and route required"})
    key = {"email": email, "route": route}
    row = ddb.get_item(Key=key).get("Item")
    if not row:
        return resp(404, {"error": "subscription not found"})
    status = row.get("subscription_status")
    if status == "cancelled":
        return resp(200, {"ok": True, "subscription": {k: _plain(v) for k, v in row.items()}})
    if status != "active":
        return resp(409, {"error": "only an active subscription can be cancelled (status: %s)" % status})

    ecpay_cancel(row.get("merchant_trade_no", ""))  # log result; cancel locally regardless (e.g. 90100150 on stage)
    now = ec.now_utc()
    cpe = row.get("current_period_end")
    if not cpe:  # migration fallback: activated before period tracking
        end = ec.add_period(now, "M", 1)
        cpe, cpe_date = ec.ts(end), ec.date_tw(end)
    else:
        cpe_date = row.get("current_period_end_date") or ec.date_tw(ec.parse_ts(cpe))
    try:
        new = ddb.update_item(
            Key=key,
            UpdateExpression="SET subscription_status=:c, cancelled_at=:n, current_period_end=:e, current_period_end_date=:ed, updated_at=:n",
            ConditionExpression="subscription_status = :a",
            ExpressionAttributeValues={":c": "cancelled", ":a": "active", ":n": ec.ts(now), ":e": cpe, ":ed": cpe_date},
            ReturnValues="ALL_NEW")["Attributes"]
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return resp(409, {"error": "subscription changed, reload and retry"})
        raise
    print("cancelled", route, row.get("merchant_trade_no"), "service until", cpe)
    q = sqs.get_queue_url(QueueName="flight-status-queue")["QueueUrl"]
    sqs.send_message(QueueUrl=q, MessageBody=json.dumps(
        {"event_type": "cancel", "email": email, "route": route, "merchant_trade_no": row.get("merchant_trade_no"),
         "cancelled_at": ec.ts(now), "current_period_end_date": cpe_date}))
    return resp(200, {"ok": True, "subscription": {k: _plain(v) for k, v in new.items()}})
