"""POST /ecpay-period — ECPay PeriodReturnURL (2nd charge onward)."""
import json
import boto3
from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError

import ecpay_common as ec

ddb = boto3.resource("dynamodb").Table("subscriptions")
MAX_FAILS = 6  # ECPay auto-terminates the contract after 6 consecutive failed charges


def find_row(p):
    email, route = p.get("CustomField1", "").strip().lower(), p.get("CustomField2", "").strip()
    if email and route:
        row = ddb.get_item(Key={"email": email, "route": route}).get("Item")
        if row:
            return row
    mtn, kw, items = p.get("MerchantTradeNo"), {"FilterExpression": Attr("merchant_trade_no").eq(p.get("MerchantTradeNo"))}, []
    while True:
        page = ddb.scan(**kw)
        items += page.get("Items", [])
        if "LastEvaluatedKey" not in page:
            break
        kw["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    return items[0] if items else None


def handler(event, context):
    p = ec.form_body(event)
    if not ec.verify(p):
        print("CheckMacValueInvalid", ec.safe_log(p))
        return ec.text("0|CheckMacValueInvalid", 400)
    print("CMV verified", json.dumps(ec.safe_log(p), ensure_ascii=False))
    if p.get("SimulatePaid") == "1":
        print("SimulatePaid=1: acknowledged, no bookkeeping")
        return ec.text("1|OK")
    row = find_row(p)
    if not row:
        print("no subscription row for", p.get("MerchantTradeNo"))
        return ec.text("1|OK")
    if row.get("merchant_trade_no") and row.get("merchant_trade_no") != p.get("MerchantTradeNo"):
        print("callback for an old order", p.get("MerchantTradeNo"), "(row now on", row.get("merchant_trade_no"), ") - no-op")
        return ec.text("1|OK")
    key = {"email": row["email"], "route": row["route"]}
    now = ec.now_utc()
    if p.get("RtnCode") == "1":
        n = int(p.get("TotalSuccessTimes") or 0)
        base = now
        try:
            cpe = ec.parse_ts(str(row.get("current_period_end")))
            base = max(cpe, now)
        except Exception:
            pass
        end = ec.add_period(base, p.get("PeriodType") or "M", p.get("Frequency") or 1)
        # keep `cancelled` if the user already cancelled (grace); otherwise active
        status = "cancelled" if row.get("subscription_status") == "cancelled" else "active"
        try:
            ddb.update_item(
                Key=key,
                UpdateExpression="SET subscription_status=:s, current_period_end=:e, current_period_end_date=:ed, "
                                 "last_charged_at=:now, success_times=:n, failed_charges=:zero, updated_at=:now",
                ConditionExpression="attribute_not_exists(success_times) OR success_times < :n",
                ExpressionAttributeValues={":s": status, ":e": ec.ts(end), ":ed": ec.date_tw(end), ":now": ec.ts(now),
                                           ":n": n, ":zero": 0})
            print("renewal ok", key["route"], "TotalSuccessTimes", n, "->", status, "until", ec.ts(end))
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            print("duplicate renewal callback (TotalSuccessTimes", n, ") - no-op")
        return ec.text("1|OK")
    fails = int(row.get("failed_charges", 0)) + 1
    upd, vals = "SET failed_charges=:f, last_failed_at=:now, updated_at=:now", {":f": fails, ":now": ec.ts(now)}
    if fails >= MAX_FAILS:
        upd += ", subscription_status=:x"
        vals[":x"] = "expired"
    ddb.update_item(Key=key, UpdateExpression=upd, ExpressionAttributeValues=vals)
    print("renewal FAILED", key["route"], "consecutive fails", fails, "-> expired" if fails >= MAX_FAILS else "(ECPay will retry)")
    return ec.text("1|OK")
