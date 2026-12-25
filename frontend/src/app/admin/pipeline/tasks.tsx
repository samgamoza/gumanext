"use client";

import { useCallback, useEffect, useState } from "react";
import { useUser } from "@/components/auth-guard";
import { Alert, Badge, Button, Card, Empty, Table, Td } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import type { PipelineTask } from "@/lib/types";

export function TasksTab({ onChange }: { onChange: () => void }) {
  const user = useUser();
  const [tasks, setTasks] = useState<PipelineTask[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(() => {
    api<PipelineTask[]>("/pipeline/tasks").then(setTasks).catch(() => setError("The tasks could not be loaded."));
  }, []);
  useEffect(load, [load]);

  async function done(task: PipelineTask) {
    setBusy(task.id);
    setError(null);
    try {
      await api(`/pipeline/tasks/${task.id}/done`, { body: {} });
      load();
      onChange();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The task could not be marked done.");
    } finally {
      setBusy(null);
    }
  }

  const now = Date.now();
  return (
    <Card title="Open tasks">
      {error && <div className="mb-4"><Alert>{error}</Alert></div>}
      {tasks === null ? <Empty>Loading…</Empty>
        : tasks.length === 0 ? <Empty>No open tasks. Calls to make and callbacks owners asked for appear here.</Empty> : (
          <Table stack head={["Task", "Business", "Phone", "Due", ""]}>
            {tasks.map((t) => {
              const overdue = new Date(t.due_at).getTime() < now;
              return (
                <tr key={t.id}>
                  <Td className="font-medium">{t.title}</Td>
                  <Td className="text-stone-600">{t.business_name ?? "—"}</Td>
                  <Td className="whitespace-nowrap tabular-nums">
                    {t.phone ? <a className="text-ube-700 underline" href={`tel:+${t.phone}`}>+{t.phone}</a> : "—"}
                  </Td>
                  <Td className="whitespace-nowrap">
                    <span className="mr-2 text-xs text-stone-600">{new Date(t.due_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}</span>
                    {overdue && <Badge tone="amber">overdue</Badge>}
                  </Td>
                  <Td className="text-right">
                    {user.role !== "readonly" && (
                      <Button size="sm" variant="secondary" busy={busy === t.id} onClick={() => done(t)}>Mark done</Button>
                    )}
                  </Td>
                </tr>
              );
            })}
          </Table>
        )}
    </Card>
  );
}
