"""ANY /ecpay-result — ECPay OrderResultURL is a browser POST; a static SPA would 405, so 302 to the app.
UX only: never activates anything (ReturnURL does that)."""
import base64, os, urllib.parse

SITE_URL = os.environ.get("SITE_URL", "https://pixel-perfect-match-one-delta.vercel.app").strip().rstrip("/")


def handler(event, context):
    raw = (event or {}).get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8", "replace")
    p = dict(urllib.parse.parse_qsl(raw, keep_blank_values=True))
    ok = p.get("RtnCode", "1") == "1"
    print("OrderResultURL", p.get("MerchantTradeNo"), p.get("RtnCode"), p.get("RtnMsg"))
    return {"statusCode": 302, "headers": {"Location": SITE_URL + "/app?purchase=" + ("success" if ok else "failed")}, "body": ""}
