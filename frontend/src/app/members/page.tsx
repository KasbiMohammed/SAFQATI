"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { api, ApiError, type Invitation, type Member } from "@/lib/api";
import { useI18n } from "@/lib/i18n/LanguageProvider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader } from "@/components/ui/card";

const ROLE_LABELS: Record<string, string> = {
  owner: "members.roleOwner",
  admin: "members.roleAdmin",
  sales_manager: "members.roleSales",
  tech_manager: "members.roleTech",
  admin_manager: "members.roleAdminMgr",
  consultant: "members.roleConsultant",
};

const ASSIGNABLE_ROLES = ["admin", "sales_manager", "tech_manager", "admin_manager", "consultant"];

export default function MembersPage() {
  const { t } = useI18n();
  const [members, setMembers] = useState<Member[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("consultant");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api.listMembers().then(setMembers).catch((e) => setError(e.message));
    api.listInvitations().then(setInvitations).catch(() => setInvitations([]));
  }, []);

  useEffect(load, [load]);

  const invite = async () => {
    setMessage("");
    setError("");
    try {
      const res = await api.inviteMember(email, role);
      setMessage(t("members.invited"));
      // Dev only: surface accept link when email adapter is LogEmailAdapter
      if (res.accept_url) {
        console.info("Invitation accept URL (dev):", res.accept_url);
      }
      setEmail("");
      load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("common.error"));
    }
  };

  const changeRole = async (m: Member, newRole: string) => {
    await api.updateMemberRole(m.id, newRole);
    load();
  };

  return (
    <AppShell>
      <h1 className="mb-6 text-2xl font-bold">{t("members.title")}</h1>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader><h2 className="font-semibold">{t("members.list")}</h2></CardHeader>
          <CardContent className="p-0">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-start text-xs uppercase text-muted">
                  <th className="px-6 py-3 text-start font-medium">{t("members.email")}</th>
                  <th className="px-6 py-3 text-start font-medium">{t("members.role")}</th>
                  <th className="px-6 py-3" />
                </tr>
              </thead>
              <tbody>
                {members.map((m) => (
                  <tr key={m.id} className="border-b border-slate-50 last:border-0">
                    <td className="px-6 py-3">
                      <div className="font-medium">{m.user_name ?? m.user_email}</div>
                      {m.user_name && <div className="text-xs text-muted">{m.user_email}</div>}
                    </td>
                    <td className="px-6 py-3">
                      {m.role === "owner" ? (
                        <span className="text-sm">{t(ROLE_LABELS[m.role])}</span>
                      ) : (
                        <select
                          value={m.role}
                          onChange={(e) => changeRole(m, e.target.value)}
                          className="rounded-lg border border-slate-300 px-2 py-1 text-sm"
                        >
                          {ASSIGNABLE_ROLES.map((r) => (
                            <option key={r} value={r}>{t(ROLE_LABELS[r])}</option>
                          ))}
                        </select>
                      )}
                    </td>
                    <td className="px-6 py-3 text-end">
                      {m.role !== "owner" && (
                        <button
                          className="text-xs text-red-600 hover:underline"
                          onClick={async () => { await api.removeMember(m.id); load(); }}
                        >
                          {t("members.remove")}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader><h2 className="font-semibold">{t("members.invite")}</h2></CardHeader>
            <CardContent className="space-y-3">
              <Input
                type="email"
                placeholder={t("members.email")}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
              <select
                value={role}
                onChange={(e) => setRole(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                {ASSIGNABLE_ROLES.map((r) => (
                  <option key={r} value={r}>{t(ROLE_LABELS[r])}</option>
                ))}
              </select>
              <Button className="w-full" onClick={invite} disabled={!email}>
                {t("members.inviteSubmit")}
              </Button>
              {message && <p className="text-sm text-green-700">{message}</p>}
              {error && <p className="text-sm text-red-600">{error}</p>}
            </CardContent>
          </Card>

          {invitations.length > 0 && (
            <Card>
              <CardHeader><h2 className="font-semibold">{t("members.pending")}</h2></CardHeader>
              <CardContent className="space-y-2">
                {invitations.map((inv) => (
                  <div key={inv.id} className="flex items-center justify-between text-sm">
                    <div>
                      <div>{inv.email}</div>
                      <div className="text-xs text-muted">{t(ROLE_LABELS[inv.role] ?? inv.role)}</div>
                    </div>
                    <button
                      className="text-xs text-red-600 hover:underline"
                      onClick={async () => { await api.revokeInvitation(inv.id); load(); }}
                    >
                      {t("members.revoke")}
                    </button>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </AppShell>
  );
}
