import json, re, time
from decimal import Decimal
import boto3

PLANS = {"tokyo": {"origin": "TPE", "destination": "TYO"}, "seoul": {"origin": "TPE", "destination": "SEL"},
         "london": {"origin": "TPE", "destination": "LON"}}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ddb = boto3.resource("dynamodb").Table("subscriptions")


def resp(code, body):
    return {"statusCode": code, "headers": {"Content-Type": "application/json"}, "body": json.dumps(body)}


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
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    ddb.update_item(
        Key={"email": email, "route": route},
        UpdateExpression="SET plan_name=:p, origin=:o, destination=:d, target_price=:t, currency=:c, updated_at=:u, created_at=if_not_exists(created_at, :u)",
        ExpressionAttributeValues={":p": plan_name, ":o": plan["origin"], ":d": plan["destination"],
                                   ":t": target, ":c": "TWD", ":u": now})
    return resp(200, {"ok": True, "subscription": {"email": email, "route": route, "plan_name": plan_name,
                                                   "origin": plan["origin"], "destination": plan["destination"],
                                                   "target_price": int(target), "currency": "TWD", "updated_at": now}})
