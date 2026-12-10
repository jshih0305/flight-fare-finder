import { useEffect, useState, type FormEvent } from "react";
import {
  AlertCircle,
  BellRing,
  CheckCircle2,
  CreditCard,
  Loader2,
  Plane,
  TrendingDown,
  XCircle,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  MONTHLY_PRICE_TWD,
  statusOf,
  type Plan,
  type RouteFare,
  type Subscription,
} from "@/lib/flight-api";

const twd = (n: number) => `NT$${n.toLocaleString("en-US")}`;

function checkedAtLabel(iso?: string) {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  const t = d.toLocaleString("zh-TW", {
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  return `更新於 ${t} / Updated ${t}`;
}

function StatusBadge({ sub }: { sub?: Subscription | undefined }) {
  const status = statusOf(sub);
  const until = sub?.current_period_end_date;
  if (status === "active")
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-700">
        <CheckCircle2 className="size-3.5" />
        已訂閱 (有效) / Subscribed
      </span>
    );
  if (status === "cancelled")
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-800">
        <XCircle className="size-3.5" />
        已取消{until ? ` · 有效至 ${until}` : ""}
      </span>
    );
  if (status === "pending_payment")
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-orange-100 px-3 py-1 text-xs font-bold text-orange-700">
        <AlertCircle className="size-3.5" />
        未完成付款 / Unpaid
      </span>
    );
  if (status === "expired")
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-slate-200 px-3 py-1 text-xs font-bold text-slate-700">
        已結束 / Ended
      </span>
    );
  return null;
}

