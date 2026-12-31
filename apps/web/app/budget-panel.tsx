"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import type { Locale } from "../lib/i18n/locales";
import ReconciliationPanel from "./reconciliation-panel";

type Budget = {
  currency: string;
  monthly_limit_microusd: number;
  used_microusd: number;
  reserved_microusd: number;
  available_microusd: number;
  configured: boolean;
};

const copy = {
  fa: { title: "کنترل بودجه ماهانه", intro: "سقف هزینه ماهانه را به دلار تعیین کنید. تا زمانی که قیمت قطعی و رزرو هزینه برای موتور پولی موجود نباشد، اجرای پولی مسدود می‌ماند.", limit: "سقف ماهانه (دلار آمریکا)", save: "ذخیره سقف بودجه", used: "مصرف ثبت‌شده", reserved: "هزینه رزروشده", available: "مانده قابل‌مصرف", blocked: "موتورهای پولی بدون برآورد حداکثر هزینه و رزرو معتبر اجرا نمی‌شوند.", loading: "در حال دریافت اطلاعات بودجه…", failed: "اطلاعات بودجه دریافت نشد.", saved: "سقف بودجه ذخیره شد.", invalid: "مبلغ معتبر وارد کنید.", currency: "دلار آمریکا" },
  en: { title: "Monthly spending control", intro: "Set a monthly ceiling in USD. Paid execution remains blocked unless a verified maximum quote can be reserved first.", limit: "Monthly limit (USD)", save: "Save budget limit", used: "Recorded usage", reserved: "Reserved funds", available: "Available balance", blocked: "Paid engines cannot run without a verified maximum quote and budget reservation.", loading: "Loading budget…", failed: "Could not load budget.", saved: "Budget limit saved.", invalid: "Enter a valid amount.", currency: "USD" },
  ar: { title: "التحكم في الميزانية الشهرية", intro: "حدد الحد الشهري بالدولار. يظل التشغيل المدفوع محظوراً دون عرض سعر أقصى موثّق وحجز مسبق.", limit: "الحد الشهري (دولار)", save: "حفظ حد الميزانية", used: "الاستهلاك المسجل", reserved: "المبلغ المحجوز", available: "الرصيد المتاح", blocked: "لا تعمل المحركات المدفوعة دون عرض موثّق وحجز ميزانية.", loading: "جارٍ تحميل الميزانية…", failed: "تعذر تحميل الميزانية.", saved: "تم حفظ حد الميزانية.", invalid: "أدخل مبلغاً صالحاً.", currency: "دولار" },
  tr: { title: "Aylık bütçe kontrolü", intro: "Aylık USD sınırı belirleyin. Doğrulanmış azami fiyat teklifi ve ön rezervasyon olmadan ücretli çalıştırma engellenir.", limit: "Aylık sınır (USD)", save: "Bütçe sınırını kaydet", used: "Kaydedilen kullanım", reserved: "Rezerve edilen", available: "Kullanılabilir bakiye", blocked: "Doğrulanmış azami fiyat ve rezervasyon olmadan ücretli motorlar çalışamaz.", loading: "Bütçe yükleniyor…", failed: "Bütçe yüklenemedi.", saved: "Bütçe sınırı kaydedildi.", invalid: "Geçerli bir tutar girin.", currency: "USD" },
  de: { title: "Monatliche Ausgabenkontrolle", intro: "Legen Sie ein monatliches Limit in USD fest. Bezahlte Ausführung bleibt ohne geprüften Höchstpreis und Reservierung gesperrt.", limit: "Monatslimit (USD)", save: "Budgetlimit speichern", used: "Erfasster Verbrauch", reserved: "Reservierter Betrag", available: "Verfügbares Guthaben", blocked: "Bezahlte Engines benötigen einen geprüften Höchstpreis und eine Budgetreservierung.", loading: "Budget wird geladen…", failed: "Budget konnte nicht geladen werden.", saved: "Budgetlimit gespeichert.", invalid: "Bitte einen gültigen Betrag eingeben.", currency: "USD" },
  fr: { title: "Contrôle du budget mensuel", intro: "Définissez une limite mensuelle en USD. L’exécution payante reste bloquée sans devis plafond vérifié et réservation préalable.", limit: "Plafond mensuel (USD)", save: "Enregistrer le plafond", used: "Consommation enregistrée", reserved: "Montant réservé", available: "Solde disponible", blocked: "Les moteurs payants exigent un devis plafond vérifié et une réservation budgétaire.", loading: "Chargement du budget…", failed: "Impossible de charger le budget.", saved: "Plafond budgétaire enregistré.", invalid: "Saisissez un montant valide.", currency: "USD" },
} as const;

export default function BudgetPanel({ locale }: { locale: Locale }) {
  const t = copy[locale];
  const [budget, setBudget] = useState<Budget | null>(null);
  const [amount, setAmount] = useState("0");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    const response = await fetch("/api/usage/budget", { cache: "no-store" });
    if (!response.ok) throw new Error("budget");
    const data = await response.json() as Budget;
    setBudget(data);
    setAmount((data.monthly_limit_microusd / 1_000_000).toFixed(2));
  }, []);

  useEffect(() => {
    let active = true;
    fetch("/api/usage/budget", { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error("budget");
        return await response.json() as Budget;
      })
      .then((data) => {
        if (active) {
          setBudget(data);
          setAmount((data.monthly_limit_microusd / 1_000_000).toFixed(2));
        }
      })
      .catch(() => { if (active) setMessage(t.failed); });
    return () => { active = false; };
  }, [t.failed]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const parsed = Number(amount);
    if (!Number.isFinite(parsed) || parsed < 0 || parsed > 10_000_000 || !/^\d+(\.\d{1,6})?$/.test(amount.trim())) {
      setMessage(t.invalid);
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const response = await fetch("/api/usage/budget", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ monthly_limit_microusd: Math.round(parsed * 1_000_000) }),
      });
      const data = await response.json() as { detail?: string };
      if (!response.ok) { setMessage(data.detail ?? t.failed); return; }
      await load();
      setMessage(t.saved);
    } catch { setMessage(t.failed); }
    finally { setBusy(false); }
  }

  const money = (micros: number) => (micros / 1_000_000).toLocaleString(locale, { minimumFractionDigits: 2, maximumFractionDigits: 6 }) + " " + t.currency;

  return <section className="budget-panel" aria-labelledby="budget-title">
    <div className="section-heading"><div><p className="eyebrow">SPENDING SAFETY</p><h2 id="budget-title">{t.title}</h2></div></div>
    <p className="muted">{t.intro}</p>
    <form className="budget-form" onSubmit={save}>
      <label htmlFor="monthly-budget">{t.limit}</label>
      <input id="monthly-budget" inputMode="decimal" value={amount} onChange={(event) => setAmount(event.target.value)} disabled={busy} />
      <button type="submit" disabled={busy}>{t.save}</button>
    </form>
    {budget && <div className="budget-stats">
      <div><span>{t.used}</span><strong>{money(budget.used_microusd)}</strong></div>
      <div><span>{t.reserved}</span><strong>{money(budget.reserved_microusd)}</strong></div>
      <div><span>{t.available}</span><strong>{money(budget.available_microusd)}</strong></div>
    </div>}
    <p className="budget-safety-note">{t.blocked}</p>
    {message && <p className="notice" role="status">{message}</p>}
    <ReconciliationPanel locale={locale} />
  </section>;
}
