import Link from "next/link";
import { usePortalAccess } from "@/components/portal-access";
import { Alert } from "@/components/ui";
import type { CustomerDashboard } from "@/lib/types";

/** What to say after saving something that shows on the website. `whenLive` is only true once visitors can see it. */
export function savedText(saved: { enabled: boolean; site_waiting: boolean; site_live: boolean }, whenLive: string): string {
  if (!saved.enabled || saved.site_waiting) return "Saved.";
  return saved.site_live ? `Saved. ${whenLive}` : "Saved. It will show once your website is online.";
}

/** The same for the words, photos and details on My Website, where the notice itself is at the top of the page. */
export function savedOnSiteText(site: CustomerDashboard["website"] | undefined, whenLive: string): string {
  if (!site) return "Saved.";
  if (site.site_waiting) return "Saved. Your website doesn't show it yet.";
  return site.status === "published" ? whenLive : "Saved. It will show once your website is online.";
}

/** Said until the live website has caught up with what the owner saved. We only say we are trying while we are: the
 *  tries end after a few hours. `canSave`: this page has a Save button that tries again. */
export function SiteWaiting({ site, canSave = false }: {
  site: { site_waiting: boolean; site_retrying: boolean } | null | undefined; canSave?: boolean;
}) {
  const { owner } = usePortalAccess();
  if (!site?.site_waiting) return null;
  return (
    <Alert tone="amber">
      Your website doesn&apos;t show your latest change yet.{" "}
      {site.site_retrying ? (
        <>We couldn&apos;t update it, and we&apos;re trying again automatically.{canSave && " You can also press Save to try again now."}</>
      ) : (
        <>We couldn&apos;t update it, and we&apos;ve stopped trying.{" "}
          {canSave ? "Your change is saved. Press Save to try again."
            : owner ? <>Your change is saved. To try again, open <Link href="/portal/website" className="underline">My Website</Link> and press Save and publish.</>
            : "The business owner can try again from My Website."}</>
      )}
    </Alert>
  );
}
