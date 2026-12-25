"use client";

import { useCallback, useEffect, useState } from "react";
import { AssistantUsage } from "@/components/assistant-usage";
import { PageHeader } from "@/components/page-header";
import { OwnerOnly, usePortalAccess } from "@/components/portal-access";
import { SiteWaiting } from "@/components/site-waiting";
import { Alert, Badge, Button, Card } from "@/components/ui";
import { choosePlan } from "@/components/upgrade-button";
import { ApiError, api, money, problemMessage } from "@/lib/api";
import type { Billing, CustomerDashboard, PaymentRow, Plan } from "@/lib/types";

const day = (iso: string) => new Date(iso).toLocaleDateString(undefined, { dateStyle: "long" });

function Plans({ current, onChanged }: { current: string; onChanged: () => void }) {
  const [plans, setPlans] = useState<Plan[]>([]);
  const [billing, setBilling] = useState<Billing | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ tone: "red" | "green" | "amber"; text: string } | null>(null);

  const loadBilling = useCallback(() => { api<Billing>("/customer/billing").then(setBilling).catch(() => setBilling(null)); }, []);
  useEffect(() => {
    api<Plan[]>("/customer/plans").then(setPlans);
    // Back from the payment page: "?payment=<id>" after paying, "?payment=cancelled" after backing out.
    const returned = new URLSearchParams(window.location.search).get("payment");
    if (!returned) { loadBilling(); return; }
    window.history.replaceState(null, "", window.location.pathname);
    if (returned === "cancelled") {
      setNotice({ tone: "amber", text: "The payment was not completed. Your plan has not changed." });
      loadBilling();
      return;
    }
    api<PaymentRow>(`/customer/billing/payments/${returned}/confirm`, { body: {} })
      .then((payment) => {
        setNotice(payment.status === "paid"
          ? { tone: "green", text: "Payment received. Your plan is active." }
          : { tone: "amber", text: "We have not received the payment yet. If you paid, it will show here within a few minutes." });
        onChanged();
      })
      .catch((err) => setNotice({ tone: "amber", text: err instanceof ApiError ? err.message : "We could not check the payment. It will show here shortly if it went through." }))
      .finally(loadBilling);
  }, [loadBilling, onChanged]);

  async function choose(p: Plan) {
    if (!p.price_monthly_cents && !window.confirm("Move to the Free plan? Your website stays online and nothing is deleted. The features of your paid plan switch off now.")) return;
    setBusy(p.code);
    setNotice(null);
    try {
      if (!(await choosePlan(p.code))) return; // on the way to the payment page
      onChanged();
      loadBilling();
    } catch (err) {
      setNotice({ tone: "red", text: err instanceof ApiError ? err.message : "The plan could not be changed. Please try again." });
    } finally {
      setBusy(null);
    }
  }

  const sub = billing?.subscription;
  const pending = billing?.pending_payment;
  const pays = billing?.online_payment ?? false;
  return (
    <Card title="Plan">
      {notice && <div className="mb-4"><Alert tone={notice.tone}>{notice.text}</Alert></div>}
      {sub?.status === "past_due" && (
        <div className="mb-4">
          <Alert tone="red">
            Your plan ended on {sub.current_period_end ? day(sub.current_period_end) : "its due date"} and has not been renewed.
            {pending?.checkout_url && <> <a className="font-medium underline" href={pending.checkout_url}>Pay {money(pending.amount_cents, pending.currency)} now</a> to keep it.</>}
            {" "}Without payment your website moves to the Free plan. It stays online.
          </Alert>
        </div>
      )}
      {sub?.status === "active" && sub.current_period_end && (
        <p className="mb-4 text-sm text-stone-600">
          Paid until {day(sub.current_period_end)}.
          {pending?.purpose === "renewal" && pending.checkout_url && <> <a className="font-medium text-ube-700 underline" href={pending.checkout_url}>Renew now for {money(pending.amount_cents, pending.currency)}</a></>}
        </p>
      )}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {plans.map((p) => (
          <div key={p.code} className={`rounded-lg border p-4 ${p.code === current ? "border-ube-700 bg-ube-50" : "border-line"}`}>
            <div className="flex items-center justify-between">
              <span className="font-semibold">{p.name}</span>
              {p.code === current && <Badge tone="green">current</Badge>}
            </div>
            <div className="mt-1 text-sm tabular-nums text-stone-600">{p.price_monthly_cents ? `${money(p.price_monthly_cents, p.currency)}/mo` : "Free"}</div>
            {p.charge && <div className="text-xs tabular-nums text-stone-500">Charged as {money(p.charge.amount_cents, p.charge.currency)}</div>}
            <p className="mt-2 text-xs text-stone-600">{p.description}</p>
            {p.code !== current && (
              <Button size="sm" variant="secondary" className="mt-3" busy={busy === p.code} onClick={() => choose(p)}>
                {pays && p.price_monthly_cents > 0 ? `Pay ${money(p.price_monthly_cents, p.currency)} and switch` : p.price_monthly_cents > 0 ? "Switch" : "Cancel and move to Free"}
              </Button>
            )}
          </div>
        ))}
      </div>
      {pays && <p className="mt-4 text-xs text-stone-500">Paid plans are prepaid 30 days at a time by GCash, Maya or card. We email a renewal link before each period ends; nothing is charged automatically.</p>}
      {billing && billing.payments.length > 0 && (
        <div className="mt-5">
          <h3 className="mb-2 text-sm font-semibold">Payments</h3>
          <ul className="divide-y divide-line text-sm">
            {billing.payments.map((payment) => (
              <li key={payment.id} className="flex flex-wrap justify-between gap-2 py-2">
                <span className="capitalize">{payment.plan_code.replaceAll("_", " ")} plan</span>
                <span className="tabular-nums text-stone-600">{money(payment.amount_cents, payment.currency)} · {payment.paid_at ? day(payment.paid_at) : ""}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}

function BillingView() {
  const { access, reload } = usePortalAccess();
  const [current, setCurrent] = useState<string | null>(null);
  const [siteWaiting, setSiteWaiting] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    api<CustomerDashboard>("/customer/dashboard").then((d) => { setCurrent(d.customer.plan); setSiteWaiting(d.website?.site_waiting ?? false); }).catch((e) => setError(problemMessage(e)));
  }, []);
  useEffect(load, [load]);
  const onChanged = useCallback(() => { load(); reload(); }, [load, reload]);
  return (
    <>
      <PageHeader title="Subscription and Billing" description="Your plan, what you've used, and your payments." />
      {error && <div className="mb-4"><Alert tone="amber">{error}</Alert></div>}
      {current && (
        <div className="grid gap-6">
          <SiteWaiting show={siteWaiting} />
          <Plans current={current} onChanged={onChanged} />
          {access.features.ai_chatbot && <AssistantUsage key={current} />}
        </div>
      )}
    </>
  );
}

export default function BillingPage() {
  return <OwnerOnly><BillingView /></OwnerOnly>;
}
