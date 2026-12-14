"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import {
  dictionaries,
  isRtl,
  type Dictionary,
  type Locale,
} from "./dictionaries";

const COOKIE_NAME = "safqati_locale";

interface I18nContextValue {
  locale: Locale;
  dir: "ltr" | "rtl";
  t: (key: string) => string;
  setLocale: (locale: Locale) => void;
}

const I18nContext = createContext<I18nContextValue | null>(null);

function readCookieLocale(): Locale | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(new RegExp(`(?:^|; )${COOKIE_NAME}=(fr|ar|en)`));
  return match ? (match[1] as Locale) : null;
}

export function LanguageProvider({
  initialLocale,
  children,
}: {
  initialLocale: Locale;
  children: ReactNode;
}) {
  const [locale, setLocaleState] = useState<Locale>(initialLocale);
  const [dict, setDict] = useState<Dictionary>(dictionaries[initialLocale] || dictionaries.fr);

  useEffect(() => {
    const stored = readCookieLocale();
    if (stored && stored !== locale) {
      setLocaleState(stored);
      setDict(dictionaries[stored] || dictionaries.fr);
      document.documentElement.lang = stored;
      document.documentElement.dir = isRtl(stored) ? "rtl" : "ltr";
    }
  }, [locale]);

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
    setDict(dictionaries[next] || dictionaries.fr);
    document.cookie = `${COOKIE_NAME}=${next};path=/;max-age=31536000;samesite=lax`;
    document.documentElement.lang = next;
    document.documentElement.dir = isRtl(next) ? "rtl" : "ltr";
  }, []);

  const t = useCallback(
    (key: string) => dict[key] ?? dictionaries.fr[key] ?? key,
    [dict]
  );

  return (
    <I18nContext.Provider value={{ locale, dir: isRtl(locale) ? "rtl" : "ltr", t, setLocale }}>
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used within LanguageProvider");
  return ctx;
}
