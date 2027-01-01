"use client";

import { useCallback, useEffect, useState } from "react";
import type { Locale } from "../lib/i18n/locales";

type ProviderMetric = {
  provider_id: string;
  attempts_started: number;
  successes: number;
  transient_failures: number;
  unknown_outcomes: number;
  budget_denials: number;
  failover_attempt_events: number;
  average_duration_ms: number | null;
  measured_success_rate_percent: number | null;
};
type MetricsResponse = {
  providers: ProviderMetric[];
  data_source: string;
  notice: string;
};
type Labels = {
  title: string; intro: string; refresh: string; loading: string; error: string;
  attempts: string; successes: string; failures: string; unknown: string;
  budget: string; failovers: string; avgDuration: string; successRate: string;
  noData: string; recordedOnly: string; provider: string; count: string;
};
const labels: Record<Locale, Labels> = {
  fa: { title:"عملکرد موتورهای تولید", intro:"گزارش تجمیعی تلاش‌های ثبت‌شده برای حساب شما", refresh:"به‌روزرسانی", loading:"در حال دریافت گزارش…", error:"گزارش عملکرد در دسترس نیست.", attempts:"تلاش‌های آغازشده", successes:"موفق", failures:"خطای موقت", unknown:"نتیجه نامشخص", budget:"رد به‌دلیل بودجه", failovers:"تلاش جایگزین", avgDuration:"میانگین زمان (میلی‌ثانیه)", successRate:"نرخ موفقیت ثبت‌شده", noData:"هنوز رخداد ثبت‌شده‌ای برای موتورهای تولید وجود ندارد.", recordedOnly:"این نرخ فقط بر اساس تلاش‌های ثبت‌شده محاسبه شده و معادل uptime یا دسترس‌پذیری کلی سرویس‌دهنده نیست.", provider:"موتور", count:"تعداد" },
  en: { title:"Generation provider performance", intro:"Aggregated recorded attempts for your account", refresh:"Refresh", loading:"Loading metrics…", error:"Provider metrics are unavailable.", attempts:"Attempts started", successes:"Successes", failures:"Transient failures", unknown:"Unknown outcomes", budget:"Budget denials", failovers:"Failover attempts", avgDuration:"Average duration (ms)", successRate:"Measured success rate", noData:"No provider attempts have been recorded yet.", recordedOnly:"This rate uses recorded attempts only. It is not provider-wide uptime or availability.", provider:"Provider", count:"Count" },
  ar: { title:"أداء محركات التوليد", intro:"ملخص المحاولات المسجلة لحسابك", refresh:"تحديث", loading:"جارٍ تحميل البيانات…", error:"بيانات الأداء غير متاحة.", attempts:"المحاولات التي بدأت", successes:"نجاح", failures:"أخطاء مؤقتة", unknown:"نتائج غير معروفة", budget:"رفض بسبب الميزانية", failovers:"محاولات التحويل", avgDuration:"متوسط المدة (مللي ثانية)", successRate:"معدل النجاح المسجل", noData:"لا توجد محاولات مسجلة حتى الآن.", recordedOnly:"يعتمد هذا المعدل على المحاولات المسجلة فقط، ولا يمثل وقت تشغيل المزود أو توفره العام.", provider:"المحرك", count:"العدد" },
  tr: { title:"Üretim sağlayıcısı performansı", intro:"Hesabınız için kaydedilen denemelerin özeti", refresh:"Yenile", loading:"Metrikler yükleniyor…", error:"Performans verileri kullanılamıyor.", attempts:"Başlatılan denemeler", successes:"Başarılı", failures:"Geçici hatalar", unknown:"Bilinmeyen sonuçlar", budget:"Bütçe nedeniyle ret", failovers:"Yedek denemeleri", avgDuration:"Ortalama süre (ms)", successRate:"Ölçülen başarı oranı", noData:"Henüz sağlayıcı denemesi kaydedilmedi.", recordedOnly:"Bu oran yalnızca kaydedilen denemelere dayanır; genel çalışma süresi veya kullanılabilirlik değildir.", provider:"Sağlayıcı", count:"Sayı" },
  de: { title:"Leistung der Generierungsanbieter", intro:"Zusammenfassung der für Ihr Konto erfassten Versuche", refresh:"Aktualisieren", loading:"Metriken werden geladen…", error:"Leistungsdaten sind nicht verfügbar.", attempts:"Gestartete Versuche", successes:"Erfolge", failures:"Vorübergehende Fehler", unknown:"Unbekannte Ergebnisse", budget:"Budgetablehnungen", failovers:"Ausweichversuche", avgDuration:"Durchschnittsdauer (ms)", successRate:"Gemessene Erfolgsrate", noData:"Bisher wurden keine Anbieterversuche erfasst.", recordedOnly:"Diese Rate basiert nur auf erfassten Versuchen und entspricht nicht der allgemeinen Verfügbarkeit des Anbieters.", provider:"Anbieter", count:"Anzahl" },
  fr: { title:"Performances des fournisseurs", intro:"Synthèse des tentatives enregistrées pour votre compte", refresh:"Actualiser", loading:"Chargement des métriques…", error:"Les données de performance sont indisponibles.", attempts:"Tentatives démarrées", successes:"Réussites", failures:"Échecs temporaires", unknown:"Résultats inconnus", budget:"Refus liés au budget", failovers:"Tentatives de bascule", avgDuration:"Durée moyenne (ms)", successRate:"Taux de réussite mesuré", noData:"Aucune tentative fournisseur n’a encore été enregistrée.", recordedOnly:"Ce taux repose uniquement sur les tentatives enregistrées. Il ne représente pas la disponibilité globale du fournisseur.", provider:"Fournisseur", count:"Nombre" },
};

