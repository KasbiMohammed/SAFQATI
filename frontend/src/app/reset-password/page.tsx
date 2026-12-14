"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n/LanguageProvider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";

const schema = z.object({ new_password: z.string().min(10) });
type FormValues = z.infer<typeof schema>;

function ResetPasswordForm() {
  const { t } = useI18n();
  const router = useRouter();
  const params = useSearchParams();
  const token = params.get("token") || "";
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const {
    register,
    handleSubmit,
    formState: { isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) });

  const onSubmit = async (values: FormValues) => {
    setError("");
    try {
      await api.resetPassword(token, values.new_password);
      setDone(true);
      setTimeout(() => router.replace("/login"), 2000);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Error");
    }
  };

  return (
    <Card className="w-full max-w-md">
      <CardHeader>
        <h1 className="text-xl font-semibold">{t("auth.reset.title")}</h1>
      </CardHeader>
      <CardContent>
        {done ? (
          <p className="text-sm text-green-700">{t("auth.reset.success")}</p>
        ) : (
          <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-4">
            <div>
              <label htmlFor="new_password" className="mb-1 block text-sm font-medium">
                {t("auth.reset.newPassword")}
              </label>
              <Input
                id="new_password"
                type="password"
                autoComplete="new-password"
                {...register("new_password")}
              />
            </div>
            {error && <p className="text-sm text-red-600">{error}</p>}
            <Button type="submit" disabled={isSubmitting || !token}>
              {t("auth.reset.submit")}
            </Button>
          </form>
        )}
        <Link href="/login" className="mt-4 block text-center text-sm text-primary hover:underline">
          {t("nav.login")}
        </Link>
      </CardContent>
    </Card>
  );
}

export default function ResetPasswordPage() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <div className="absolute end-4 top-4">
        <LanguageSwitcher />
      </div>
      <Suspense>
        <ResetPasswordForm />
      </Suspense>
    </main>
  );
}
