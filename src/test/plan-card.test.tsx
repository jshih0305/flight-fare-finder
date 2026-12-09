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

  it("shows the subscribed badge, target and update button", () => {
    const sub: Subscription = {
      email: "user@example.com",
      route: "TPE-TYO",
      plan_name: "tokyo",
      origin: "TPE",
      destination: "TYO",
      target_price: 12000,
      currency: "TWD",
    };
    render(<PlanCard plan={tokyo} subscription={sub} onSubmit={vi.fn()} />);
    expect(screen.getByText(/已訂閱/)).toBeTruthy();
    expect(screen.getByText("NT$12,000")).toBeTruthy();
    expect(screen.getByRole("button", { name: /更新目標價/ })).toBeTruthy();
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
