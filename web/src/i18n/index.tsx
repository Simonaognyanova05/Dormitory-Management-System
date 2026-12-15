import { SegmentedControl } from "@mantine/core";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import { ApiError } from "../api/client";
import type { FieldError, MissingItem } from "../api/types";
import { bg } from "./bg";
import { en, type Messages } from "./en";

export type Language = "en" | "bg";
const MESSAGES: Record<Language, Messages> = { en, bg };
const STORAGE_KEY = "language";

function initialLanguage(): Language {
  const saved = localStorage.getItem(STORAGE_KEY);
  if (saved === "en" || saved === "bg") return saved;
  return navigator.language.toLowerCase().startsWith("bg") ? "bg" : "en";
}

// Read by formatDate and formatDay, which are plain functions; pages re-render when the language changes.
let locale = MESSAGES[initialLanguage()].locale;

const I18nContext = createContext<{ language: Language; setLanguage: (language: Language) => void } | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [language, setLanguage] = useState<Language>(initialLanguage);
  locale = MESSAGES[language].locale;

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, language);
    document.documentElement.lang = language;
    document.title = MESSAGES[language].brand.pageTitle;
  }, [language]);

  return <I18nContext.Provider value={{ language, setLanguage }}>{children}</I18nContext.Provider>;
}

export function useLanguage() {
  const state = useContext(I18nContext);
  if (!state) throw new Error("useLanguage must be used inside I18nProvider");
  return state;
}

/** The texts in the chosen language. */
export function useT(): Messages {
  return MESSAGES[useLanguage().language];
}

export function LanguageSwitch({ dark = false }: { dark?: boolean }) {
  const { language, setLanguage } = useLanguage();
  return (
    <SegmentedControl
      size="xs"
      value={language}
      onChange={(value) => setLanguage(value as Language)}
      data={[{ value: "bg", label: "БГ" }, { value: "en", label: "EN" }]}
      aria-label={MESSAGES[language].nav.language}
      {...(dark && { bg: "navy.8", color: "gold.5", styles: { label: { color: "var(--mantine-color-navy-1)" } } })}
    />
  );
}

export function formatDate(value: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" });
}

/** A YYYY-MM-DD day, in the local calendar. */
export function formatDay(value: string | null): string {
  return value ? new Date(value + "T00:00:00").toLocaleDateString(locale, { dateStyle: "medium" }) : "—";
}

/** The message of an API error in the user's language; the server's English text if the code is unknown. */
export function errorMessage(t: Messages, error: unknown): string {
  if (error instanceof ApiError) return t.errors[error.code] ?? error.message;
  return error instanceof Error ? error.message : String(error);
}

export function fieldErrorMessage(t: Messages, error: FieldError): string {
  const code = error.field === "email" && error.code === "value_error" ? "email" : error.code;
  const word = code ? t.fieldErrors[code] : undefined;
  return word ? word(error.params ?? {}) : error.message;
}

export function missingMessage(t: Messages, item: MissingItem): string {
  return item.kind === "field"
    ? t.missingField(t.fields[item.name] ?? item.name)
    : t.missingDocument(t.documentTypes[item.name as keyof Messages["documentTypes"]] ?? item.name);
}
