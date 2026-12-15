"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import {
  api,
  ApiError,
  type Analysis,
  type MatchResult,
  type TenderDetail,
} from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { ArrowLeft, Briefcase, FileUp, AlertTriangle } from "lucide-react";
import { cn } from "@/lib/utils";

const STATUS_STYLES: Record<string, string> = {
  open: "bg-green-100 text-green-700",
  closed: "bg-slate-100 text-slate-600",
  awarded: "bg-blue-100 text-blue-700",
  cancelled: "bg-red-100 text-red-700",
  unknown: "bg-amber-100 text-amber-700",
};

function scoreColor(score: number): string {
  if (score >= 70) return "bg-green-500";
  if (score >= 40) return "bg-amber-500";
  return "bg-slate-300";
}

function fmtMAD(n: number | null | undefined): string {
  return n != null ? `${n.toLocaleString("fr-MA")} DH` : "—";
}

function Field({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs uppercase text-muted">{label}</dt>
      <dd className="mt-0.5 text-sm">{value ?? "—"}</dd>
    </div>
  );
}

export default function TenderDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [tender, setTender] = useState<TenderDetail | null>(null);
  const [match, setMatch] = useState<MatchResult | null>(null);
  const [matchError, setMatchError] = useState("");
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const [error, setError] = useState("");
  const [tracking, setTracking] = useState<"idle" | "done" | "exists">("idle");

  useEffect(() => {
    api
      .getTender(id)
      .then(setTender)
      .catch((e) => setError(e.message));
    api
      .tenderMatch(id)
      .then(setMatch)
      .catch((e) => setMatchError(e.message));
  }, [id]);

  const trackTender = async () => {
    try {
      await api.createOpportunity(id);
      setTracking("done");
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) setTracking("exists");
      else setError(e instanceof Error ? e.message : "Erreur");
    }
  };

  const onUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadError("");
    try {
      const created = await api.uploadAnalysis(file, id);
      const full = await api.getAnalysis(created.id);
      setAnalysis(full);
    } catch (err) {
      setUploadError(err instanceof ApiError ? err.message : "Erreur lors de l'analyse");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  if (error) {
    return (
      <AppShell>
        <p className="text-red-600">{error}</p>
        <Link href="/tenders" className="mt-4 inline-block text-sm text-primary">
          ← Retour aux marchés
        </Link>
      </AppShell>
    );
  }
  if (!tender) {
    return (
      <AppShell>
        <p className="text-muted">Chargement…</p>
      </AppShell>
    );
  }

  const result = analysis?.result as
    | {
        summary?: string;
        participation_conditions?: string[];
        warnings?: string[];
        questions?: string[];
        page_count?: number;
        citations_rejected?: number;
      }
    | null
    | undefined;

  return (
    <AppShell>
      <Link href="/tenders" className="mb-4 inline-flex items-center gap-1 text-sm text-muted hover:text-slate-700">
        <ArrowLeft className="h-4 w-4 rtl:rotate-180" /> Retour aux marchés
      </Link>

      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold">{tender.object}</h1>
            {tender.is_demo && (
              <span className="rounded bg-amber-100 px-2 py-0.5 text-xs text-amber-700">démo</span>
            )}
          </div>
          <p className="mt-1 text-sm text-muted">
            {tender.reference && <span className="font-mono">{tender.reference} · </span>}
            {tender.buyer_name ?? "Acheteur non renseigné"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {tracking === "idle" && (
            <Button variant="secondary" onClick={trackTender}>
              <Briefcase className="h-4 w-4" /> Suivre ce marché
            </Button>
          )}
          {(tracking === "done" || tracking === "exists") && (
            <Link href="/opportunities" className="text-sm text-primary underline">
              {tracking === "done" ? "Ajouté au suivi ✓ — voir les opportunités" : "Déjà suivi — voir les opportunités"}
            </Link>
          )}
          <span className={cn("rounded-full px-3 py-1 text-sm", STATUS_STYLES[tender.status] ?? STATUS_STYLES.unknown)}>
            {tender.status}
          </span>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        {/* Details */}
        <Card className="lg:col-span-2">
          <CardContent className="py-5">
            <h2 className="mb-4 text-lg font-semibold">Détails du marché</h2>
            <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <Field label="Nature" value={tender.nature} />
              <Field label="Procédure" value={tender.procedure_type} />
              <Field label="Région" value={tender.region} />
              <Field label="Ville / lieu" value={tender.execution_location ?? tender.city} />
              <Field label="Publication" value={tender.publication_date ? new Date(tender.publication_date).toLocaleDateString("fr-MA") : null} />
              <Field label="Échéance" value={tender.deadline ? new Date(tender.deadline).toLocaleString("fr-MA") : null} />
              <Field label="Montant estimé" value={fmtMAD(tender.estimated_amount)} />
              <Field label="Caution provisoire" value={fmtMAD(tender.provisional_guarantee)} />
              <Field label="Caution définitive" value={tender.final_guarantee_pct != null ? `${tender.final_guarantee_pct} %` : null} />
              <Field label="Retenue de garantie" value={tender.retention_pct != null ? `${tender.retention_pct} %` : null} />
              <Field label="Durée d'exécution" value={tender.execution_duration_days != null ? `${tender.execution_duration_days} jours` : null} />
              <Field
                label="Source"
                value={
                  tender.source_url ? (
                    <a href={tender.source_url} target="_blank" rel="noreferrer" className="text-primary underline">
                      Voir la source
                    </a>
                  ) : null
                }
              />
            </dl>
            {tender.documents_meta?.length > 0 && (
              <div className="mt-4">
                <p className="text-xs uppercase text-muted">Pièces</p>
                <ul className="mt-1 list-inside list-disc text-sm">
                  {tender.documents_meta.map((d, i) => (
                    <li key={i}>{d}</li>
                  ))}
                </ul>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Match */}
        <Card>
          <CardContent className="py-5">
            <h2 className="mb-4 text-lg font-semibold">Adéquation avec votre profil</h2>
            {matchError ? (
              <p className="text-sm text-muted">{matchError}</p>
            ) : !match ? (
              <p className="text-sm text-muted">Calcul en cours…</p>
            ) : (
              <>
                <div className="mb-2 flex items-end justify-between">
                  <span className="text-3xl font-bold">{Math.round(match.global_score)}</span>
                  <span className="text-sm text-muted">/ 100</span>
                </div>
                <div className="mb-4 h-2 rounded-full bg-slate-100">
                  <div
                    className={cn("h-2 rounded-full transition-all", scoreColor(match.global_score))}
                    style={{ width: `${Math.min(100, match.global_score)}%` }}
                  />
                </div>
                <ul className="space-y-3">
                  {match.criteria.map((c) => (
                    <li key={c.name}>
                      <div className="flex items-center justify-between text-sm">
                        <span>{c.name}</span>
                        <span className="font-medium">{Math.round(c.score)}</span>
                      </div>
                      <div className="mt-1 h-1.5 rounded-full bg-slate-100">
                        <div
                          className={cn("h-1.5 rounded-full", scoreColor(c.score))}
                          style={{ width: `${Math.min(100, c.score)}%` }}
                        />
                      </div>
                      <p className="mt-0.5 text-xs text-muted">{c.detail}</p>
                    </li>
                  ))}
                </ul>
                {match.missing_info.length > 0 && (
                  <div className="mt-4 rounded-lg bg-amber-50 p-3 text-xs text-amber-800">
                    <p className="mb-1 font-medium">Informations manquantes dans votre profil :</p>
                    <ul className="list-inside list-disc">
                      {match.missing_info.map((m, i) => (
                        <li key={i}>{m}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <p className="mt-4 text-[11px] leading-snug text-muted">{match.disclaimer}</p>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {/* CPS analysis */}
      <Card className="mt-4">
        <CardContent className="py-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold">Analyse du Cahier des Prescriptions (CPS)</h2>
              <p className="text-sm text-muted">
                Déposez le PDF du CPS : extraction des pièces exigées, conditions, dates et montants
                avec citations vérifiables.
              </p>
            </div>
            <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm hover:bg-slate-50">
              <FileUp className="h-4 w-4" />
              {uploading ? "Analyse en cours…" : "Analyser un PDF"}
              <input
                type="file"
                accept="application/pdf,.pdf"
                className="hidden"
                disabled={uploading}
                onChange={onUpload}
              />
            </label>
          </div>
          {uploadError && <p className="mb-3 text-sm text-red-600">{uploadError}</p>}

          {analysis && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-3 text-sm">
                <span
                  className={cn(
                    "rounded-full px-3 py-1 text-xs font-medium",
                    analysis.status === "completed"
                      ? "bg-green-100 text-green-700"
                      : analysis.status === "failed"
                        ? "bg-red-100 text-red-700"
                        : "bg-amber-100 text-amber-700"
                  )}
                >
                  {analysis.status}
                </span>
                <span className="text-muted">{analysis.original_filename}</span>
                {analysis.language_detected && <span className="text-muted">langue : {analysis.language_detected}</span>}
                {analysis.provider && <span className="text-muted">provider : {analysis.provider}</span>}
              </div>
              {analysis.error && <p className="text-sm text-red-600">{analysis.error}</p>}

              {analysis.status === "completed" && result?.summary && (
                <p className="rounded-lg bg-slate-50 p-4 text-sm leading-relaxed">{result.summary}</p>
              )}

              {(result?.warnings?.length ?? 0) > 0 && (
                <div className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
                  {result!.warnings!.map((w, i) => (
                    <p key={i} className="flex items-start gap-2">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> {w}
                    </p>
                  ))}
                </div>
              )}

              {(analysis.requirements?.length ?? 0) > 0 && (
                <div>
                  <h3 className="mb-2 text-sm font-semibold">
                    Exigences extraites ({analysis.requirements!.length})
                  </h3>
                  <ul className="space-y-2">
                    {analysis.requirements!.map((r) => (
                      <li key={r.id} className="rounded-lg border border-slate-100 p-3 text-sm">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-medium">{r.label}</span>
                          {r.value && <span className="text-muted">— {r.value}</span>}
                          <span className="ms-auto text-xs text-muted">
                            {r.category}
                            {r.page != null && ` · p.${r.page}`}
                            {r.is_interpretation && " · interprété"}
                          </span>
                        </div>
                        {r.excerpt && (
                          <blockquote className="mt-1 border-s-2 border-slate-200 ps-3 text-xs italic text-muted">
                            « {r.excerpt} »
                          </blockquote>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {(result?.questions?.length ?? 0) > 0 && (
                <div>
                  <h3 className="mb-2 text-sm font-semibold">Questions à vérifier</h3>
                  <ul className="list-inside list-disc text-sm text-muted">
                    {result!.questions!.map((q, i) => (
                      <li key={i}>{q}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </AppShell>
  );
}
