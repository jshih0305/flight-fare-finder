import json, os, time, urllib.request, urllib.parse, urllib.error
from decimal import Decimal
import boto3
from boto3.dynamodb.conditions import Attr

UA = "Mozilla/5.0 (compatible; flight-notifier/1.0)"
_sm = boto3.client("secretsmanager")
_sqs = boto3.client("sqs")
_ddb = boto3.resource("dynamodb").Table("subscriptions")
_fares = boto3.resource("dynamodb").Table("route_fares")
_token = None
_qurl = None


def token():
    global _token
    if _token is None:
        s = _sm.get_secret_value(SecretId="flight/travelpayouts")["SecretString"]
        try:
            _token = json.loads(s)["token"]
        except Exception:
            _token = s.strip()
    return _token


def qurl():
    global _qurl
    if _qurl is None:
        _qurl = _sqs.get_queue_url(QueueName="flight-fare-queue")["QueueUrl"]
    return _qurl


def month_ahead(n):
    t = time.gmtime()
    k = t.tm_year * 12 + (t.tm_mon - 1) + n
    return "%04d-%02d" % (k // 12, k % 12 + 1)


def next_month():
    return month_ahead(1)


# Long-haul routes (e.g. TPE-LON) often have no cached fares for next month,
# so fall back to the following months before giving up.
FALLBACK_MONTHS = int(os.environ.get("FALLBACK_MONTHS", "2"))


def fetch_cheapest(origin, destination, month, tok, currency):
    q = urllib.parse.urlencode({"origin": origin, "destination": destination, "depart_date": month,
                                "currency": currency, "token": tok})
    req = urllib.request.Request("https://api.travelpayouts.com/v1/prices/cheap?" + q,
                                 headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            body = json.loads(r.read())
    except urllib.error.HTTPError as e:
        print("travelpayouts HTTP", e.code, "for", origin, destination, currency)
        return None
    except Exception as e:
        print("travelpayouts error", repr(e), "for", origin, destination, currency)
        return None
    if not body.get("success") or not body.get("data"):
        return None
    offers = body["data"].get(destination, {})
    if not offers:
        return None
    best = min(offers.values(), key=lambda o: o["price"])
    return {"price": best["price"], "currency": currency.upper(), "airline": best.get("airline"),
            "depart_date": best.get("departure_at"), "return_date": best.get("return_at")}


def save_latest_fare(route, month, tw, us):
    """Keep the latest cheapest fare per route so the dashboard can show it. Never blocks alerts."""
    item = {"route": route, "month": month, "price_twd": Decimal(str(tw["price"])),
            "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    for k in ("airline", "depart_date", "return_date"):
        if tw.get(k):
            item[k] = tw[k]
    if us:
        item["price_usd"] = Decimal(str(us["price"]))
    try:
        _fares.put_item(Item=item)
    except Exception as e:
        print("route_fares write failed", repr(e))


def handler(event, context):
    origin, destination = event["origin"], event["destination"]
    route = event.get("route") or origin + "-" + destination
    tok = token()
    months = [event["month"]] if event.get("month") else [month_ahead(i) for i in range(1, 2 + FALLBACK_MONTHS)]
    tw = None
    for month in months:
        tw = fetch_cheapest(origin, destination, month, tok, "twd")
        if tw:
            break
    if not tw:
        print("no TWD fare for", route, month, "(empty/429) - skipping")
        return {"ok": True, "route": route, "matched": 0}
    us = fetch_cheapest(origin, destination, month, tok, "usd")
    print(route, month, "cheapest", tw["price"], "TWD", tw["airline"], "| USD", us["price"] if us else None)
    save_latest_fare(route, month, tw, us)

    items, kw = [], {"FilterExpression": Attr("route").eq(route)}
    while True:
        page = _ddb.scan(**kw)
        items += page.get("Items", [])
        if "LastEvaluatedKey" not in page:
            break
        kw["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    # M2 paywall gate (grace-aware): serve `active`, and `cancelled` until current_period_end;
    # lazily retire grace-lapsed cancelled rows to `expired`. pending_payment / expired / legacy rows are skipped.
    now_s = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    matched, served = 0, 0
    for it in items:
        st, cpe = it.get("subscription_status"), str(it.get("current_period_end") or "")
        if st == "cancelled" and cpe < now_s:
            try:
                _ddb.update_item(Key={"email": it["email"], "route": route},
                                 UpdateExpression="SET subscription_status=:x, expired_at=:n, updated_at=:n",
                                 ConditionExpression="subscription_status = :c",
                                 ExpressionAttributeValues={":x": "expired", ":n": now_s, ":c": "cancelled"})
            except Exception as e:
                print("expire failed", repr(e))
            print("gate: cancelled grace ended", cpe, "-> expired")
            continue
        if not (st == "active" or (st == "cancelled" and cpe >= now_s)):
            print("gate: skip status", st)
            continue
        served += 1
        tp = it.get("target_price")
        if tp is None or Decimal(tp) < Decimal(str(tw["price"])):
            continue
        body = {"email": it["email"], "route": route, "plan_name": it.get("plan_name"), "target_price": int(tp),
                "cheapest": {"price": tw["price"], "currency": "TWD", "airline": tw["airline"],
                             "depart_date": tw["depart_date"], "return_date": tw["return_date"]}}
        if us:
            body["cheapest_usd"] = {"price": us["price"], "currency": "USD", "airline": us["airline"],
                                    "depart_date": us["depart_date"], "return_date": us["return_date"]}
        _sqs.send_message(QueueUrl=qurl(), MessageBody=json.dumps(body))
        print("gate: enqueue", st, "target", int(tp))
        matched += 1
    print(route, "subscribers", len(items), "paid", served, "matched", matched)
    return {"ok": True, "route": route, "cheapest_twd": tw["price"], "subscribers": len(items), "paid": served,
            "matched": matched}