export function PlanCard({
  plan,
  subscription,
  fare,
  onSubmit,
  onCancel,
  onResubscribe,
}: {
  plan: Plan;
  subscription?: Subscription | undefined;
  fare?: RouteFare | undefined;
  /** Saves the target. Unpaid plans continue to ECPay checkout. */
  onSubmit: (targetPrice: number) => Promise<void>;
  onCancel?: (() => Promise<void>) | undefined;
  /** Cancelled plan still in its paid period: new ECPay contract, next period starts at the old end date. */
  onResubscribe?: ((targetPrice: number) => Promise<void>) | undefined;
}) {
  const status = statusOf(subscription);
  // Paid (or cancelled but still in the paid period): target edits happen in place.
  const paid = status === "active" || status === "cancelled";
  const hasRow = Boolean(subscription);
  const cheapest = fare?.price_twd ?? plan.hintTwd;
  const updated = checkedAtLabel(fare?.checked_at);
  const [editing, setEditing] = useState(!hasRow);
  const [value, setValue] = useState(String(subscription?.target_price ?? ""));
  const [saving, setSaving] = useState(false);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setEditing(!subscription);
    setConfirmCancel(false);
    if (subscription) setValue(String(subscription.target_price));
  }, [subscription]);

  async function run(fn: () => Promise<void>) {
    setError(null);
    setSaving(true);
    try {
      await fn();
      setEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setSaving(false);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const target = Math.round(Number(value));
    if (!Number.isFinite(target) || target <= 0) {
      setError("請輸入有效的台幣金額 / Enter a valid TWD amount");
      return;
    }
    await run(() => onSubmit(target));
  }

  const submitLabel = paid
    ? "儲存 / Save"
    : status === "expired"
      ? `重新訂閱 NT$${MONTHLY_PRICE_TWD}/月 / Resubscribe`
      : status === "pending_payment"
        ? `前往付款 / Pay NT$${MONTHLY_PRICE_TWD}`
        : `開始追蹤 · NT$${MONTHLY_PRICE_TWD}/月 / Start tracking`;

  return (
    <article
      className="paper-fold flex h-full flex-col rounded-2xl border border-border bg-gradient-card p-7 shadow-card"
      data-testid={`plan-${plan.name}`}
      data-status={status}
    >
      <div className="flex items-start justify-between gap-3">
        <span className="grid size-12 shrink-0 place-items-center rounded-xl bg-gradient-primary text-white shadow-glow">
          <Plane className="size-5" />
        </span>
        <StatusBadge sub={subscription} />
      </div>

      <h3 className="mt-6 text-2xl font-extrabold tracking-tight text-primary-deep">
        {plan.label}
      </h3>
      <p className="mt-1 text-sm font-semibold text-primary">
        {plan.labelEn} · {plan.route}
      </p>

      <div
        className="mt-5 rounded-xl border border-primary/15 bg-primary/5 px-4 py-3"
        data-testid={`cheapest-${plan.name}`}
      >
        <p className="flex items-center gap-1.5 text-sm font-semibold text-muted-foreground">
          <TrendingDown className="size-4 shrink-0 text-primary" />
          近期參考最低價 / Recent cheapest
        </p>
        <p className="mt-1 text-xl font-extrabold text-primary-deep">≈ {twd(cheapest)}</p>
        <p className="mt-0.5 text-xs text-muted-foreground">
          {updated ?? "每 30 分鐘更新 / Updated every 30 min"}
        </p>
      </div>

      {hasRow && !editing ? (
        <div className="mt-6 flex flex-1 flex-col">
          <p className="text-sm text-muted-foreground">目前目標價 / Current target</p>
          <p className="mt-1 text-3xl font-extrabold text-primary-deep">
            {twd(subscription!.target_price)}
          </p>
          <p className="mt-3 text-sm text-muted-foreground">
            {status === "active" &&
              `票價低於目標時會寄 email 通知你。每月 NT$${MONTHLY_PRICE_TWD}${
                subscription?.current_period_end_date
                  ? `，本期至 ${subscription.current_period_end_date}`
                  : ""
              }。`}
            {status === "cancelled" &&
              `已取消，不再扣款。${
                subscription?.current_period_end_date
                  ? `${subscription.current_period_end_date} 前仍會通知你。重新訂閱的話，新的一期會從 ${subscription.current_period_end_date} 開始算，不會重複付到同一段時間。`
                  : ""
              }`}
            {status === "pending_payment" &&
              `完成付款 (NT$${MONTHLY_PRICE_TWD}/月) 後才會開始寄降價通知。 Pay to start receiving alerts.`}
            {status === "expired" && "訂閱已結束，不會再寄通知。 Resubscribe to get alerts again."}
          </p>
          {error && (
            <p role="alert" className="mt-2 text-sm font-medium text-destructive">
              {error}
            </p>
          )}
          <div className="mt-auto flex flex-wrap gap-2 pt-6">
            {(status === "pending_payment" || status === "expired") && (
              <Button
                variant="hero"
                disabled={saving}
                onClick={() => run(() => onSubmit(subscription!.target_price))}
              >
                {saving ? <Loader2 className="animate-spin" /> : <CreditCard />}
                {status === "expired" ? "重新訂閱 / Resubscribe" : "完成付款 / Pay"}
              </Button>
            )}
            {status === "cancelled" && onResubscribe && (
              <Button
                variant="hero"
                disabled={saving}
                onClick={() => run(() => onResubscribe(subscription!.target_price))}
              >
                {saving ? <Loader2 className="animate-spin" /> : <CreditCard />}
                重新訂閱 / Resubscribe
              </Button>
            )}
            <Button variant="glass" disabled={saving} onClick={() => setEditing(true)}>
              更新目標價 / Update target
            </Button>
            {status === "active" &&
              onCancel &&
              (confirmCancel ? (
                <span className="flex items-center gap-2">
                  <Button
                    variant="destructive"
                    size="sm"
                    disabled={saving}
                    onClick={() => run(onCancel)}
                  >
                    {saving && <Loader2 className="animate-spin" />}
                    確定取消 / Confirm
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={saving}
                    onClick={() => setConfirmCancel(false)}
                  >
                    返回 / Back
                  </Button>
                </span>
              ) : (
                <Button variant="ghost" disabled={saving} onClick={() => setConfirmCancel(true)}>
                  取消訂閱 / Cancel plan
                </Button>
              ))}
          </div>
        </div>
      ) : (
        <form className="mt-6 flex flex-1 flex-col" onSubmit={handleSubmit}>
          <label htmlFor={`target-${plan.name}`} className="text-sm font-semibold text-foreground">
            目標價 (TWD) / Target price
          </label>
          <div className="mt-2 flex items-center gap-2">
            <span className="text-sm font-bold text-muted-foreground">NT$</span>
            <Input
              id={`target-${plan.name}`}
              type="number"
              inputMode="numeric"
              min={1}
              step={1}
              placeholder={String(cheapest)}
              value={value}
              onChange={(e) => setValue(e.target.value)}
              className="bg-white"
              required
            />
          </div>
          {!paid && (
            <p className="mt-2 text-xs text-muted-foreground">
              月費 NT${MONTHLY_PRICE_TWD}，透過綠界 ECPay 信用卡定期扣款，可隨時取消。 Billed
              monthly via ECPay; cancel anytime.
            </p>
          )}
          {error && (
            <p role="alert" className="mt-2 text-sm font-medium text-destructive">
              {error}
            </p>
          )}
          <div className="mt-auto flex flex-wrap gap-2 pt-6">
            <Button type="submit" variant="hero" disabled={saving}>
              {saving ? <Loader2 className="animate-spin" /> : paid ? <BellRing /> : <CreditCard />}
              {submitLabel}
            </Button>
            {hasRow && (
              <Button
                type="button"
                variant="ghost"
                onClick={() => setEditing(false)}
                disabled={saving}
              >
                取消 / Cancel
              </Button>
            )}
          </div>
        </form>
      )}
    </article>
  );
}
