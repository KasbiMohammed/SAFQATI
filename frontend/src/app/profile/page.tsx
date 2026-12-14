"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { api, ApiError, type CompanyFull } from "@/lib/api";
import { useI18n } from "@/lib/i18n/LanguageProvider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader } from "@/components/ui/card";

function ListEditor({
  label,
  values,
  onSave,
}: {
  label: string;
  values: string[];
  onSave: (items: string[]) => Promise<void>;
}) {
  const { t } = useI18n();
  const [items, setItems] = useState("");
  const [current, setCurrent] = useState<string[]>(values);

  useEffect(() => setCurrent(values), [values]);

  const save = async () => {
    const parsed = items
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const merged = Array.from(new Set([...current, ...parsed]));
    await onSave(merged);
    setCurrent(merged);
    setItems("");
  };

  return (
    <div>
      <label className="mb-1 block text-sm font-medium">{label}</label>
      <div className="flex flex-wrap gap-1">
        {current.map((v) => (
          <span
            key={v}
            className="rounded-full bg-blue-50 px-2 py-0.5 text-xs text-primary"
          >
            {v}
          </span>
        ))}
      </div>
      <div className="mt-2 flex gap-2">
        <Input
          value={items}
          onChange={(e) => setItems(e.target.value)}
          placeholder={t("profile.activityLabel") + " (séparés par des virgules)"}
        />
        <Button type="button" variant="secondary" onClick={save}>
          {t("common.save")}
        </Button>
      </div>
    </div>
  );
}

