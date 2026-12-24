import Link from "next/link";
import { Card } from "@/components/ui";
import type { Need } from "@/lib/types";

/** Suggestions, each with what customers did that shows it. Nothing is shown when there is nothing to show. */
export function Needs({ needs }: { needs: Need[] }) {
  if (needs.length === 0) return null;
  return (
    <Card title="What your customers are telling you">
      <ul className="divide-y divide-line">
        {needs.map((n) => (
          <li key={n.key} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3.5 text-sm first:pt-0 last:pb-0">
            <div className="min-w-0">
              <p className="font-medium">{n.title}</p>
              <p className="text-stone-600">{n.evidence}</p>
            </div>
            <Link href={n.href} className="inline-flex h-8 items-center rounded-lg border border-line px-3 text-sm font-medium hover:bg-stone-50 max-sm:h-11">{n.included ? "Open" : "See how it works"}</Link>
          </li>
        ))}
      </ul>
    </Card>
  );
}
