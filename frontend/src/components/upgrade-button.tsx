"use client";

import { useEffect, useState } from "react";
import { Alert, Button } from "@/components/ui";
import { ApiError, api, money, problemMessage } from "@/lib/api";
import type { Billing, PaymentRow, Plan } from "@/lib/types";

/**
 * Move the signed-in owner to `plan`. Every upgrade goes through here: a paid plan starts only once it is paid
 * for, so when online payment is on this leaves for the payment page, and the owner comes back to /portal/billing, which
 * checks the payment. Returns false when the browser is on its way to the payment page.
 */
export async function choosePlan(plan: string): Promise<boolean> {
  try {
    await api("/customer/subscription", { body: { plan } });
    return true;
  } catch (err) {
    if (!(err instanceof ApiError) || err.code !== "payment_required") throw err;
  }
  const payment = await api<PaymentRow>("/customer/billing/checkout", { body: { plan } });
  if (!payment.checkout_url) throw new ApiError(422, "no_checkout", "The payment page could not be opened. Please try again.");
  window.location.assign(payment.checkout_url);
  return false;
}

/** The upgrade offer on a locked page: what the plan costs, and the button that starts it. */
export function UpgradeButton({ plan, label, onUpgraded }: { plan: string; label: string; onUpgraded: () => void }) {
  const [offer, setOffer] = useState<Plan | null>(null);
  const [pays, setPays] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    // The price is information: without it the button still works.
    api<Plan[]>("/customer/plans").then((plans) => setOffer(plans.find((p) => p.code === plan) ?? null)).catch(() => {});
    api<Billing>("/customer/billing").then((b) => setPays(b.online_payment)).catch(() => {});
  }, [plan]);

  async function upgrade() {
    setBusy(true);
    setError("");
    try {
      if (await choosePlan(plan)) onUpgraded();
    } catch (err) {
      setError(problemMessage(err, "That didn't go through, and nothing was charged. Please try again in a moment."));
    } finally {
      setBusy(false);
    }
  }

  const price = offer && money(offer.price_monthly_cents, offer.currency);
  return (
    <div className="grid gap-3">
      {price && (
        <p className="text-sm text-stone-600">
          <span className="font-semibold tabular-nums text-ink">{price}</span> a month
          {offer.charge && <>, charged as <span className="tabular-nums">{money(offer.charge.amount_cents, offer.charge.currency)}</span></>}.
          {pays && " You pay for 30 days at a time. Nothing is charged automatically."}
        </p>
      )}
      {error && <Alert>{error}</Alert>}
      <div><Button busy={busy} onClick={upgrade}>{pays && price ? `Pay ${price} and upgrade` : `Upgrade to ${label}`}</Button></div>
    </div>
  );
}
