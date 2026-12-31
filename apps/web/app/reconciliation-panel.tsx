"use client";

import { useCallback, useEffect, useState } from "react";
import type { Locale } from "../lib/i18n/locales";

type PendingItem = { job_id: string; provider_id: string; reserved_microusd: number; job_status: string; reason: string };
type PendingResponse = { items: PendingItem[]; notice: string };

const copy = {
  fa: { title: "بررسی هزینه‌های نامشخص", intro: "اگر نتیجه اجرای یک موتور نامشخص مانده، ابتدا صورتحساب همان ارائه‌دهنده را بررسی کنید. مبلغ را حدس نزنید.", empty: "موردی برای بررسی وجود ندارد.", loadError: "فهرست موارد دریافت نشد.", actual: "هزینه واقعی (دلار آمریکا)", confirm: "مبلغ را مستقیماً از صورتحساب ارائه‌دهنده بررسی کرده‌ام.", submit: "ثبت نتیجه بررسی‌شده", success: "نتیجه با موفقیت ثبت شد.", error: "ثبت نتیجه انجام نشد.", reserved: "حداکثر مبلغ رزروشده", provider: "ارائه‌دهنده", busy: "در حال ثبت…" },
  en: { title: "Unclear provider charges", intro: "Check the provider's billing page first. Never guess the actual charge.", empty: "Nothing needs reconciliation.", loadError: "Could not load pending items.", actual: "Actual cost (USD)", confirm: "I verified this amount directly in the provider billing page.", submit: "Record verified result", success: "Verified result recorded.", error: "Could not record the result.", reserved: "Reserved maximum", provider: "Provider", busy: "Saving…" },
  ar: { title: "الرسوم غير المؤكدة", intro: "تحقق أولاً من صفحة الفوترة لدى المزود. لا تخمّن التكلفة الفعلية.", empty: "لا توجد عناصر تحتاج إلى مراجعة.", loadError: "تعذر تحميل العناصر.", actual: "التكلفة الفعلية (دولار)", confirm: "تحققت من المبلغ مباشرة في صفحة فوترة المزود.", submit: "تسجيل النتيجة المؤكدة", success: "تم تسجيل النتيجة.", error: "تعذر تسجيل النتيجة.", reserved: "الحد المحجوز", provider: "المزود", busy: "جارٍ الحفظ…" },
  tr: { title: "Belirsiz sağlayıcı ücretleri", intro: "Önce sağlayıcının faturalandırma sayfasını kontrol edin. Gerçek tutarı tahmin etmeyin.", empty: "İncelenecek kayıt yok.", loadError: "Kayıtlar yüklenemedi.", actual: "Gerçek maliyet (USD)", confirm: "Bu tutarı sağlayıcının faturalandırma sayfasından doğruladım.", submit: "Doğrulanmış sonucu kaydet", success: "Sonuç kaydedildi.", error: "Sonuç kaydedilemedi.", reserved: "Rezerve edilen üst sınır", provider: "Sağlayıcı", busy: "Kaydediliyor…" },
  de: { title: "Unklare Anbietergebühren", intro: "Prüfen Sie zuerst die Abrechnung des Anbieters. Schätzen Sie die tatsächlichen Kosten niemals.", empty: "Keine offenen Prüfungen.", loadError: "Einträge konnten nicht geladen werden.", actual: "Tatsächliche Kosten (USD)", confirm: "Ich habe diesen Betrag direkt in der Anbieterabrechnung geprüft.", submit: "Geprüftes Ergebnis speichern", success: "Ergebnis gespeichert.", error: "Ergebnis konnte nicht gespeichert werden.", reserved: "Reservierter Höchstbetrag", provider: "Anbieter", busy: "Wird gespeichert…" },
  fr: { title: "Frais fournisseur incertains", intro: "Vérifiez d’abord la facturation du fournisseur. Ne devinez jamais le coût réel.", empty: "Aucun élément à rapprocher.", loadError: "Chargement impossible.", actual: "Coût réel (USD)", confirm: "J’ai vérifié ce montant directement dans la facturation du fournisseur.", submit: "Enregistrer le résultat vérifié", success: "Résultat enregistré.", error: "Impossible d’enregistrer le résultat.", reserved: "Maximum réservé", provider: "Fournisseur", busy: "Enregistrement…" },
} as const;

export default function ReconciliationPanel({ locale }: { locale: Locale }) {
  const t = copy[locale];
  const [items, setItems] = useState<PendingItem[]>([]);
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  const [confirmed, setConfirmed] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    const response = await fetch("/api/usage/reconciliation", { cache: "no-store" });
    if (!response.ok) throw new Error("load");
    const data = await response.json() as PendingResponse;
    setItems(data.items);
  }, []);

  useEffect(() => {
    let active = true;
    fetch("/api/usage/reconciliation", { cache: "no-store" })
      .then(async response => { if (!response.ok) throw new Error("load"); return await response.json() as PendingResponse; })
      .then(data => { if (active) setItems(data.items); })
      .catch(() => { if (active) setMessage(t.loadError); });
    return () => { active = false; };
  }, [t.loadError]);

  async function submit(item: PendingItem) {
    const raw = amounts[item.job_id] ?? "";
    const parsed = Number(raw);
    if (!confirmed[item.job_id] || !Number.isFinite(parsed) || parsed < 0 || parsed > item.reserved_microusd / 1_000_000) {
      setMessage(t.error);
      return;
    }
    setBusy(item.job_id);
    setMessage("");
    try {
      const response = await fetch(`/api/usage/reconciliation/${encodeURIComponent(item.job_id)}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider_id: item.provider_id, actual_cost_microusd: Math.round(parsed * 1_000_000), confirmed_from_provider_billing: true }),
      });
      const data = await response.json() as { detail?: string };
      if (!response.ok) { setMessage(data.detail ?? t.error); return; }
      await load();
      setMessage(t.success);
    } catch { setMessage(t.error); }
    finally { setBusy(null); }
  }

  const money = (micros: number) => (micros / 1_000_000).toLocaleString(locale, { maximumFractionDigits: 6 }) + " USD";
  return <section className="budget-panel reconciliation-panel" aria-labelledby="reconciliation-title">
    <div className="section-heading"><div><p className="eyebrow">BILLING REVIEW</p><h2 id="reconciliation-title">{t.title}</h2></div></div>
    <p className="muted">{t.intro}</p>
    {items.length === 0 ? <p className="muted">{t.empty}</p> : items.map(item => <article className="reconciliation-item" key={item.job_id}>
      <div><strong>{t.provider}: {item.provider_id}</strong><p className="muted">{t.reserved}: {money(item.reserved_microusd)}</p><p className="muted">{item.reason}</p></div>
      <label htmlFor={`actual-${item.job_id}`}>{t.actual}</label>
      <input id={`actual-${item.job_id}`} type="number" min="0" max={item.reserved_microusd / 1_000_000} step="0.000001" inputMode="decimal" value={amounts[item.job_id] ?? ""} onChange={event => setAmounts(prev => ({ ...prev, [item.job_id]: event.target.value }))} disabled={busy === item.job_id} />
      <label className="reconciliation-confirm"><input type="checkbox" checked={confirmed[item.job_id] ?? false} onChange={event => setConfirmed(prev => ({ ...prev, [item.job_id]: event.target.checked }))} disabled={busy === item.job_id} />{t.confirm}</label>
      <button type="button" onClick={() => submit(item)} disabled={busy === item.job_id || !confirmed[item.job_id]}>{busy === item.job_id ? t.busy : t.submit}</button>
    </article>)}
    {message && <p className="notice" role="status">{message}</p>}
  </section>;
}
