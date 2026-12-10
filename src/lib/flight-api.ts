/**
 * Flight Price Notifier backend (AWS API Gateway → Lambda → DynamoDB).
 * The browser holds no AWS credentials; it only calls this public HTTP API.
 */
export const FLIGHT_API_URL: string =
  (import.meta.env["VITE_FLIGHT_API_URL"] as string | undefined) ??
  "https://fnldwopn73.execute-api.us-east-1.amazonaws.com";

export type PlanName = "tokyo" | "seoul" | "london";

export interface Plan {
  name: PlanName;
  label: string;
  labelEn: string;
  origin: string;
  destination: string;
  route: string;
  /** Fallback cheapest fare, shown until the live fare from GET /fares loads. */
  hintTwd: number;
}

export const PLANS: Plan[] = [
  {
    name: "tokyo",
    label: "台北 ✈ 東京",
    labelEn: "Taipei → Tokyo",
    origin: "TPE",
    destination: "TYO",
    route: "TPE-TYO",
    hintTwd: 8027,
  },
  {
    name: "seoul",
    label: "台北 ✈ 首爾",
    labelEn: "Taipei → Seoul",
    origin: "TPE",
    destination: "SEL",
    route: "TPE-SEL",
    hintTwd: 7150,
  },
  {
    name: "london",
    label: "台北 ✈ 倫敦",
    labelEn: "Taipei → London",
    origin: "TPE",
    destination: "LON",
    route: "TPE-LON",
    hintTwd: 31072,
  },
];

/** Monthly ECPay subscription price per route (display only; the backend reads it from the flight/ecpay secret). */
export const MONTHLY_PRICE_TWD = 300;

/** Set by the ECPay callbacks / cancel Lambda. Rows from before M2 have no status (treated as unpaid). */
export type SubscriptionStatus = "pending_payment" | "active" | "cancelled" | "expired";

export interface Subscription {
  email: string;
  route: string;
  plan_name: PlanName;
  origin: string;
  destination: string;
  target_price: number;
  currency: "TWD";
  subscription_status?: SubscriptionStatus;
  /** Paid-through time (UTC ISO). Cancelled rows keep alerting until then. */
  current_period_end?: string;
  current_period_end_date?: string;
  created_at?: string;
  updated_at?: string;
}

/** Effective status for the UI: legacy rows without a status need payment. */
export function statusOf(sub?: Subscription): SubscriptionStatus | "none" {
  if (!sub) return "none";
  return sub.subscription_status ?? "pending_payment";
}

async function parse<T>(res: Response): Promise<T> {
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const message = (data as { error?: string }).error ?? `Request failed (${res.status})`;
    throw new Error(message);
  }
  return data as T;
}

/** Latest cheapest fare per route, refreshed by the 30-minute price check. */
export interface RouteFare {
  route: string;
  price_twd: number;
  price_usd?: number;
  month?: string;
  airline?: string;
  checked_at?: string;
}

export async function listFares(): Promise<RouteFare[]> {
  const res = await fetch(`${FLIGHT_API_URL}/fares`);
  const data = await parse<{ fares: RouteFare[] }>(res);
  return data.fares ?? [];
}

export async function listSubscriptions(email: string): Promise<Subscription[]> {
  const res = await fetch(`${FLIGHT_API_URL}/subscriptions?email=${encodeURIComponent(email)}`);
  const data = await parse<{ subscriptions: Subscription[] }>(res);
  return data.subscriptions ?? [];
}

export type SaveResult =
  { kind: "checkout"; html: string } | { kind: "saved"; subscription: Subscription };

/**
 * POST /subscribe. Unpaid rows get an ECPay checkout page (text/html auto-submit form);
 * paid or cancelled-in-grace rows are updated in place (application/json).
 */
export async function saveSubscription(input: {
  email: string;
  plan_name: PlanName;
  target_price: number;
  /** Cancelled-but-still-valid plan: start a new ECPay contract; the paid period continues from the old end date. */
  resubscribe?: boolean;
}): Promise<SaveResult> {
  const res = await fetch(`${FLIGHT_API_URL}/subscribe`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(input),
  });
  if (res.ok && (res.headers.get("content-type") ?? "").includes("text/html")) {
    return { kind: "checkout", html: await res.text() };
  }
  const data = await parse<{ subscription: Subscription }>(res);
  return { kind: "saved", subscription: data.subscription };
}

/** Hand the browser to ECPay's cashier (the returned form auto-submits). */
export function openCheckout(html: string) {
  document.open();
  document.write(html);
  document.close();
}

/** POST /cancel: stops renewals; alerts continue until current_period_end. */
export async function cancelSubscription(input: {
  email: string;
  route: string;
}): Promise<Subscription> {
  const res = await fetch(`${FLIGHT_API_URL}/cancel`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(input),
  });
  const data = await parse<{ subscription: Subscription }>(res);
  return data.subscription;
}
