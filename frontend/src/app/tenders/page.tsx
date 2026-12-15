"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { api, ApiError, type SavedSearch, type Tender, type TenderList } from "@/lib/api";
import { useI18n } from "@/lib/i18n/LanguageProvider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent } from "@/components/ui/card";
import { Star, Upload, Search, Save, Bell, BellOff, Trash2 } from "lucide-react";
import { cn } from "@/lib/utils";

const STATUS_STYLES: Record<string, string> = {
  open: "bg-green-100 text-green-700",
  closed: "bg-slate-100 text-slate-600",
  awarded: "bg-blue-100 text-blue-700",
  cancelled: "bg-red-100 text-red-700",
  unknown: "bg-amber-100 text-amber-700",
};

const PAGE_SIZE = 20;

export default function TendersPage() {
  const { t } = useI18n();
  const [data, setData] = useState<TenderList | null>(null);
  const [filters, setFilters] = useState({
    q: "",
    region: "",
    nature: "",
    procedure_type: "",
    status: "",
    amount_min: "",
    amount_max: "",
    deadline_from: "",
    deadline_to: "",
  });
  const [page, setPage] = useState(1);
  const [favoritesOnly, setFavoritesOnly] = useState(false);
  const [error, setError] = useState("");
  const [importMsg, setImportMsg] = useState("");
  const [savedSearches, setSavedSearches] = useState<SavedSearch[]>([]);
  const [showSaveForm, setShowSaveForm] = useState(false);
  const [ssName, setSsName] = useState("");
  const [ssAlert, setSsAlert] = useState(false);
  const [ssMsg, setSsMsg] = useState("");

  const loadSaved = useCallback(() => {
    api.listSavedSearches().then(setSavedSearches).catch(() => {});
  }, []);

  useEffect(loadSaved, [loadSaved]);

  const load = useCallback(() => {
    const params: Record<string, string | number | boolean | undefined> = {
      page,
      page_size: PAGE_SIZE,
      sort: "deadline_asc",
      favorites_only: favoritesOnly || undefined,
    };
    Object.entries(filters).forEach(([k, v]) => {
      if (v) params[k] = v;
    });
    api
      .searchTenders(params)
      .then(setData)
      .catch((e) => setError(e.message));
  }, [filters, page, favoritesOnly]);

  useEffect(() => {
    const timer = setTimeout(load, 300); // debounce
    return () => clearTimeout(timer);
  }, [load]);

  const toggleFav = async (tender: Tender) => {
    await api.toggleFavorite(tender.id, !tender.is_favorite);
    load();
  };

  const onImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setImportMsg("");
    try {
      const res = await api.importTendersCsv(file);
      setImportMsg(
        `${res.created} importés, ${res.duplicates} doublons, ${res.updated} mis à jour, ${res.errors} erreurs`
      );
      load();
    } catch (err) {
      setImportMsg(err instanceof ApiError ? err.message : t("common.error"));
    }
    e.target.value = "";
  };

  const set = (key: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    setPage(1);
    setFilters((f) => ({ ...f, [key]: e.target.value }));
  };

  const hasFilters = Object.values(filters).some((v) => v !== "");

  const saveSearch = async () => {
    if (!ssName.trim()) return;
    setSsMsg("");
    const payload: Record<string, unknown> = {};
    Object.entries(filters).forEach(([k, v]) => {
      if (!v) return;
      payload[k] = k === "amount_min" || k === "amount_max" ? parseInt(v, 10) : v;
    });
    try {
      await api.createSavedSearch(ssName.trim(), payload, ssAlert);
      setShowSaveForm(false);
      setSsName("");
      setSsAlert(false);
      setSsMsg("Recherche sauvegardée ✓");
      loadSaved();
    } catch (e) {
      setSsMsg(e instanceof ApiError ? e.message : t("common.error"));
    }
  };

  const applySaved = (ss: SavedSearch) => {
    const next: Record<string, string> = {};
    Object.keys(filters).forEach((k) => {
      const v = ss.filters[k];
      next[k] = v === undefined || v === null ? "" : String(v);
    });
    setFilters((f) => ({ ...f, ...next }));
    setPage(1);
  };

  const toggleAlert = async (ss: SavedSearch) => {
    try {
      await api.updateSavedSearch(ss.id, { is_alert_enabled: !ss.is_alert_enabled });
      loadSaved();
    } catch (e) {
      setSsMsg(e instanceof ApiError ? e.message : t("common.error"));
    }
  };

  const removeSaved = async (ss: SavedSearch) => {
    if (!confirm(`Supprimer la recherche « ${ss.name} » ?`)) return;
    await api.deleteSavedSearch(ss.id).catch(() => {});
    loadSaved();
  };

  return (
    <AppShell>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-bold">{t("nav.tenders")}</h1>
        <div className="flex items-center gap-3">
          <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm hover:bg-slate-50">
            <Upload className="h-4 w-4" />
            Import CSV
            <input type="file" accept=".csv" className="hidden" onChange={onImport} />
          </label>
          <Button
            variant="secondary"
            disabled={!hasFilters}
            title={hasFilters ? "Sauvegarder les filtres actuels" : "Définissez d'abord des filtres"}
            onClick={() => setShowSaveForm((v) => !v)}
          >
            <Save className="h-4 w-4" /> Sauvegarder
          </Button>
          <Button
            variant={favoritesOnly ? "primary" : "secondary"}
            onClick={() => { setFavoritesOnly(!favoritesOnly); setPage(1); }}
          >
            ★ {t("nav.tenders")}
          </Button>
        </div>
      </div>
      {importMsg && <p className="mb-4 text-sm text-slate-700">{importMsg}</p>}
      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}
      {ssMsg && <p className="mb-4 text-sm text-slate-700">{ssMsg}</p>}

      {/* Save search form */}
      {showSaveForm && (
        <Card className="mb-4">
          <CardContent className="flex flex-wrap items-center gap-3 py-4">
            <Input
              className="max-w-xs"
              placeholder="Nom de la recherche…"
              value={ssName}
              onChange={(e) => setSsName(e.target.value)}
            />
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={ssAlert}
                onChange={(e) => setSsAlert(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300"
              />
              <Bell className="h-4 w-4 text-slate-500" />
              Alerter les nouveaux marchés correspondants
            </label>
            <Button onClick={saveSearch} disabled={!ssName.trim()}>
              Enregistrer
            </Button>
            <Button variant="ghost" onClick={() => setShowSaveForm(false)}>
              Annuler
            </Button>
          </CardContent>
        </Card>
      )}

      {/* Saved searches */}
      {savedSearches.length > 0 && (
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium uppercase text-muted">Recherches sauvegardées :</span>
          {savedSearches.map((ss) => (
            <span
              key={ss.id}
              className="inline-flex items-center gap-1 rounded-full bg-white py-1 ps-3 pe-1 text-sm ring-1 ring-slate-200"
            >
              <button onClick={() => applySaved(ss)} className="hover:text-primary" title="Appliquer ces filtres">
                {ss.name}
              </button>
              <button
                onClick={() => toggleAlert(ss)}
                className={ss.is_alert_enabled ? "p-1 text-amber-500" : "p-1 text-slate-300 hover:text-amber-400"}
                title={ss.is_alert_enabled ? "Alertes activées — cliquer pour désactiver" : "Activer les alertes"}
                aria-label="Toggle alert"
              >
                {ss.is_alert_enabled ? <Bell className="h-3.5 w-3.5" /> : <BellOff className="h-3.5 w-3.5" />}
              </button>
              <button
                onClick={() => removeSaved(ss)}
                className="p-1 text-slate-300 hover:text-red-500"
                aria-label="Supprimer"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </span>
          ))}
        </div>
      )}

      {/* Filters */}
      <Card className="mb-4">
        <CardContent className="grid gap-3 py-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="relative sm:col-span-2">
            <Search className="absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <Input
              className="ps-9"
              placeholder="Recherche (objet, organisme, référence)…"
              value={filters.q}
              onChange={set("q")}
            />
          </div>
          <Input placeholder="Région" value={filters.region} onChange={set("region")} />
          <select className="rounded-lg border border-slate-300 px-3 py-2 text-sm" value={filters.nature} onChange={set("nature")}>
            <option value="">Nature…</option>
            <option value="travaux">Travaux</option>
            <option value="fournitures">Fournitures</option>
            <option value="services">Services</option>
          </select>
          <select className="rounded-lg border border-slate-300 px-3 py-2 text-sm" value={filters.procedure_type} onChange={set("procedure_type")}>
            <option value="">Procédure…</option>
            <option value="appel_d_offres_ouvert">AO ouvert</option>
            <option value="appel_d_offres_rest_reint">AO restreint</option>
            <option value="concours">Concours</option>
            <option value="marche_negocie">Marché négocié</option>
            <option value="consultation">Consultation</option>
          </select>
          <select className="rounded-lg border border-slate-300 px-3 py-2 text-sm" value={filters.status} onChange={set("status")}>
            <option value="">Statut…</option>
            <option value="open">Ouvert</option>
            <option value="closed">Clôturé</option>
            <option value="awarded">Attribué</option>
            <option value="cancelled">Annulé</option>
          </select>
          <Input type="number" placeholder="Montant min (MAD)" value={filters.amount_min} onChange={set("amount_min")} />
          <Input type="number" placeholder="Montant max (MAD)" value={filters.amount_max} onChange={set("amount_max")} />
          <Input type="date" value={filters.deadline_from} onChange={set("deadline_from")} title="Échéance à partir du" />
          <Input type="date" value={filters.deadline_to} onChange={set("deadline_to")} title="Échéance jusqu'au" />
        </CardContent>
      </Card>

      {/* Results */}
      {!data ? (
        <p className="text-muted">{t("common.loading")}</p>
      ) : (
        <>
          <p className="mb-3 text-sm text-muted">
            {data.total} résultat{data.total > 1 ? "s" : ""}
          </p>
          <Card>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-100 text-xs uppercase text-muted">
                    <th className="px-4 py-3 text-start font-medium">Réf.</th>
                    <th className="px-4 py-3 text-start font-medium">Objet</th>
                    <th className="px-4 py-3 text-start font-medium">Organisme</th>
                    <th className="px-4 py-3 text-start font-medium">Région</th>
                    <th className="px-4 py-3 text-start font-medium">Échéance</th>
                    <th className="px-4 py-3 text-end font-medium">Montant</th>
                    <th className="px-4 py-3 text-start font-medium">Statut</th>
                    <th className="px-4 py-3" />
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((item) => (
                    <tr key={item.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50">
                      <td className="px-4 py-3 font-mono text-xs">{item.reference ?? "—"}</td>
                      <td className="max-w-md px-4 py-3">
                        <Link href={`/tenders/${item.id}`} className="block truncate font-medium text-primary hover:underline" title={item.object}>
                          {item.object}
                        </Link>
                        {item.is_demo && (
                          <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] text-amber-700">démo</span>
                        )}
                      </td>
                      <td className="max-w-xs truncate px-4 py-3">{item.buyer_name ?? "—"}</td>
                      <td className="px-4 py-3">{item.region ?? "—"}</td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        {item.deadline ? new Date(item.deadline).toLocaleDateString() : "—"}
                      </td>
                      <td className="px-4 py-3 text-end whitespace-nowrap">
                        {item.estimated_amount
                          ? `${item.estimated_amount.toLocaleString("fr-MA")} DH`
                          : "—"}
                      </td>
                      <td className="px-4 py-3">
                        <span className={cn("rounded-full px-2 py-0.5 text-xs", STATUS_STYLES[item.status] ?? STATUS_STYLES.unknown)}>
                          {item.status}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-center">
                        <button
                          onClick={() => toggleFav(item)}
                          aria-label="favorite"
                          className={cn("text-lg", item.is_favorite ? "text-amber-500" : "text-slate-300 hover:text-amber-400")}
                        >
                          ★
                        </button>
                      </td>
                    </tr>
                  ))}
                  {data.items.length === 0 && (
                    <tr>
                      <td colSpan={8} className="px-4 py-10 text-center text-muted">
                        Aucun marché ne correspond à ces critères.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </Card>

          {/* Pagination */}
          {data.pages > 1 && (
            <div className="mt-4 flex items-center justify-center gap-2">
              <Button variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                ←
              </Button>
              <span className="text-sm text-muted">
                {page} / {data.pages}
              </span>
              <Button variant="secondary" disabled={page >= data.pages} onClick={() => setPage(page + 1)}>
                →
              </Button>
            </div>
          )}
        </>
      )}
    </AppShell>
  );
}
