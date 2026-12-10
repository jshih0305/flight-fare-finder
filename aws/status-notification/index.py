"""SQS flight-status-queue consumer — ONE Lambda for subscription status emails, routed by event_type
("welcome" | "cancel"). Guarded so each event emails once even if SQS redelivers."""
import html, json, time, urllib.error, urllib.request
import boto3
from botocore.exceptions import ClientError

UA = "Mozilla/5.0 (compatible; flight-notifier/1.0)"
CITY = {"TPE": "台北", "TYO": "東京", "SEL": "首爾", "LON": "倫敦"}
SITE_URL = "https://pixel-perfect-match-one-delta.vercel.app"
_sm = boto3.client("secretsmanager")
_ddb = boto3.resource("dynamodb").Table("subscriptions")
_resend = None
_amount = None


class Transient(Exception):
    pass


def resend_cfg():
    global _resend
    if _resend is None:
        _resend = json.loads(_sm.get_secret_value(SecretId="flight/resend")["SecretString"])
    return _resend


def amount():
    global _amount
    if _amount is None:
        try:
            _amount = int(json.loads(_sm.get_secret_value(SecretId="flight/ecpay")["SecretString"])["amount"])
        except Exception:
            _amount = 300
    return _amount


def route_name(route):
    o, d = route.split("-")
    return "%s → %s" % (CITY.get(o, o), CITY.get(d, d))


def render(msg):
    rn, end = route_name(msg["route"]), msg.get("current_period_end_date") or "-"
    e = html.escape
    if msg["event_type"] == "welcome":
        subj = "🎉 訂閱成功：%s 機票降價通知" % rn
        lines = ["感謝訂閱 Flight Price Notifier！", "",
                 "航線：%s (%s)" % (rn, msg["route"]), "月費：NT$%s（每月自動扣款）" % format(amount(), ","),
                 "本期有效至：%s" % end] + (["（重新訂閱：新的一期接在原到期日之後開始，不會重複收費）"]
                                            if msg.get("resubscribe") else []) + ["", "票價達到你的目標價時，我們會寄 email 通知你。",
                 "管理訂閱：" + SITE_URL + "/app"]
    else:
        subj = "已取消訂閱：%s 機票降價通知" % rn
        lines = ["你的訂閱已取消，之後不會再自動扣款。", "",
                 "航線：%s (%s)" % (rn, msg["route"]),
                 "在 %s 之前，你仍會收到降價通知。" % end, "", "想再訂閱，隨時回來：" + SITE_URL + "/app"]
    text = "\n".join(lines + ["", "— Flight Price Notifier"])
    body = "".join("<p style=\"margin:0 0 8px\">%s</p>" % e(l) if l else "<br>" for l in lines)
    html_body = ("<div style=\"font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;max-width:520px;margin:0 auto;"
                 "padding:24px;color:#0f172a;font-size:15px\"><h2 style=\"margin:0 0 16px;color:#0369a1\">%s</h2>%s"
                 "<p style=\"margin:24px 0 0;font-size:12px;color:#94a3b8\">— Flight Price Notifier</p></div>") % (e(subj), body)
    return subj, html_body, text


def send_email(to, subj, html_body, text_body):
    cfg = resend_cfg()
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
    et = msg.get("event_type")
    if et not in ("welcome", "cancel"):
        print("unknown event_type", et)
        return
    key = {"email": msg["email"], "route": msg["route"]}
    marker_attr = "welcome_sent_for" if et == "welcome" else "cancel_sent_for"
    marker = msg.get("merchant_trade_no") if et == "welcome" else msg.get("cancelled_at")
    row = _ddb.get_item(Key=key).get("Item") or {}
    if marker and row.get(marker_attr) == marker:
        print("already sent", et, msg["route"], marker)
        return
    subj, h, t = render(msg)
    status, resp = send_email(msg["email"], subj, h, t)
    if 200 <= status < 300:
        if marker:
            _ddb.update_item(Key=key, UpdateExpression="SET #m=:v", ExpressionAttributeNames={"#m": marker_attr},
                             ExpressionAttributeValues={":v": marker})
        print("sent", et, msg["route"], "resend id:", resp.get("id") if isinstance(resp, dict) else resp)
        return
    if status == 429 or status >= 500:
        raise Transient("resend %s %s" % (status, resp))
    print("dropped (permanent resend error)", et, status, resp)


def handler(event, context):
    for rec in event.get("Records", []):
        process(json.loads(rec["body"]))
    return {"ok": True}
