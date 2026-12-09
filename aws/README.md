# AWS backend (M1 flight price checker + M2 ECPay subscription)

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
| `ecpay-return` | `flight-ecpay-return` | `POST /ecpay-return` (ECPay ReturnURL, first charge → `active`) |
| `ecpay-period` | `flight-ecpay-period` | `POST /ecpay-period` (ECPay PeriodReturnURL, monthly renewals) |
| `ecpay-result` | `flight-ecpay-result` | `ANY /ecpay-result` (OrderResultURL browser POST → 302 to `/app?purchase=…`) |
| `cancel-subscription` | `flight-cancel-subscription` | `POST /cancel` (ECPay CreditCardPeriodAction Cancel → `cancelled`, grace until `current_period_end`) |
| `status-notification` | `flight-status-notification` | SQS `flight-status-queue` (batch size 1); one consumer for `welcome` / `cancel` emails |

`shared/ecpay_common.py` (CheckMacValue + helpers, stdlib only) is zipped next to `index.py` for save-subscription, ecpay-return, ecpay-period and cancel-subscription.

Data: DynamoDB `subscriptions` (PK `email`, SK `route`), `notification_history` (PK `pk` = `email#route`, SK `sent_at`) and `route_fares` (PK `route`; the parser overwrites each route's latest cheapest fare on every 30-minute check).
Routes config: `s3://flight-config-<account>/flight-routes.json`. Secrets: `flight/travelpayouts`, `flight/resend` in Secrets Manager.
Secrets: `flight/ecpay` (merchant_id, hash_key, hash_iv, env `stage`|`prod`, amount = monthly TWD price).

M2 paywall: `subscription_status` lifecycle `pending_payment → active → cancelled (grace) → expired`. `/subscribe` writes `pending_payment` and returns an ECPay 定期定額 auto-submit form (text/html) unless the row is already paid, in which case it updates the target in place (JSON). The parser only alerts `active` rows and `cancelled` rows whose `current_period_end` (UTC `%Y-%m-%dT%H:%M:%SZ`) has not passed, and flips lapsed `cancelled` rows to `expired`. Rows from before M2 have no status and are treated as unpaid.
To test renewals next day, set env `PERIOD_TYPE=D`, `EXEC_TIMES=2` on `flight-save-subscription`, pay once, then remove them.

Routes (`flight-routes.json`): `tokyo` TPE-TYO, `seoul` TPE-SEL, `london` TPE-LON. To add a route, update the S3 config, `PLANS` in `save-subscription`, `CITY` in `fare-notification`, and `PLANS` in `src/lib/flight-api.ts`.
The parser checks next month first and falls back up to `FALLBACK_MONTHS` (default 2) later months when Travelpayouts has no cached fares (common for long-haul routes like London).