function Field({
  label,
  name,
  defaultValue,
  type = "text",
  target = "general",
  onSaved,
}: {
  label: string;
  name: string;
  defaultValue: string | number;
  type?: string;
  target?: "general" | "profile";
  onSaved: () => void;
}) {
  const [value, setValue] = useState(String(defaultValue ?? ""));
  const [saving, setSaving] = useState(false);

  const save = async () => {
    setSaving(true);
    try {
      const raw = value === "" ? null : value;
      const payload: Record<string, unknown> = {
        [name]: type === "number" && raw !== null ? Number(raw) : raw,
      };
      if (target === "general") await api.updateCompanyGeneral(payload);
      else await api.updateProfile(payload);
      onSaved();
    } catch {
      /* surfaced via reload; keep silent for compactness */
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <label className="mb-1 block text-sm font-medium">{label}</label>
      <div className="flex gap-2">
        <Input
          type={type}
          value={value}
          onChange={(e) => setValue(e.target.value)}
        />
        <Button type="button" variant="secondary" onClick={save} disabled={saving}>
          {saving ? "…" : "✓"}
        </Button>
      </div>
    </div>
  );
}

export default function ProfilePage() {
  const { t } = useI18n();
  const [data, setData] = useState<CompanyFull | null>(null);
  const [error, setError] = useState("");
  const [activityLabel, setActivityLabel] = useState("");
  const [refTitle, setRefTitle] = useState("");
  const [certName, setCertName] = useState("");

  const load = useCallback(() => {
    api.getCompany().then(setData).catch((e) => setError(e.message));
  }, []);

  useEffect(load, [load]);

  if (error) return <AppShell><p className="text-red-600">{error}</p></AppShell>;
  if (!data) return <AppShell><p>{t("common.loading")}</p></AppShell>;

  const { company, profile, activities, references, certifications } = data;

  return (
    <AppShell>
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-bold">{t("profile.title")}</h1>
        <div className="flex items-center gap-2 text-sm">
          <span className="text-muted">{t("dashboard.completeness")} :</span>
          <span className="font-semibold text-primary">{data.profile_completeness}%</span>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* General */}
        <Card>
          <CardHeader><h2 className="font-semibold">{t("profile.general")}</h2></CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <Field label={t("profile.name")} name="name" defaultValue={company.name} onSaved={load} />
            <Field label={t("profile.legalForm")} name="legal_form" defaultValue={company.legal_form ?? ""} onSaved={load} />
            <Field label={t("profile.ice")} name="ice" defaultValue={company.ice ?? ""} onSaved={load} />
            <Field label={t("profile.rc")} name="rc" defaultValue={company.rc ?? ""} onSaved={load} />
            <Field label={t("profile.city")} name="city" defaultValue={company.city ?? ""} onSaved={load} />
            <Field label={t("profile.region")} name="region" defaultValue={company.region ?? ""} onSaved={load} />
            <Field label={t("profile.phone")} name="phone" defaultValue={company.phone ?? ""} onSaved={load} />
            <Field label={t("profile.website")} name="website" defaultValue={company.website ?? ""} onSaved={load} />
          </CardContent>
        </Card>

        {/* Commercial */}
        <Card>
          <CardHeader><h2 className="font-semibold">{t("profile.commercial")}</h2></CardHeader>
          <CardContent className="space-y-4">
            <ListEditor
              label={t("profile.sectors")}
              values={profile?.sectors ?? []}
              onSave={async (items) => { await api.updateProfile({ sectors: items }); load(); }}
            />
            <ListEditor
              label={t("profile.geographicZones")}
              values={profile?.geographic_zones ?? []}
              onSave={async (items) => { await api.updateProfile({ geographic_zones: items }); load(); }}
            />
            <ListEditor
              label={t("profile.tenderTypes")}
              values={profile?.tender_types ?? []}
              onSave={async (items) => { await api.updateProfile({ tender_types: items }); load(); }}
            />
            <div className="grid grid-cols-2 gap-4">
              <Field label={t("profile.amountMin")} name="amount_min" type="number" target="profile" defaultValue={profile?.amount_min ?? ""} onSaved={load} />
              <Field label={t("profile.amountMax")} name="amount_max" type="number" target="profile" defaultValue={profile?.amount_max ?? ""} onSaved={load} />
            </div>
          </CardContent>
        </Card>

        {/* Technical */}
        <Card>
          <CardHeader><h2 className="font-semibold">{t("profile.technical")}</h2></CardHeader>
          <CardContent className="space-y-4">
            <Field label={t("profile.staffCount")} name="staff_count" type="number" target="profile" defaultValue={profile?.staff_count ?? ""} onSaved={load} />
            <Field label={t("profile.declaredRevenue")} name="declared_revenue" type="number" target="profile" defaultValue={profile?.declared_revenue ?? ""} onSaved={load} />
          </CardContent>
        </Card>

        {/* Activities */}
        <Card>
          <CardHeader><h2 className="font-semibold">{t("profile.activities")}</h2></CardHeader>
          <CardContent className="space-y-2">
            {activities.map((a) => (
              <div key={a.id} className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 text-sm">
                <span>{a.label}{a.sector ? ` — ${a.sector}` : ""}</span>
                <button className="text-xs text-red-600" onClick={async () => { await api.deleteActivity(a.id); load(); }}>
                  {t("profile.delete")}
                </button>
              </div>
            ))}
            <div className="flex gap-2">
              <Input value={activityLabel} onChange={(e) => setActivityLabel(e.target.value)} placeholder={t("profile.activityLabel")} />
              <Button type="button" variant="secondary" onClick={async () => {
                if (!activityLabel.trim()) return;
                await api.addActivity(activityLabel.trim());
                setActivityLabel(""); load();
              }}>{t("common.save")}</Button>
            </div>
          </CardContent>
        </Card>

        {/* References */}
        <Card>
          <CardHeader><h2 className="font-semibold">{t("profile.references")}</h2></CardHeader>
          <CardContent className="space-y-2">
            {references.map((r) => (
              <div key={r.id} className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 text-sm">
                <span>{r.title}{r.client_name ? ` — ${r.client_name}` : ""}{r.year ? ` (${r.year})` : ""}</span>
                <button className="text-xs text-red-600" onClick={async () => { await api.deleteReference(r.id); load(); }}>
                  {t("profile.delete")}
                </button>
              </div>
            ))}
            <div className="flex gap-2">
              <Input value={refTitle} onChange={(e) => setRefTitle(e.target.value)} placeholder={t("profile.refTitle")} />
              <Button type="button" variant="secondary" onClick={async () => {
                if (!refTitle.trim()) return;
                await api.addReference({ title: refTitle.trim() });
                setRefTitle(""); load();
              }}>{t("common.save")}</Button>
            </div>
          </CardContent>
        </Card>

        {/* Certifications */}
        <Card>
          <CardHeader><h2 className="font-semibold">{t("profile.certifications")}</h2></CardHeader>
          <CardContent className="space-y-2">
            {certifications.map((c) => (
              <div key={c.id} className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 text-sm">
                <span>{c.name}{c.issuer ? ` — ${c.issuer}` : ""}{c.expires_at ? ` (exp. ${c.expires_at})` : ""}</span>
                <button className="text-xs text-red-600" onClick={async () => { await api.deleteCertification(c.id); load(); }}>
                  {t("profile.delete")}
                </button>
              </div>
            ))}
            <div className="flex gap-2">
              <Input value={certName} onChange={(e) => setCertName(e.target.value)} placeholder={t("profile.certName")} />
              <Button type="button" variant="secondary" onClick={async () => {
                if (!certName.trim()) return;
                await api.addCertification({ name: certName.trim() });
                setCertName(""); load();
              }}>{t("common.save")}</Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
