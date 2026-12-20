"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { BrandLogo } from "@/components/logo";
import { Bone, LoadProblem, Loading } from "@/components/public-states";
import { Alert, Badge, Button, Card } from "@/components/ui";
import { ApiError, api, problemMessage } from "@/lib/api";

interface BookingSummary { business_name: string; service: string; when: string; status: string; cancellable: boolean }

export default function ManageBookingPage() {
  const { token } = useParams<{ token: string }>();
  const [booking, setBooking] = useState<BookingSummary | null>(null);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState<{ title: string; message: string; retry: boolean } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setLoadError(null);
    api<BookingSummary>(`/public/booking/${token}`, { auth: false, timeoutMs: 15_000 }).then(setBooking)
      .catch((err) => setLoadError(
        err instanceof ApiError && err.status === 404
          ? { title: "We couldn't find this booking", message: "The link may be incomplete. Open it again from your confirmation message.", retry: false }
          : { title: "We couldn't load your booking", message: problemMessage(err), retry: true },
      ));
  }, [token, attempt]);

  return (
    <div className="theme-gz mx-auto max-w-md px-5 py-10">
      <BrandLogo />
      {loadError ? (
        <div className="mt-10">
          <LoadProblem title={loadError.title} message={loadError.message} onRetry={loadError.retry ? () => setAttempt((n) => n + 1) : undefined} />
        </div>
      ) : (
        <h1 className="mb-6 mt-10 text-2xl font-semibold tracking-tight">Your booking</h1>
      )}
      {!booking && !loadError && (
        <Loading label="Loading your booking…"><Bone className="h-44 w-full rounded-xl" /></Loading>
      )}
      {error && <div className="mb-4"><Alert>{error}</Alert></div>}
      {booking && (
        <Card>
          <div className="grid gap-3 text-sm">
            <div className="flex items-center justify-between"><span className="text-lg font-semibold">{booking.business_name}</span><Badge>{booking.status}</Badge></div>
            <div><span className="text-stone-500">Service</span><div className="font-medium">{booking.service}</div></div>
            <div><span className="text-stone-500">When</span><div className="font-medium">{booking.when}</div></div>
            {booking.cancellable && (
              <Button variant="danger" busy={busy} onClick={async () => {
                if (!window.confirm("Cancel this booking?")) return;
                setBusy(true);
                try {
                  setBooking(await api<BookingSummary>(`/public/booking/${token}/cancel`, { auth: false, body: {}, timeoutMs: 15_000 }));
                } catch (e) {
                  setError(problemMessage(e, "We couldn't cancel your booking. Please try again in a moment."));
                } finally {
                  setBusy(false);
                }
              }}>Cancel booking</Button>
            )}
          </div>
        </Card>
      )}
    </div>
  );
}
