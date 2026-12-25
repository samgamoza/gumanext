"use client";

import { useCallback, useEffect, useState } from "react";
import { useUser } from "@/components/auth-guard";
import { PageHeader } from "@/components/page-header";
import { Alert, Badge, Button, Card, Empty, Field, Input, Select, Table, Td } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import type { Page, Role, StaffUser } from "@/lib/types";

const ROLES: { value: Role; label: string; can: string }[] = [
  { value: "admin", label: "Admin", can: "Everything, including users, playbooks and approvals" },
  { value: "operator", label: "Operator", can: "Day-to-day work: discovery, sites, claims, campaigns, tasks" },
  { value: "readonly", label: "Read-only", can: "Can look at everything, change nothing" },
];
const EMPTY = { email: "", full_name: "", password: "", role: "operator" as Role };

export default function UsersPage() {
  const me = useUser();
  const [users, setUsers] = useState<StaffUser[] | null>(null);
  const [staffOnly, setStaffOnly] = useState(true);
  const [form, setForm] = useState(EMPTY);
  const [notice, setNotice] = useState<{ tone: "red" | "green"; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(() => {
    api<Page<StaffUser>>("/admin/users?page_size=100").then((p) => setUsers(p.items))
      .catch((err) => setNotice({ tone: "red", text: err instanceof ApiError ? err.message : "The users could not be loaded." }));
  }, []);
  useEffect(() => { if (me.role === "admin") load(); }, [load, me.role]);

  async function run(key: string, fn: () => Promise<string>) {
    setBusy(key);
    setNotice(null);
    try {
      setNotice({ tone: "green", text: await fn() });
      load();
    } catch (err) {
      setNotice({ tone: "red", text: err instanceof ApiError ? err.message : "Request failed" });
    } finally {
      setBusy(null);
    }
  }

  if (me.role !== "admin") {
    return (
      <>
        <PageHeader title="Users" />
        <Empty>Only admins can manage users.</Empty>
      </>
    );
  }

  const create = (e: React.FormEvent) => {
    e.preventDefault();
    run("create", async () => {
      const user = await api<StaffUser>("/admin/users", {
        body: { email: form.email.trim(), full_name: form.full_name.trim() || null, password: form.password, role: form.role },
      });
      setForm(EMPTY);
      return `${user.email} can now sign in. Give them the password yourself; it is not emailed.`;
    });
  };

  const shown = users?.filter((u) => !staffOnly || u.role !== "customer") ?? null;
  return (
    <>
      <PageHeader title="Users" description="Who can sign in to this dashboard, and what they may do." />
      {notice && <div className="mb-4"><Alert tone={notice.tone}>{notice.text}</Alert></div>}
      <Card title="Add a staff member" className="mb-6">
        <form onSubmit={create} className="grid items-start gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="Email"><Input required type="email" autoComplete="off" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
          <Field label="Name"><Input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></Field>
          <Field label="Starting password" hint="At least 10 characters.">
            <Input required type="password" minLength={10} autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          </Field>
          <Field label="Role" hint={ROLES.find((r) => r.value === form.role)?.can}>
            <Select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
              {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
            </Select>
          </Field>
          <div className="sm:col-span-2 lg:col-span-4"><Button type="submit" busy={busy === "create"}>Add user</Button></div>
        </form>
      </Card>
      <Card title="Accounts" actions={
        <label className="flex items-center gap-2 whitespace-nowrap text-sm text-stone-600">
          <input type="checkbox" checked={staffOnly} onChange={(e) => setStaffOnly(e.target.checked)} />
          Staff only
        </label>
      }>
        {shown === null ? <Empty>Loading…</Empty> : shown.length === 0 ? <Empty>No accounts.</Empty> : (
          <Table stack head={["User", "Role", "Status", "Last sign-in", ""]}>
            {shown.map((u) => {
              const self = u.id === me.id;
              return (
                <tr key={u.id}>
                  <Td>
                    <div className="font-medium">{u.full_name || u.email}{self && <span className="ml-2 text-xs font-normal text-stone-500">you</span>}</div>
                    {u.full_name && <div className="text-xs text-stone-500">{u.email}</div>}
                  </Td>
                  <Td>
                    {u.role === "customer" || self ? <Badge tone="gray">{u.role}</Badge> : (
                      <Select aria-label={`Role of ${u.email}`} value={u.role} className="w-32" disabled={busy === u.id}
                        onChange={(e) => run(u.id, async () => {
                          await api(`/admin/users/${u.id}`, { method: "PATCH", body: { role: e.target.value } });
                          return `${u.email} is now ${e.target.value}.`;
                        })}>
                        {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                      </Select>
                    )}
                  </Td>
                  <Td><Badge tone={u.is_active ? "green" : "gray"}>{u.is_active ? "active" : "deactivated"}</Badge></Td>
                  <Td className="whitespace-nowrap text-xs text-stone-500">{u.last_login_at ? new Date(u.last_login_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "Never"}</Td>
                  <Td className="text-right">
                    {!self && (
                      <Button size="sm" variant={u.is_active ? "danger" : "secondary"} busy={busy === `${u.id}:active`}
                        onClick={() => run(`${u.id}:active`, async () => {
                          await api(`/admin/users/${u.id}`, { method: "PATCH", body: { is_active: !u.is_active } });
                          return u.is_active ? `${u.email} can no longer sign in.` : `${u.email} can sign in again.`;
                        })}>
                        {u.is_active ? "Deactivate" : "Reactivate"}
                      </Button>
                    )}
                  </Td>
                </tr>
              );
            })}
          </Table>
        )}
      </Card>
    </>
  );
}
