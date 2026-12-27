"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { BrandLogo } from "@/components/logo";
import { Bone, LoadProblem, Loading } from "@/components/public-states";
import { TimePicker } from "@/components/time-picker";
import { Alert, Badge, Button, Card } from "@/components/ui";
import { ApiError, api, problemMessage } from "@/lib/api";
import { zoneLabel, zoneOffsetsDiffer } from "@/lib/time-zones";

interface BookingSummary {
  business_name: string; service: string; when: string; status: string; cancellable: boolean;
  /** Can still be moved; `needs_approval`: the business then has to approve the new time. */
  movable: boolean; needs_approval: boolean; today: string; last_day: string;
  /** The business's own clock: every time here is by it. */
  timezone: string;
}

const STATUS: Record<string, string> = { pending: "not confirmed yet", no_show: "missed", completed: "done" };

export default function ManageBookingPage() {
  const { token } = useParams<{ token: string }>();
  const [booking, setBooking] = useState<BookingSummary | null>(null);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState<{ title: string; message: string; retry: boolean } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [moving, setMoving] = useState(false);
  const [moved, setMoved] = useState("");

  async function move(start: string) {
    setBusy(true);
    setError("");
    try {
      const next = await api<BookingSummary>(`/public/booking/${token}/reschedule`, { auth: false, body: { start }, timeoutMs: 15_000 });
      setBooking(next);
      setMoving(false);
      setMoved(next.status === "pending" ? `Your new time is sent. It isn't confirmed until ${next.business_name} approves it.` : "Your booking is moved.");
    } catch (e) {
      setError(problemMessage(e, "We couldn't move your booking. Please try again in a moment."));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    setLoadError(null);
    api<BookingSummary>(`/public/booking/${token}`, { auth: false, timeoutMs: 15_000 }).then(setBooking)
      .catch((err) => setLoadError(
        err instanceof ApiError && err.status === 404
          ? { title: "We couldn't find this booking", message: "The link may be incomplete. Open it again from your confirmation message.", retry: false }
          : { title: "We couldn't load your booking", message: problemMessage(err), retry: true },
      ));
  }, [token, attempt]);

  // Only worth saying to someone whose own clock shows something else.
  const elsewhere = booking ? zoneOffsetsDiffer(booking.timezone) : false;

  return (
    <div className="theme-gn mx-auto max-w-md px-5 py-10">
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
      {moved && <div className="mb-4"><Alert tone="green">{moved}</Alert></div>}
      {booking && (
        <Card>
          <div className="grid gap-3 text-sm">
            <div className="flex items-center justify-between"><span className="text-lg font-semibold">{booking.business_name}</span><Badge>{STATUS[booking.status] ?? booking.status}</Badge></div>
            <div><span className="text-stone-500">Service</span><div className="font-medium">{booking.service}</div></div>
            <div><span className="text-stone-500">When</span><div className="font-medium">{booking.when}</div>{elsewhere && <div className="text-stone-600">{booking.business_name}&apos;s own time: {zoneLabel(booking.timezone)}</div>}</div>
            {booking.movable && <Button variant="secondary" aria-expanded={moving} onClick={() => setMoving(!moving)}>{moving ? "Keep this time" : "Change time"}</Button>}
            {booking.movable && moving && (
              <>
                {booking.needs_approval && <p className="text-stone-600">{booking.business_name} approves each time by hand, so a new time needs their OK.</p>}
                <TimePicker auth={false} slotsPath={`/public/booking/${token}/slots`} day={booking.today} min={booking.today} max={booking.last_day}
                  note={elsewhere ? `Times are in ${zoneLabel(booking.timezone)}.` : undefined} action="Move my booking" busy={busy} onPick={move} />
              </>
            )}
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
