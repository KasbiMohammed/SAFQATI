"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n/LanguageProvider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";

interface Preview {
  company_name: string;
  role: string;
  email_masked: string;
}

function InviteContent() {
  const { t } = useI18n();
  const router = useRouter();
  const token = useSearchParams().get("token") || "";
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  useEffect(() => {
    if (!token) return;
    api.invitationPreview(token).then(setPreview).catch((e) => setError(e.message));
  }, [token]);

  const accept = async () => {
    try {
      await api.acceptInvitation(token);
      setDone(true);
      setTimeout(() => router.replace("/dashboard"), 1500);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("common.error"));
    }
  };

  return (
    <Card className="w-full max-w-md">
      <CardHeader>
        <h1 className="text-xl font-semibold">{t("members.title")}</h1>
      </CardHeader>
      <CardContent className="space-y-4">
        {error && <p className="text-sm text-red-600">{error}</p>}
        {done && <p className="text-sm text-green-700">OK</p>}
        {preview && !done && (
          <>
            <p className="text-sm text-slate-700">
              {preview.company_name} — {preview.role} ({preview.email_masked})
            </p>
            <Button className="w-full" onClick={accept}>
              {t("members.inviteSubmit")}
            </Button>
          </>
        )}
        {!preview && !error && <p className="text-sm text-muted">{t("common.loading")}</p>}
        <Link href="/login" className="block text-center text-sm text-primary hover:underline">
          {t("nav.login")}
        </Link>
      </CardContent>
    </Card>
  );
}

export default function InvitePage() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <Suspense>
        <InviteContent />
      </Suspense>
    </main>
  );
}