function formatNumber(value: number | null, locale: Locale, suffix = "") {
  return value === null ? "—" : new Intl.NumberFormat(locale).format(value) + suffix;
}

export default function ProviderMetricsPanel({ locale }: { locale: Locale }) {
  const t = labels[locale];
  const [data, setData] = useState<MetricsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const loadMetrics = useCallback(async () => {
    const response = await fetch("/api/generation-jobs/provider-metrics", { cache: "no-store" });
    if (!response.ok) throw new Error("metrics");
    return await response.json() as MetricsResponse;
  }, []);
  const refresh = useCallback(async () => {
    try {
      setData(await loadMetrics());
      setFailed(false);
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  }, [loadMetrics]);
  useEffect(() => {
    let active = true;
    void loadMetrics().then((result) => {
      if (active) setData(result);
    }).catch(() => {
      if (active) setFailed(true);
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [loadMetrics]);

  return <section className="provider-metrics-panel" aria-labelledby="provider-metrics-title">
    <div className="provider-metrics-head">
      <div><p className="eyebrow">PROVIDER TELEMETRY</p><h2 id="provider-metrics-title">{t.title}</h2><p className="muted">{t.intro}</p></div>
      <button type="button" className="secondary-button" onClick={() => { setLoading(true); setFailed(false); void refresh(); }} disabled={loading}>{t.refresh}</button>
    </div>
    {loading && !data ? <p className="provider-metrics-message" role="status">{t.loading}</p> :
      failed && !data ? <p className="provider-metrics-message" role="alert">{t.error}</p> :
      data && data.providers.length === 0 ? <p className="provider-metrics-message">{t.noData}</p> :
      data ? <div className="provider-metrics-list">{data.providers.map((provider) => <article className="provider-metric-card" key={provider.provider_id}>
        <h3>{provider.provider_id}</h3>
        <div className="provider-metric-grid">
          <div><span>{t.attempts}</span><strong>{formatNumber(provider.attempts_started, locale)}</strong></div>
          <div><span>{t.successes}</span><strong>{formatNumber(provider.successes, locale)}</strong></div>
          <div><span>{t.failures}</span><strong>{formatNumber(provider.transient_failures, locale)}</strong></div>
          <div><span>{t.unknown}</span><strong>{formatNumber(provider.unknown_outcomes, locale)}</strong></div>
          <div><span>{t.budget}</span><strong>{formatNumber(provider.budget_denials, locale)}</strong></div>
          <div><span>{t.failovers}</span><strong>{formatNumber(provider.failover_attempt_events, locale)}</strong></div>
          <div><span>{t.avgDuration}</span><strong>{formatNumber(provider.average_duration_ms, locale)}</strong></div>
          <div><span>{t.successRate}</span><strong>{formatNumber(provider.measured_success_rate_percent, locale, "%")}</strong></div>
        </div>
      </article>)}</div> : null}
    {data && <p className="provider-metrics-notice">{t.recordedOnly}</p>}
    {failed && data && <p className="provider-metrics-inline-error" role="status">{t.error}</p>}
  </section>;
}
