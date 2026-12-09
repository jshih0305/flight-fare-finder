import json
from decimal import Decimal
import boto3

fares = boto3.resource("dynamodb").Table("route_fares")


def _plain(v):
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    return v


def handler(event, context):
    # Public, read-only: latest cheapest fare per route, written by flight-parser every 30 min.
    items, kw = [], {}
    while True:
        page = fares.scan(**kw)
        items += page.get("Items", [])
        if "LastEvaluatedKey" not in page:
            break
        kw["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    rows = [{k: _plain(v) for k, v in it.items()} for it in items]
    return {"statusCode": 200,
            "headers": {"Content-Type": "application/json", "Cache-Control": "max-age=60"},
            "body": json.dumps({"fares": rows})}
