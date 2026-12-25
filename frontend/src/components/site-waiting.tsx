import { Alert } from "@/components/ui";

/** What to say after saving something that shows on the website. `whenLive` is only true once visitors can see it. */
export function savedText(saved: { enabled: boolean; site_waiting: boolean; site_live: boolean }, whenLive: string): string {
  if (!saved.enabled || saved.site_waiting) return "Saved.";
  return saved.site_live ? `Saved. ${whenLive}` : "Saved. It will show once your website is online.";
}

/** Said until the live website has caught up with what the owner saved. `canSave`: this page has a Save button. */
export function SiteWaiting({ show, canSave = false }: { show: boolean; canSave?: boolean }) {
  return show ? (
    <Alert tone="amber">
      Your website doesn&apos;t show your latest change yet. We couldn&apos;t update it just now, and we try again
      automatically for the next few hours.{canSave && " You can also press Save to try again now."}
    </Alert>
  ) : null;
}
