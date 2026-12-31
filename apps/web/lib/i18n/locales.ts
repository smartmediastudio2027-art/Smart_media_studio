export const DEFAULT_LOCALE = "fa" as const;

export const LOCALES = {
  fa: { label: "فارسی", englishLabel: "Persian", direction: "rtl" },
  en: { label: "English", englishLabel: "English", direction: "ltr" },
  ar: { label: "العربية", englishLabel: "Arabic", direction: "rtl" },
  tr: { label: "Türkçe", englishLabel: "Turkish", direction: "ltr" },
  de: { label: "Deutsch", englishLabel: "German", direction: "ltr" },
  fr: { label: "Français", englishLabel: "French", direction: "ltr" },
} as const;

export type Locale = keyof typeof LOCALES;
export type TextDirection = (typeof LOCALES)[Locale]["direction"];

export function isLocale(value: string): value is Locale {
  return Object.prototype.hasOwnProperty.call(LOCALES, value);
}

export function getLocaleDirection(locale: Locale): TextDirection {
  return LOCALES[locale].direction;
}
