import { Alert } from "@/components/ui";

/** Said until the live website has caught up with what the owner saved. */
export function SiteWaiting({ show }: { show: boolean }) {
  return show ? (
    <Alert tone="amber">
      Your website doesn&apos;t show your latest change yet. We couldn&apos;t update it just now, and we try again
      automatically for the next few hours. You can also press Save to try again now.
    </Alert>
  ) : null;
}
