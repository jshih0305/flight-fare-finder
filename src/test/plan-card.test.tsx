import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { PlanCard } from "@/components/PlanCard";
import { PLANS, type Subscription } from "@/lib/flight-api";

const tokyo = PLANS[0]!;

describe("PlanCard", () => {
  it("submits a TWD target for an unsubscribed plan", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<PlanCard plan={tokyo} onSubmit={onSubmit} />);
    fireEvent.change(screen.getByLabelText(/目標價/), { target: { value: "10000" } });
    fireEvent.click(screen.getByRole("button", { name: /開始追蹤/ }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith(10000));
  });

  const base: Subscription = {
    email: "user@example.com",
    route: "TPE-TYO",
    plan_name: "tokyo",
    origin: "TPE",
    destination: "TYO",
    target_price: 12000,
    currency: "TWD",
  };

  it("shows the subscribed badge, target, update and cancel for an active plan", async () => {
    const onCancel = vi.fn().mockResolvedValue(undefined);
    const sub: Subscription = {
      ...base,
      subscription_status: "active",
      current_period_end_date: "2027-01-09",
    };
    render(<PlanCard plan={tokyo} subscription={sub} onSubmit={vi.fn()} onCancel={onCancel} />);
    expect(screen.getByText(/已訂閱/)).toBeTruthy();
    expect(screen.getByText("NT$12,000")).toBeTruthy();
    expect(screen.getByRole("button", { name: /更新目標價/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /取消訂閱/ }));
    fireEvent.click(screen.getByRole("button", { name: /確定取消/ }));
    await waitFor(() => expect(onCancel).toHaveBeenCalled());
  });

  it("treats a row without status (pre-M2) as unpaid and offers payment", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<PlanCard plan={tokyo} subscription={base} onSubmit={onSubmit} />);
    expect(screen.getByText(/未完成付款/)).toBeTruthy();
    expect(screen.queryByText(/已訂閱/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /完成付款/ }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith(12000));
  });

  it("shows a cancelled plan as valid until the period end, without a cancel button", () => {
    const sub: Subscription = {
      ...base,
      subscription_status: "cancelled",
      current_period_end_date: "2027-01-09",
    };
    render(<PlanCard plan={tokyo} subscription={sub} onSubmit={vi.fn()} onCancel={vi.fn()} />);
    expect(screen.getByText(/已取消 · 有效至 2027-01-09/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /取消訂閱/ })).toBeNull();
    expect(screen.getByRole("button", { name: /更新目標價/ })).toBeTruthy();
  });

  it("lets a cancelled plan resubscribe right away with its current target", async () => {
    const onResubscribe = vi.fn().mockResolvedValue(undefined);
    const sub: Subscription = {
      ...base,
      subscription_status: "cancelled",
      current_period_end_date: "2027-01-09",
    };
    render(
      <PlanCard plan={tokyo} subscription={sub} onSubmit={vi.fn()} onResubscribe={onResubscribe} />,
    );
    expect(screen.getByText(/新的一期會從 2027-01-09 開始算/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /重新訂閱/ }));
    await waitFor(() => expect(onResubscribe).toHaveBeenCalledWith(12000));
  });
});

describe("PLANS", () => {
  it("offers Taipei → London as a plan", () => {
    const london = PLANS.find((p) => p.name === "london");
    expect(london?.route).toBe("TPE-LON");
    render(<PlanCard plan={london!} onSubmit={vi.fn()} />);
    expect(screen.getByText("台北 ✈ 倫敦")).toBeTruthy();
  });
});
