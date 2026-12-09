import { useEffect, useState, type FormEvent } from "react";
import { BellRing, CheckCircle2, Loader2, Plane, TrendingDown } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { Plan, RouteFare, Subscription } from "@/lib/flight-api";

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

export function PlanCard({
  plan,
  subscription,
  fare,
  onSubmit,
}: {
  plan: Plan;
  subscription?: Subscription | undefined;
  fare?: RouteFare | undefined;
  onSubmit: (targetPrice: number) => Promise<void>;
}) {
  const subscribed = Boolean(subscription);
  const cheapest = fare?.price_twd ?? plan.hintTwd;
  const updated = checkedAtLabel(fare?.checked_at);
  const [editing, setEditing] = useState(!subscribed);
  const [value, setValue] = useState(String(subscription?.target_price ?? ""));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setEditing(!subscription);
    if (subscription) setValue(String(subscription.target_price));
  }, [subscription]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const target = Math.round(Number(value));
    if (!Number.isFinite(target) || target <= 0) {
      setError("請輸入有效的台幣金額 / Enter a valid TWD amount");
      return;
    }
    setError(null);
    setSaving(true);
    try {
      await onSubmit(target);
      setEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setSaving(false);
    }
  }

  return (
    <article
      className="paper-fold flex h-full flex-col rounded-2xl border border-border bg-gradient-card p-7 shadow-card"
      data-testid={`plan-${plan.name}`}
    >
      <div className="flex items-start justify-between gap-3">
        <span className="grid size-12 place-items-center rounded-xl bg-gradient-primary text-white shadow-glow">
          <Plane className="size-5" />
        </span>
        {subscribed && (
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-700">
            <CheckCircle2 className="size-3.5" />
            已訂閱 / Subscribed
          </span>
        )}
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

      {subscribed && !editing ? (
        <div className="mt-6 flex flex-1 flex-col">
          <p className="text-sm text-muted-foreground">目前目標價 / Current target</p>
          <p className="mt-1 text-3xl font-extrabold text-primary-deep">
            {twd(subscription!.target_price)}
          </p>
          <p className="mt-3 text-sm text-muted-foreground">
            票價低於目標時會寄 email 通知你。 We'll email you when the fare drops to your target.
          </p>
          <div className="mt-auto pt-6">
            <Button variant="glass" onClick={() => setEditing(true)}>
              更新目標價 / Update target
            </Button>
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
          {error && (
            <p role="alert" className="mt-2 text-sm font-medium text-destructive">
              {error}
            </p>
          )}
          <div className="mt-auto flex gap-2 pt-6">
            <Button type="submit" variant="hero" disabled={saving}>
              {saving ? <Loader2 className="animate-spin" /> : <BellRing />}
              {subscribed ? "儲存 / Save" : "開始追蹤 / Start tracking"}
            </Button>
            {subscribed && (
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
