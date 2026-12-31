"use client";

import { useCallback, useSyncExternalStore } from "react";
import { DEFAULT_LOCALE, isLocale, type Locale } from "./locales";

const LOCALE_EVENT = "sms-locale-change";

function subscribe(onStoreChange: () => void) {
  window.addEventListener("storage", onStoreChange);
  window.addEventListener(LOCALE_EVENT, onStoreChange);
  return () => {
    window.removeEventListener("storage", onStoreChange);
    window.removeEventListener(LOCALE_EVENT, onStoreChange);
  };
}

function getSnapshot(): Locale {
  const saved = window.localStorage.getItem("sms_locale");
  return saved && isLocale(saved) ? saved : DEFAULT_LOCALE;
}

function getServerSnapshot(): Locale {
  return DEFAULT_LOCALE;
}

export function useLocale() {
  const locale = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
  const setLocale = useCallback((nextLocale: Locale) => {
    window.localStorage.setItem("sms_locale", nextLocale);
    window.dispatchEvent(new Event(LOCALE_EVENT));
  }, []);
  return [locale, setLocale] as const;
}
