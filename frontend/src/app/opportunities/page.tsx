"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { api, ApiError, type Opportunity, type OpportunityList } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Trash2 } from "lucide-react";
import { cn } from "@/lib/utils";

const STATUSES = [
  { value: "", label: "Tous" },
  { value: "new", label: "Nouvelles" },
  { value: "in_progress", label: "En cours" },
  { value: "submitted", label: "Offre déposée" },
  { value: "won", label: "Attribuées" },
  { value: "lost", label: "Perdues" },
  { value: "abandoned", label: "Abandonnées" },
];

const NEXT_ACTIONS: Record<string, { to: string; label: string }[]> = {
  new: [
    { to: "in_progress", label: "Étudier" },
    { to: "abandoned", label: "Abandonner" },
  ],
  in_progress: [
    { to: "submitted", label: "Marquer déposée" },
    { to: "abandoned", label: "Abandonner" },
  ],
  submitted: [
    { to: "won", label: "Attribuée ✓" },
    { to: "lost", label: "Perdue" },
  ],
};

const STATUS_BADGE: Record<string, string> = {
  new: "bg-blue-100 text-blue-700",
  in_progress: "bg-amber-100 text-amber-700",
  submitted: "bg-purple-100 text-purple-700",
  won: "bg-green-100 text-green-700",
  lost: "bg-red-100 text-red-700",
  abandoned: "bg-slate-100 text-slate-500",
};

export default function OpportunitiesPage() {
  const [data, setData] = useState<OpportunityList | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api
      .listOpportunities({ status: statusFilter || undefined, page })
      .then(setData)
      .catch((e) => setError(e.message));
  }, [statusFilter, page]);

  useEffect(load, [load]);

  const setStatus = async (opp: Opportunity, status: string) => {
    try {
      await api.updateOpportunity(opp.id, { status });
      load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Erreur");
    }
  };

  const remove = async (opp: Opportunity) => {
    if (!confirm("Retirer cette opportunité du suivi ?")) return;
    await api.deleteOpportunity(opp.id);
    load();
  };

  return (
    <AppShell>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-bold">Opportunités</h1>
        <div className="flex gap-2">
          {STATUSES.map((s) => (
            <button
              key={s.value}
              onClick={() => { setStatusFilter(s.value); setPage(1); }}
              className={cn(
                "rounded-full px-3 py-1 text-sm",
                statusFilter === s.value
                  ? "bg-primary text-white"
                  : "bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50"
              )}
            >
              {s.label}
            </button>
          ))}
        </div>
      </div>
      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}

      {!data ? (
        <p className="text-muted">Chargement…</p>
      ) : data.items.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center">
            <p className="text-muted">
              Aucune opportunité {statusFilter ? "dans ce statut" : "pour le moment"}.
            </p>
            <p className="mt-2 text-sm text-muted">
              Depuis la fiche d'un marché, cliquez sur « Suivre ce marché » pour démarrer le suivi.
            </p>
            <Link href="/tenders" className="mt-4 inline-block text-sm text-primary underline">
              Parcourir les marchés →
            </Link>
          </CardContent>
        </Card>
      ) : (
        <>
          <div className="space-y-3">
            {data.items.map((opp) => (
              <Card key={opp.id}>
                <CardContent className="flex flex-wrap items-center gap-4 py-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <Link
                        href={`/tenders/${opp.tender.id}`}
                        className="truncate font-medium text-primary hover:underline"
                      >
                        {opp.tender.object}
                      </Link>
                      <span className={cn("rounded-full px-2 py-0.5 text-xs", STATUS_BADGE[opp.status] ?? STATUS_BADGE.new)}>
                        {STATUSES.find((s) => s.value === opp.status)?.label ?? opp.status}
                      </span>
                    </div>
                    <p className="mt-0.5 truncate text-sm text-muted">
                      {opp.tender.reference && <span className="font-mono">{opp.tender.reference} · </span>}
                      {opp.tender.buyer_name ?? "—"}
                      {opp.tender.deadline &&
                        ` · échéance ${new Date(opp.tender.deadline).toLocaleDateString("fr-MA")}`}
                      {opp.amount != null && ` · ${opp.amount.toLocaleString("fr-MA")} DH`}
                    </p>
                    {opp.notes && <p className="mt-1 text-xs text-muted italic">« {opp.notes} »</p>}
                  </div>
                  <div className="flex items-center gap-2">
                    {(NEXT_ACTIONS[opp.status] ?? []).map((a) => (
                      <Button key={a.to} variant="secondary" onClick={() => setStatus(opp, a.to)}>
                        {a.label}
                      </Button>
                    ))}
                    <button
                      onClick={() => remove(opp)}
                      className="rounded-lg p-2 text-slate-400 hover:bg-red-50 hover:text-red-600"
                      aria-label="Supprimer"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
          {data.pages > 1 && (
            <div className="mt-4 flex items-center justify-center gap-2">
              <Button variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>←</Button>
              <span className="text-sm text-muted">{page} / {data.pages}</span>
              <Button variant="secondary" disabled={page >= data.pages} onClick={() => setPage(page + 1)}>→</Button>
            </div>
          )}
        </>
      )}
    </AppShell>
  );
}
