"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { Alert, Card } from "@/components/ui";
import { api, problemMessage } from "@/lib/api";
import type { FeatureAccess } from "@/lib/types";

interface PortalAccess { access: FeatureAccess; owner: boolean; reload: () => void }

const AccessContext = createContext<PortalAccess | null>(null);

/** What this person may open: their role, and what the business's plan includes. The server decides again on every
 *  request; this only keeps the screens honest. */
export function usePortalAccess(): PortalAccess {
  const value = useContext(AccessContext);
  if (!value) throw new Error("usePortalAccess must be used inside <PortalAccessProvider>");
  return value;
}

export function PortalAccessProvider({ children }: { children: React.ReactNode }) {
  const [access, setAccess] = useState<FeatureAccess | null>(null);
  const [error, setError] = useState("");
  const reload = useCallback(() => {
    api<FeatureAccess>("/customer/features").then((a) => { setAccess(a); setError(""); }).catch((e) => setError(problemMessage(e)));
  }, []);
  useEffect(reload, [reload]);
  const value = useMemo(() => access && { access, owner: access.role === "owner", reload }, [access, reload]);
  if (!value) return error ? <div className="mx-auto max-w-5xl px-5 py-8"><Alert tone="amber">{error}</Alert></div> : null;
  return <AccessContext.Provider value={value}>{children}</AccessContext.Provider>;
}

/** Pages only the owner may open. Staff don't see them in the menu; this is for a link that was sent to them. */
export function OwnerOnly({ children }: { children: React.ReactNode }) {
  const { owner } = usePortalAccess();
  if (owner) return <>{children}</>;
  return <Card><p className="py-4 text-sm text-stone-600">Only the business owner can open this page. Ask them if something here needs changing.</p></Card>;
}
