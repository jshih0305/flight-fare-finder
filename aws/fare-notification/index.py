import json, os, time, html, urllib.request, urllib.error
from decimal import Decimal
import boto3
from boto3.dynamodb.conditions import Key

UA = "Mozilla/5.0 (compatible; flight-notifier/1.0)"
CITY = {"TPE": "台北", "TYO": "東京", "SEL": "首爾", "LON": "倫敦"}
FLOOR_H = float(os.environ.get("NOTIFY_FLOOR_HOURS", "24"))
REALERT_PCT = float(os.environ.get("REALERT_PCT", "20"))
REALERT_ABS = float(os.environ.get("REALERT_ABS_TWD", "2000"))

_sm = boto3.client("secretsmanager")
_hist = boto3.resource("dynamodb").Table("notification_history")
_resend = None


class Transient(Exception):
    pass


def resend_cfg():
    global _resend
    if _resend is None:
        _resend = json.loads(_sm.get_secret_value(SecretId="flight/resend")["SecretString"])
    return _resend


def marker():
    try:
        return json.loads(_sm.get_secret_value(SecretId="flight/travelpayouts")["SecretString"]).get("marker")
    except Exception:
        return None


# ---------- renderer (inline; no email_render.py) ----------
def _cities(route):
    o, d = route.split("-")
    return CITY.get(o, o), CITY.get(d, d), o, d


def _ddmm(iso):
    # "2026-07-12T01:25:00+08:00" -> "1207"
    return iso[8:10] + iso[5:7] if iso and len(iso) >= 10 else ""


def _date(iso):
    return iso[:10] if iso else "-"


def booking_url(fare, marker=None):
    o, d = fare["route"].split("-")
    path = o + _ddmm(fare.get("depart_date")) + d + _ddmm(fare.get("return_date")) + "1"
    url = "https://www.aviasales.com/search/" + path + "?currency=twd"
    if marker:
        url += "&marker=" + str(marker)
    return url


def subject(fare):
    oc, dc, _, _ = _cities(fare["route"])
    return "✈️ %s → %s 降價通知！NT$%s 已達標" % (oc, dc, format(int(fare["price"]), ","))


def render_text(fare, target_price, marker=None, usd_price=None):
    oc, dc, o, d = _cities(fare["route"])
    lines = ["%s (%s) → %s (%s) 機票降價了！" % (oc, o, dc, d), "",
             "目前最低價：NT$%s" % format(int(fare["price"]), ",")]
    if usd_price is not None:
        lines.append("（約 US$%s）" % format(int(usd_price), ","))
    lines += ["你的目標價：NT$%s" % format(int(target_price), ","),
              "航空公司：%s" % (fare.get("airline") or "-"),
              "去程：%s　回程：%s" % (_date(fare.get("depart_date")), _date(fare.get("return_date"))), "",
              "立即訂購：" + booking_url(fare, marker), "",
              "票價隨時變動，以訂購頁面為準。— Flight Price Notifier"]
    return "\n".join(lines)


def render_html(fare, target_price, marker=None, usd_price=None):
    oc, dc, o, d = _cities(fare["route"])
    e = html.escape
    usd = ("<p style=\"margin:4px 0 0;color:#64748b;font-size:15px\">約 US$%s</p>" % format(int(usd_price), ",")) if usd_price is not None else ""
    return (
        "<div style=\"font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;max-width:520px;margin:0 auto;padding:24px;color:#0f172a\">"
        "<p style=\"margin:0;color:#0369a1;font-size:14px;font-weight:600\">%s (%s) → %s (%s)</p>"
        "<h1 style=\"margin:8px 0 0;font-size:30px\">NT$%s</h1>%s"
        "<p style=\"margin:16px 0 0;font-size:15px\">已達到你的目標價 NT$%s。</p>"
        "<p style=\"margin:8px 0 0;font-size:14px;color:#475569\">航空公司：%s<br>去程：%s　回程：%s</p>"
        "<p style=\"margin:24px 0\"><a href=\"%s\" style=\"background:#0284c7;color:#ffffff;text-decoration:none;padding:12px 22px;border-radius:8px;font-weight:600;display:inline-block\">立即訂購</a></p>"
        "<p style=\"margin:0;font-size:12px;color:#94a3b8\">票價隨時變動，以訂購頁面為準。— Flight Price Notifier</p></div>"
    ) % (e(oc), e(o), e(dc), e(d), format(int(fare["price"]), ","), usd, format(int(target_price), ","),
         e(str(fare.get("airline") or "-")), e(_date(fare.get("depart_date"))), e(_date(fare.get("return_date"))),
         e(booking_url(fare, marker)))


# ---------- dedup ----------
def should_send(pk, new_price):
    rows = _hist.query(KeyConditionExpression=Key("pk").eq(pk), ScanIndexForward=False, Limit=1).get("Items", [])
    if not rows:
        return True, "first alert"
    last = rows[0]
    try:
        last_t = time.mktime(time.strptime(last["sent_at"][:19], "%Y-%m-%dT%H:%M:%S"))
        age_h = (time.mktime(time.gmtime()) - last_t) / 3600.0
    except Exception:
        return True, "unparseable last sent_at"
    if age_h >= FLOOR_H:
        return True, "floor passed (%.1fh)" % age_h
    last_p = float(last.get("price", 0))
    if new_price <= last_p * (1 - REALERT_PCT / 100.0) or (last_p - new_price) >= REALERT_ABS:
        return True, "big drop %s -> %s" % (last_p, new_price)
    return False, "last %s at %s (%.1fh ago)" % (last_p, last["sent_at"], age_h)


# ---------- send ----------
def send_email(cfg, to, subj, html_body, text_body):
    body = {"from": cfg.get("from") or "onboarding@resend.dev", "to": [to], "subject": subj, "html": html_body, "text": text_body}
    req = urllib.request.Request("https://api.resend.com/emails", data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + cfg["api_key"], "Content-Type": "application/json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, (e.read() or b"")[:300].decode("utf-8", "replace")
    except Exception as e:
        raise Transient(repr(e))


def process(msg):
    email, route = msg["email"], msg["route"]
    tw = msg["cheapest"]
    price = float(tw["price"])
    pk = email + "#" + route
    ok, why = should_send(pk, price)
    if not ok:
        print("skipped (deduped)", route, price, why)
        return
    fare = dict(tw, route=route)
    usd = msg.get("cheapest_usd", {}).get("price") if msg.get("cheapest_usd") else None
    mk = marker()
    status, resp = send_email(resend_cfg(), email, subject(fare),
                              render_html(fare, msg["target_price"], marker=mk, usd_price=usd),
                              render_text(fare, msg["target_price"], marker=mk, usd_price=usd))
    if 200 <= status < 300:
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        _hist.put_item(Item={"pk": pk, "sent_at": now, "email": email, "route": route,
                             "price": Decimal(str(tw["price"])), "currency": "TWD"})
        print("sent", route, price, "reason:", why, "resend id:", resp.get("id") if isinstance(resp, dict) else resp)
        return
    if status == 429 or status >= 500:
        raise Transient("resend %s %s" % (status, resp))
    print("dropped (permanent resend error)", status, resp, route)


def handler(event, context):
    for rec in event.get("Records", []):
        process(json.loads(rec["body"]))
    return {"ok": True}
