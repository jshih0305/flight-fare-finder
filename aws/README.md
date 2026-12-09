# AWS backend (M1 — flight price checker)

Each folder is the single-file `index.py` deployed as a Lambda (`index.handler`, python3.12, role `flight-lambda-role`, us-east-1).
The deployed function is the source of truth; these copies are kept for reference and redeploys.

| Folder | Lambda | Trigger |
|---|---|---|
| `save-subscription` | `flight-save-subscription` | `POST /subscribe` on HTTP API `flight-api` |
| `list-subscriptions` | `flight-list-subscriptions` | `GET /subscriptions?email=` on `flight-api` |
| `list-fares` | `flight-list-fares` | `GET /fares` on `flight-api` (latest cheapest fare per route, for the dashboard) |
| `parser-wrapper` | `flight-parser-wrapper` | EventBridge rule `flight-price-check`, `rate(30 minutes)` |
| `parser` | `flight-parser` | async invoke from the wrapper, one route per call |
| `fare-notification` | `flight-fare-notification` | SQS `flight-fare-queue` (batch size 1) |

Data: DynamoDB `subscriptions` (PK `email`, SK `route`), `notification_history` (PK `pk` = `email#route`, SK `sent_at`) and `route_fares` (PK `route`; the parser overwrites each route's latest cheapest fare on every 30-minute check).
Routes config: `s3://flight-config-<account>/flight-routes.json`. Secrets: `flight/travelpayouts`, `flight/resend` in Secrets Manager.
No payment guard in M1: every subscription row is eligible for alerts.

Routes (`flight-routes.json`): `tokyo` TPE-TYO, `seoul` TPE-SEL, `london` TPE-LON. To add a route, update the S3 config, `PLANS` in `save-subscription`, `CITY` in `fare-notification`, and `PLANS` in `src/lib/flight-api.ts`.
The parser checks next month first and falls back up to `FALLBACK_MONTHS` (default 2) later months when Travelpayouts has no cached fares (common for long-haul routes like London).
