"""POST /ecpay-return — ECPay ReturnURL (first 定期定額 charge). Source of truth for `active`."""
import json
import boto3
from botocore.exceptions import ClientError

import ecpay_common as ec

ddb = boto3.resource("dynamodb").Table("subscriptions")
sqs = boto3.client("sqs")
_q = None


def status_queue():
    global _q
    if _q is None:
        _q = sqs.get_queue_url(QueueName="flight-status-queue")["QueueUrl"]
    return _q


def handler(event, context):
    p = ec.form_body(event)
    if not ec.verify(p):
        print("CheckMacValueInvalid", ec.safe_log(p))
        return ec.text("0|CheckMacValueInvalid", 400)
    print("CMV verified", json.dumps(ec.safe_log(p), ensure_ascii=False))
    if p.get("SimulatePaid") == "1":
        print("SimulatePaid=1: acknowledged, not activating")
        return ec.text("1|OK")
    if p.get("RtnCode") != "1":
        print("first authorization failed; row stays pending_payment")
        return ec.text("1|OK")
    email, route, mtn = p.get("CustomField1", "").strip().lower(), p.get("CustomField2", "").strip(), p.get("MerchantTradeNo", "")
    if not email or not route:
        print("missing CustomField1/2")
        return ec.text("1|OK")
    now = ec.now_utc()
    row = ddb.get_item(Key={"email": email, "route": route}).get("Item") or {}
    if row.get("subscription_status") == "cancelled" and row.get("merchant_trade_no") == mtn:
        print("late callback for the cancelled order", mtn, "- no-op")
        return ec.text("1|OK")
    # Resubscribe during grace: the new paid period starts where the old one ends, so no day is paid twice.
    base, resub = now, False
    try:
        cpe = ec.parse_ts(str(row.get("current_period_end")))
        if cpe > now:
            base, resub = cpe, True
    except Exception:
        pass
    end = ec.add_period(base, p.get("PeriodType") or "M", p.get("Frequency") or 1)
    try:
        ddb.update_item(
            Key={"email": email, "route": route},
            UpdateExpression="SET subscription_status=:a, merchant_trade_no=:m, current_period_end=:e, "
                             "current_period_end_date=:ed, activated_at=:n, last_charged_at=:n, success_times=:one, "
                             "failed_charges=:zero, updated_at=:n REMOVE pending_trade_no",
            ConditionExpression="attribute_exists(email) AND NOT (subscription_status = :a AND merchant_trade_no = :m)",
            ExpressionAttributeValues={":a": "active", ":m": mtn, ":e": ec.ts(end), ":ed": ec.date_tw(end),
                                       ":n": ec.ts(now), ":one": 1, ":zero": 0})
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            print("already active for", mtn, "or row missing - no-op")
            return ec.text("1|OK")
        raise
    print("UpdateItem -> active", route, mtn, "until", ec.ts(end), "(resubscribe, stacked on old period end)" if resub else "")
    sqs.send_message(QueueUrl=status_queue(), MessageBody=json.dumps(
        {"event_type": "welcome", "email": email, "route": route, "merchant_trade_no": mtn,
         "current_period_end_date": ec.date_tw(end), "resubscribe": resub}))
    return ec.text("1|OK")
