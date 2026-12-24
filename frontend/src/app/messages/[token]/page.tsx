"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { BrandLogo } from "@/components/logo";
import { Bone, LoadProblem, Loading } from "@/components/public-states";
import { Alert, Button, Card } from "@/components/ui";
import { ApiError, api, problemMessage } from "@/lib/api";

interface Preference { business_name: string; stopped: boolean }

/** Where the "stop these messages" link in a business's automatic emails leads. Opening it changes nothing: mail
 *  programs open links by themselves, so stopping takes a press of the button. */
export default function MessagePreferencePage() {
  const { token } = useParams<{ token: string }>();
  const [pref, setPref] = useState<Preference | null>(null);
  const [problem, setProblem] = useState<{ title: string; message: string; retry: boolean } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    setProblem(null);
    api<Preference>(`/public/messages/${token}`, { auth: false, timeoutMs: 15_000 }).then(setPref)
      .catch((e) => setProblem(e instanceof ApiError && e.status === 404
        ? { title: "This link doesn't work", message: "It may be incomplete. Open it again from the email.", retry: false }
        : { title: "We couldn't load this page", message: problemMessage(e), retry: true }));
  }, [token]);
  useEffect(load, [load]);

  async function change(action: "stop" | "resume") {
    setBusy(true);
    setError("");
    try {
      setPref(await api<Preference>(`/public/messages/${token}/${action}`, { auth: false, body: {}, timeoutMs: 15_000 }));
    } catch (e) {
      setError(problemMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="theme-gn mx-auto max-w-md px-5 py-10">
      <BrandLogo />
      <div className="mt-10">
        {problem && <LoadProblem title={problem.title} message={problem.message} onRetry={problem.retry ? load : undefined} />}
        {!pref && !problem && <Loading label="Loading…"><Bone className="h-44 w-full rounded-xl" /></Loading>}
        {pref && (
          <>
            <h1 className="mb-6 text-2xl font-semibold tracking-tight">Messages from {pref.business_name}</h1>
            <Card>
              <div className="grid gap-4 text-base leading-relaxed" aria-live="polite">
                <p>{pref.stopped
                  ? `You won't get automatic messages from ${pref.business_name} any more. If you book with them, you'll still get news about that booking.`
                  : `${pref.business_name} sends you automatic messages, such as thank-you notes and reminders.`}</p>
                {error && <Alert>{error}</Alert>}
                <div><Button variant={pref.stopped ? "secondary" : "primary"} busy={busy} onClick={() => change(pref.stopped ? "resume" : "stop")}>
                  {pref.stopped ? "Turn them back on" : "Stop these messages"}
                </Button></div>
              </div>
            </Card>
          </>
        )}
      </div>
    </main>
  );
}
