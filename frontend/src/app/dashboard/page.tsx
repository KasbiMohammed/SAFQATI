"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type AuthResponse } from "@/lib/api";
import { useI18n } from "@/lib/i18n/LanguageProvider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";

export default function DashboardPage() {
  const { t } = useI18n();
  const router = useRouter();
  const [auth, setAuth] = useState<AuthResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .me()
      .then(setAuth)
      .catch(() => router.replace("/login"))
      .finally(() => setLoading(false));
  }, [router]);

  const logout = async () => {
    await api.logout();
    router.replace("/");
  };

  if (loading) return <main className="p-10">{t("common.loading")}</main>;
  if (!auth) return null;

  return (
    <main className="min-h-screen bg-slate-50">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
        <span className="text-xl font-bold text-primary">{t("app.name")}</span>
        <nav className="flex items-center gap-3">
          <LanguageSwitcher />
          <span className="text-sm text-slate-600">
            {t("dashboard.welcome")}, {auth.user.full_name}
            {auth.company ? ` — ${auth.company.name}` : ""}
          </span>
          <Button variant="secondary" onClick={logout}>
            {t("nav.logout")}
          </Button>
        </nav>
      </header>
      <section className="mx-auto max-w-6xl px-6 py-8">
        <h1 className="text-2xl font-bold">{t("dashboard.title")}</h1>
        <Card className="mt-6">
          <CardHeader>
            <h2 className="font-semibold">{t("dashboard.title")}</h2>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-muted">{t("dashboard.empty")}</p>
          </CardContent>
        </Card>
      </section>
    </main>
  );
}
