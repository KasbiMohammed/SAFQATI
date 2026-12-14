"use client";

import { useI18n } from "@/lib/i18n/LanguageProvider";
import type { Locale } from "@/lib/i18n/dictionaries";
import { cn } from "@/lib/utils";

const LOCALES: { value: Locale; label: string }[] = [
  { value: "fr", label: "FR" },
  { value: "ar", label: "ع" },
];

export function LanguageSwitcher() {
  const { locale, setLocale } = useI18n();
  return (
    <div className="flex items-center gap-1 rounded-lg border border-slate-200 p-1 text-xs">
      {LOCALES.map((l) => (
        <button
          key={l.value}
          type="button"
          onClick={() => setLocale(l.value)}
          className={cn(
            "rounded-md px-2 py-1 font-medium transition-colors",
            locale === l.value ? "bg-primary text-white" : "text-slate-500 hover:bg-slate-100"
          )}
          aria-label={`Switch to ${l.label}`}
        >
          {l.label}
        </button>
      ))}
    </div>
  );
}
