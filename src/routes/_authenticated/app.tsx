import { useEffect } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Loader2, LogOut, X } from "lucide-react";

import { BrandMark } from "@/components/BrandMark";
import { PlanCard } from "@/components/PlanCard";
import { Button } from "@/components/ui/button";
import { supabase } from "@/integrations/supabase/client";
import {
  cancelSubscription,
  listFares,
  listSubscriptions,
  MONTHLY_PRICE_TWD,
  openCheckout,
  PLANS,
  saveSubscription,
  type PlanName,
  type Subscription,
} from "@/lib/flight-api";
import { usePageMeta, type MetaTag } from "@/lib/page-meta";

import { useAuthenticatedUser } from "./route";

const pageMeta: MetaTag[] = [
  { title: "Dashboard — Flight Price Notifier" },
  { name: "description", content: "Your Flight Price Notifier dashboard." },
  { property: "og:title", content: "Dashboard — Flight Price Notifier" },
  { property: "og:description", content: "Your flight price alert dashboard." },
  { property: "og:type", content: "website" },
  { name: "twitter:card", content: "summary" },
  { name: "robots", content: "noindex" },
];

export function AppDashboard() {
  usePageMeta(pageMeta);
  const user = useAuthenticatedUser();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const purchase = searchParams.get("purchase");
  const email = user.email ?? "";
  const subsKey = ["subscriptions", email];

  const subsQuery = useQuery({
    queryKey: subsKey,
    queryFn: () => listSubscriptions(email),
    enabled: Boolean(email),
    // Right after paying, ECPay's server callback may land a few seconds after the browser does.
    refetchInterval: (q) =>
      purchase === "success" &&
      (q.state.data ?? []).some(
        (s) => s.subscription_status !== "active" && s.subscription_status !== "cancelled",
      ) &&
      q.state.dataUpdateCount < 12
        ? 5000
        : false,
  });

  useEffect(() => {
    if (purchase) void queryClient.invalidateQueries({ queryKey: subsKey });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [purchase]);

  const faresQuery = useQuery({
    queryKey: ["fares"],
    queryFn: listFares,
    refetchInterval: 5 * 60 * 1000,
  });
  const fareByRoute = new Map((faresQuery.data ?? []).map((f) => [f.route, f]));

  const saveMutation = useMutation({
    mutationFn: (input: { plan_name: PlanName; target_price: number; resubscribe?: boolean }) =>
      saveSubscription({ email, ...input }),
    onSuccess: (result) => {
      if (result.kind === "checkout") {
        openCheckout(result.html);
        return;
      }
      const saved = result.subscription;
      queryClient.setQueryData<Subscription[]>(subsKey, (prev = []) => [
        ...prev.filter((s) => s.route !== saved.route),
        saved,
      ]);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (route: string) => cancelSubscription({ email, route }),
    onSuccess: (saved) => {
      queryClient.setQueryData<Subscription[]>(subsKey, (prev = []) => [
        ...prev.filter((s) => s.route !== saved.route),
        saved,
      ]);
    },
  });

  const byRoute = new Map((subsQuery.data ?? []).map((s) => [s.route, s]));

  async function handleSignOut() {
    await queryClient.cancelQueries();
    queryClient.clear();
    await supabase.auth.signOut();
    navigate("/auth", { replace: true });
  }

  return (
    <div className="flex min-h-screen flex-col bg-paper">
      <header className="glass-sky sticky top-0 z-50 border-b border-white/15">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5">
          <BrandMark light />
          <Button variant="outlineLight" size="sm" onClick={handleSignOut}>
            <LogOut />
            Sign out / 登出
          </Button>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-14">
        <div className="animate-in fade-in slide-in-from-bottom-4 duration-700">
          <p className="font-display text-sm font-bold uppercase tracking-[0.18em] text-primary">
            儀表板 / Dashboard
          </p>
          <h1 className="mt-2 break-all text-3xl font-extrabold tracking-tight text-primary-deep sm:text-4xl">
            Hi {user.email}
          </h1>
        </div>

        {purchase && (
          <div
            role="status"
            className={`mt-8 flex items-start gap-3 rounded-xl border px-4 py-3 text-sm ${
              purchase === "success"
                ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                : "border-orange-200 bg-orange-50 text-orange-800"
            }`}
          >
            <CheckCircle2 className="mt-0.5 size-4 shrink-0" />
            <p className="flex-1">
              {purchase === "success"
                ? "付款完成，謝謝訂閱！訂閱狀態會在幾秒內更新為「已訂閱」，並寄出歡迎信。 Payment received — your plan activates in a few seconds."
                : "付款未完成，你可以再試一次。 Payment didn't go through — please try again."}
            </p>
            <button
              type="button"
              aria-label="Dismiss"
              className="cursor-pointer opacity-70 hover:opacity-100"
              onClick={() => setSearchParams({}, { replace: true })}
            >
              <X className="size-4" />
            </button>
          </div>
        )}

        <section className="mt-10 animate-in fade-in slide-in-from-bottom-4 delay-150 duration-700 fill-mode-both">
          <h2 className="text-xl font-bold tracking-tight text-primary-deep">
            選擇航線 / Pick a route
          </h2>
          <p className="mt-1 max-w-2xl text-muted-foreground">
            設定台幣目標價，每條航線月費 NT${MONTHLY_PRICE_TWD}（綠界 ECPay 信用卡定期扣款）。我們每
            30 分鐘查一次最低票價，達標就寄 email 給你。 Set a TWD target (NT${MONTHLY_PRICE_TWD}
            /month per route) — we check fares every 30 minutes and email you when it's met.
          </p>
          {subsQuery.isLoading ? (
            <div className="mt-8 flex items-center gap-2 text-muted-foreground">
              <Loader2 className="size-4 animate-spin" /> 載入中 / Loading…
            </div>
          ) : (
            <>
              {subsQuery.isError && (
                <p role="alert" className="mt-4 text-sm font-medium text-destructive">
                  無法載入訂閱狀態 / Couldn't load your subscriptions.
                </p>
              )}
              <div className="mt-8 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
                {PLANS.map((plan) => (
                  <PlanCard
                    key={plan.name}
                    plan={plan}
                    subscription={byRoute.get(plan.route)}
                    fare={fareByRoute.get(plan.route)}
                    onSubmit={async (target_price) => {
                      await saveMutation.mutateAsync({ plan_name: plan.name, target_price });
                    }}
                    onCancel={async () => {
                      await cancelMutation.mutateAsync(plan.route);
                    }}
                    onResubscribe={async (target_price) => {
                      await saveMutation.mutateAsync({
                        plan_name: plan.name,
                        target_price,
                        resubscribe: true,
                      });
                    }}
                  />
                ))}
              </div>
            </>
          )}
        </section>
      </main>
    </div>
  );
}
