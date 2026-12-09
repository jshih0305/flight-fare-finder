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

export interface Subscription {
  email: string;
  route: string;
  plan_name: PlanName;
  origin: string;
  destination: string;
  target_price: number;
  currency: "TWD";
  created_at?: string;
  updated_at?: string;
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

export async function saveSubscription(input: {
  email: string;
  plan_name: PlanName;
  target_price: number;
}): Promise<Subscription> {
  const res = await fetch(`${FLIGHT_API_URL}/subscribe`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(input),
  });
  const data = await parse<{ subscription: Subscription }>(res);
  return data.subscription;
}
