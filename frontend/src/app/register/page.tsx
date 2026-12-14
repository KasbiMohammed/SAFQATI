"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n/LanguageProvider";
import type { Locale } from "@/lib/i18n/dictionaries";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { cn } from "@/lib/utils";

const schema = z.object({
  full_name: z.string().min(2),
  email: z.string().email(),
  password: z.string().min(10),
  company_name: z.string().min(2),
  company_type: z.enum(["company", "individual"]),
});

type FormValues = z.infer<typeof schema>;

export default function RegisterPage() {
  const { t, locale } = useI18n();
  const router = useRouter();
  const [serverError, setServerError] = useState("");
  const [companyType, setCompanyType] = useState<"company" | "individual">("company");
  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { company_type: "company" },
  });

  const onSubmit = async (values: FormValues) => {
    setServerError("");
    try {
      await api.register({ ...values, locale: locale as Locale });
      router.replace("/dashboard");
    } catch (e) {
      setServerError(e instanceof ApiError ? e.message : t("auth.register.error"));
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10">
      <div className="absolute end-4 top-4">
        <LanguageSwitcher />
      </div>
      <Card className="w-full max-w-lg">
        <CardHeader>
          <h1 className="text-xl font-semibold">{t("auth.register.title")}</h1>
          <p className="text-sm text-muted">{t("auth.register.subtitle")}</p>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-4">
            <div>
              <label htmlFor="full_name" className="mb-1 block text-sm font-medium">
                {t("auth.register.fullName")}
              </label>
              <Input id="full_name" autoComplete="name" {...register("full_name")} />
            </div>
            <div>
              <label htmlFor="email" className="mb-1 block text-sm font-medium">
                {t("auth.register.email")}
              </label>
              <Input id="email" type="email" autoComplete="email" {...register("email")} />
              {errors.email && <p className="mt-1 text-xs text-red-600">{errors.email.message}</p>}
            </div>
            <div>
              <label htmlFor="password" className="mb-1 block text-sm font-medium">
                {t("auth.register.password")}
              </label>
              <Input
                id="password"
                type="password"
                autoComplete="new-password"
                {...register("password")}
              />
              {errors.password && (
                <p className="mt-1 text-xs text-red-600">{errors.password.message}</p>
              )}
            </div>
            <div>
              <label htmlFor="company_name" className="mb-1 block text-sm font-medium">
                {t("auth.register.companyName")}
              </label>
              <Input id="company_name" {...register("company_name")} />
            </div>
            <fieldset>
              <legend className="mb-1 text-sm font-medium">{t("auth.register.companyType")}</legend>
              <div className="flex gap-2">
                {(["company", "individual"] as const).map((ct) => (
                  <button
                    key={ct}
                    type="button"
                    onClick={() => {
                      setCompanyType(ct);
                      setValue("company_type", ct, { shouldValidate: true });
                    }}
                    className={cn(
                      "flex-1 rounded-lg border px-3 py-2 text-sm",
                      companyType === ct
                        ? "border-primary bg-blue-50 text-primary"
                        : "border-slate-300 text-slate-600"
                    )}
                  >
                    {ct === "company" ? t("auth.register.typeCompany") : t("auth.register.typeIndividual")}
                  </button>
                ))}
              </div>
            </fieldset>
            {serverError && <p className="text-sm text-red-600">{serverError}</p>}
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? t("common.loading") : t("auth.register.submit")}
            </Button>
            <p className="text-center text-sm text-muted">
              {t("nav.login")}{" "}
              <Link href="/login" className="text-primary hover:underline">
                /login
              </Link>
            </p>
          </form>
        </CardContent>
      </Card>
    </main>
  );
}
