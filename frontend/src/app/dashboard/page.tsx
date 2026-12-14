"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { api, type DashboardSummary } from "@/lib/api";
import { useI18n } from "@/lib/i18n/LanguageProvider";
import { Card, CardContent, CardHeader } from "@/components/ui/card";

function KpiCard({ label, value }: { label: string; value: number | string }) {
  return (
    <Card>
      <CardContent className="py-4">
        <div className="text-2xl font-bold text-slate-900">{value}</div>
        <div className="mt-1 text-sm text-muted">{label}</div>
      </CardContent>
    </Card>
  );
}

export default function DashboardPage() {
  const { t } = useI18n();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    api
      .dashboardSummary()
      .then(setSummary)
      .catch(() => setError(true));
  }, []);

  return (
    <AppShell>
      <h1 className="text-2xl font-bold">{t("dashboard.title")}</h1>

      {error && <p className="mt-4 text-sm text-red-600">{t("common.error")}</p>}

      {!summary ? (
        <p className="mt-6 text-muted">{t("common.loading")}</p>
      ) : (
        <div className="mt-6 space-y-6">
          {/* Profile health */}
          <Card>
            <CardHeader>
              <h2 className="font-semibold">{t("dashboard.completeness")}</h2>
            </CardHeader>
            <CardContent>
              <div className="flex items-center gap-4">
                <div className="h-3 flex-1 overflow-hidden rounded-full bg-slate-200">
                  <div
                    className="h-full rounded-full bg-primary transition-all"
                    style={{ width: `${summary.profile_completeness}%` }}
                  />
                </div>
                <span className="text-sm font-medium">{summary.profile_completeness}%</span>
              </div>
              <p className="mt-2 text-xs text-muted">
                {t("dashboard.completeness")} — {t("dashboard.empty")}
              </p>
            </CardContent>
          </Card>

          {/* KPIs from real data */}
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <KpiCard label={t("dashboard.members")} value={summary.members_count} />
            <KpiCard label={t("dashboard.activities")} value={summary.profile.activities_count} />
            <KpiCard label={t("dashboard.references")} value={summary.profile.references_count} />
            <KpiCard label={t("dashboard.certifications")} value={summary.profile.certifications_count} />
          </div>

          {/* Tenders / opportunities — Phase 3/5, honest zeros */}
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <KpiCard label={t("dashboard.tenders_total")} value={summary.tenders.total} />
            <KpiCard label={t("dashboard.tenders_new")} value={summary.tenders.new} />
            <KpiCard label={t("dashboard.tenders_matched")} value={summary.tenders.matched} />
            <KpiCard label={t("dashboard.deadlines_soon")} value={summary.tenders.deadlines_soon} />
          </div>
          <p className="text-xs text-muted">{t("dashboard.coming_soon")}</p>
        </div>
      )}
    </AppShell>
  );
}
