"use client";

import { FormEvent, useEffect, useState } from "react";
import { LOCALES, type Locale } from "../lib/i18n/locales";

type ProjectOption = { id: string; name: string };
type GenerationJob = {
  id: string;
  project_id: string;
  modality: "text" | "image" | "audio" | "video";
  language: Locale;
  status: "queued" | "running" | "succeeded" | "failed";
  provider_id: string | null;
  provider_job_id: string | null;
  output_asset_id: string | null;
  last_error: string | null;
};

type ApiError = { detail?: string };
type EngineSnapshot = { providers: { enabled: boolean; modalities: string[]; runtime_health?: "healthy" | "degraded" | "unavailable" | "not_supported" | "not_probed"; health_model_available?: boolean }[] };
type QueueSummary = { total: number; by_status: { queued: number; running: number; succeeded: number; failed: number }; retrying: number; failure_categories: { provider_unavailable: number; provider_rejected: number; lease_expired: number; safety_blocked: number; quality_check: number; other: number } };

const copy: Record<Locale, {
  title: string; intro: string; project: string; language: string; prompt: string;
  placeholder: string; submit: string; waiting: string; queued: string; running: string;
  succeeded: string; failed: string; download: string; preview: string; previewLoading: string; previewError: string; copyText: string; copied: string; copyError: string; downloadEdited: string; noProjects: string;
  chooseProject: string; connection: string; localNote: string; engineMissing: string;
  queueTitle: string; queueTotal: string; queueQueued: string; queueRunning: string; queueSucceeded: string; queueFailed: string;
  queueRetrying: string; failureTitle: string; failureUnavailable: string; failureRejected: string; failureLease: string; failureSafety: string; failureQuality: string; failureOther: string;
}> = {
  fa: { queueRetrying:"در حال تلاش مجدد",failureTitle:"دسته‌بندی خطاها",failureUnavailable:"عدم دسترسی موتور",failureRejected:"رد درخواست توسط موتور",failureLease:"پایان مهلت پردازش",failureSafety:"مسدودشده توسط ایمنی",failureQuality:"کنترل کیفیت",failureOther:"سایر خطاها",queueTitle:"وضعیت صف تولید",queueTotal:"کل درخواست‌ها",queueQueued:"در انتظار",queueRunning:"در حال اجرا",queueSucceeded:"موفق",queueFailed:"ناموفق",
    title: "تولید متن با موتور هوش مصنوعی", intro: "درخواست را ثبت کنید؛ موتور محلیِ فعال‌شده آن را پردازش می‌کند.",
    project: "پروژه", language: "زبان خروجی", prompt: "دستور تولید", placeholder: "مثلاً یک سناریوی ویدئویی کوتاه و دقیق به فارسی بنویس...",
    submit: "ثبت درخواست تولید", waiting: "در حال ارسال...", queued: "در صف انتظار", running: "در حال تولید",
    succeeded: "تولید با موفقیت انجام شد", failed: "تولید ناموفق بود", download: "دریافت متن تولیدشده", preview: "نمایش متن", previewLoading: "در حال دریافت متن...", previewError: "نمایش متن ممکن نشد.", copyText: "کپی متن", copied: "متن کپی شد.", copyError: "کپی متن انجام نشد؛ متن را انتخاب و کپی کنید.", downloadEdited: "دریافت نسخه ویرایش‌شده",
    noProjects: "ابتدا یک پروژه بسازید.", chooseProject: "انتخاب پروژه",
    connection: "ارتباط با سرویس برقرار نشد.", engineMissing: "هیچ موتور متنی فعالی تنظیم نشده است؛ تا نصب و فعال‌سازی موتور محلی، امکان ثبت درخواست وجود ندارد.", localNote: "این بخش فقط متن تولید می‌کند. اگر موتور محلی نصب یا فعال نباشد، درخواست در صف می‌ماند.",
  },
  en: { queueRetrying:"Retrying",failureTitle:"Failure categories",failureUnavailable:"Provider unavailable",failureRejected:"Provider rejected",failureLease:"Worker lease expired",failureSafety:"Safety blocked",failureQuality:"Quality check",failureOther:"Other failures",queueTitle:"Generation queue",queueTotal:"Total jobs",queueQueued:"Queued",queueRunning:"Running",queueSucceeded:"Succeeded",queueFailed:"Failed",
    title: "AI text generation", intro: "Submit a prompt for the enabled local engine.",
    project: "Project", language: "Output language", prompt: "Generation prompt", placeholder: "Write a concise video script about...",
    submit: "Submit generation", waiting: "Submitting...", queued: "Queued", running: "Generating",
    succeeded: "Generation completed", failed: "Generation failed", download: "Download generated text", preview: "Preview text", previewLoading: "Loading text...", previewError: "Could not preview text.", copyText: "Copy text", copied: "Text copied.", copyError: "Could not copy text; select and copy it manually.", downloadEdited: "Download edited version",
    noProjects: "Create a project first.", chooseProject: "Choose a project",
    connection: "Could not connect to the service.", engineMissing: "No text engine is enabled. Install and enable the local engine before submitting a job.", localNote: "Text only. Without an installed and enabled local engine, jobs remain queued.",
  },
  ar: { queueRetrying:"إعادة المحاولة",failureTitle:"فئات الإخفاق",failureUnavailable:"المحرك غير متاح",failureRejected:"رفض المحرك الطلب",failureLease:"انتهاء مهلة العامل",failureSafety:"حظر الأمان",failureQuality:"فحص الجودة",failureOther:"إخفاقات أخرى",queueTitle:"قائمة مهام التوليد",queueTotal:"إجمالي الطلبات",queueQueued:"قيد الانتظار",queueRunning:"قيد التنفيذ",queueSucceeded:"ناجح",queueFailed:"فشل",
    title: "إنشاء النص بالذكاء الاصطناعي", intro: "أرسل الطلب إلى المحرك المحلي المفعّل.",
    project: "المشروع", language: "لغة الإخراج", prompt: "طلب الإنشاء", placeholder: "اكتب سيناريو فيديو قصيرًا...",
    submit: "إرسال الطلب", waiting: "جارٍ الإرسال...", queued: "في قائمة الانتظار", running: "جارٍ الإنشاء",
    succeeded: "اكتمل الإنشاء", failed: "فشل الإنشاء", download: "تنزيل النص", preview: "معاينة النص", previewLoading: "جارٍ تحميل النص...", previewError: "تعذرت معاينة النص.", copyText: "نسخ النص", copied: "تم نسخ النص.", copyError: "تعذر نسخ النص؛ حدده وانسخه يدويًا.", downloadEdited: "تنزيل النسخة المعدلة",
    noProjects: "أنشئ مشروعًا أولاً.", chooseProject: "اختر مشروعًا",
    connection: "تعذر الاتصال بالخدمة.", engineMissing: "لا يوجد محرك نصي مفعّل. ثبّت المحرك المحلي وفعّله أولاً.", localNote: "إنشاء النص فقط. إذا لم يكن المحرك المحلي مثبتًا ومفعّلًا فسيبقى الطلب في الانتظار.",
  },
  tr: { queueRetrying:"Yeniden deneniyor",failureTitle:"Hata kategorileri",failureUnavailable:"Sağlayıcı kullanılamıyor",failureRejected:"Sağlayıcı isteği reddetti",failureLease:"İşçi süresi doldu",failureSafety:"Güvenlik engeli",failureQuality:"Kalite kontrolü",failureOther:"Diğer hatalar",queueTitle:"Üretim kuyruğu",queueTotal:"Toplam iş",queueQueued:"Sırada",queueRunning:"Çalışıyor",queueSucceeded:"Başarılı",queueFailed:"Başarısız",
    title: "Yapay zekâ metin üretimi", intro: "Etkin yerel motora bir istem gönderin.",
    project: "Proje", language: "Çıktı dili", prompt: "Üretim istemi", placeholder: "Kısa bir video senaryosu yaz...",
    submit: "Üretimi gönder", waiting: "Gönderiliyor...", queued: "Kuyrukta", running: "Üretiliyor",
    succeeded: "Üretim tamamlandı", failed: "Üretim başarısız", download: "Üretilen metni indir", preview: "Metni görüntüle", previewLoading: "Metin yükleniyor...", previewError: "Metin görüntülenemedi.", copyText: "Metni kopyala", copied: "Metin kopyalandı.", copyError: "Metin kopyalanamadı; manuel olarak seçip kopyalayın.", downloadEdited: "Düzenlenmiş sürümü indir",
    noProjects: "Önce bir proje oluşturun.", chooseProject: "Proje seçin",
    connection: "Hizmete bağlanılamadı.", engineMissing: "Etkin bir metin motoru yok. Önce yerel motoru kurup etkinleştirin.", localNote: "Yalnızca metin. Yerel motor etkin değilse işler kuyrukta kalır.",
  },
  de: { queueRetrying:"Wird erneut versucht",failureTitle:"Fehlerkategorien",failureUnavailable:"Anbieter nicht verfügbar",failureRejected:"Anbieter hat abgelehnt",failureLease:"Worker-Lease abgelaufen",failureSafety:"Durch Sicherheit blockiert",failureQuality:"Qualitätsprüfung",failureOther:"Sonstige Fehler",queueTitle:"Generierungswarteschlange",queueTotal:"Aufträge gesamt",queueQueued:"Wartend",queueRunning:"In Bearbeitung",queueSucceeded:"Erfolgreich",queueFailed:"Fehlgeschlagen",
    title: "KI-Textgenerierung", intro: "Senden Sie einen Prompt an die aktivierte lokale Engine.",
    project: "Projekt", language: "Ausgabesprache", prompt: "Generierungs-Prompt", placeholder: "Schreibe ein kurzes Videoskript über...",
    submit: "Generierung starten", waiting: "Wird gesendet...", queued: "In Warteschlange", running: "Wird erstellt",
    succeeded: "Generierung abgeschlossen", failed: "Generierung fehlgeschlagen", download: "Erzeugten Text herunterladen", preview: "Text anzeigen", previewLoading: "Text wird geladen...", previewError: "Text konnte nicht angezeigt werden.", copyText: "Text kopieren", copied: "Text kopiert.", copyError: "Text konnte nicht kopiert werden; bitte manuell markieren und kopieren.", downloadEdited: "Bearbeitete Version herunterladen",
    noProjects: "Erstellen Sie zuerst ein Projekt.", chooseProject: "Projekt auswählen",
    connection: "Verbindung zum Dienst fehlgeschlagen.", engineMissing: "Keine Text-Engine aktiviert. Installieren und aktivieren Sie zuerst die lokale Engine.", localNote: "Nur Text. Ohne aktivierte lokale Engine bleiben Aufträge in der Warteschlange.",
  },
  fr: { queueRetrying:"Nouvelle tentative",failureTitle:"Catégories d’échec",failureUnavailable:"Fournisseur indisponible",failureRejected:"Demande refusée",failureLease:"Bail du worker expiré",failureSafety:"Bloqué par la sécurité",failureQuality:"Contrôle qualité",failureOther:"Autres échecs",queueTitle:"File de génération",queueTotal:"Total des tâches",queueQueued:"En attente",queueRunning:"En cours",queueSucceeded:"Réussies",queueFailed:"Échouées",
    title: "Génération de texte IA", intro: "Envoyez une consigne au moteur local activé.",
    project: "Projet", language: "Langue de sortie", prompt: "Consigne", placeholder: "Écrivez un court scénario vidéo sur...",
    submit: "Lancer la génération", waiting: "Envoi...", queued: "En attente", running: "Génération en cours",
    succeeded: "Génération terminée", failed: "Échec de la génération", download: "Télécharger le texte généré", preview: "Afficher le texte", previewLoading: "Chargement du texte...", previewError: "Impossible d’afficher le texte.", copyText: "Copier le texte", copied: "Texte copié.", copyError: "Copie impossible ; sélectionnez et copiez le texte manuellement.", downloadEdited: "Télécharger la version modifiée",
    noProjects: "Créez d’abord un projet.", chooseProject: "Choisir un projet",
    connection: "Connexion au service impossible.", engineMissing: "Aucun moteur de texte n’est activé. Installez et activez d’abord le moteur local.", localNote: "Texte uniquement. Sans moteur local activé, les tâches restent en attente.",
  },
};

export default function GenerationPanel({ locale, projects }: { locale: Locale; projects: ProjectOption[] }) {
  const labels = copy[locale];
  const [projectId, setProjectId] = useState("");
  const [language, setLanguage] = useState<Locale>(locale);
  const [prompt, setPrompt] = useState("");
  const [job, setJob] = useState<GenerationJob | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [engineReady, setEngineReady] = useState(false);
  const [checkingEngine, setCheckingEngine] = useState(true);
  const [queueSummary, setQueueSummary] = useState<QueueSummary | null>(null);
  const [previewText, setPreviewText] = useState("");
  const [previewBusy, setPreviewBusy] = useState(false);

  useEffect(() => {
    let active = true;
    const refreshEngine = async () => {
      try {
        const response = await fetch("/api/capabilities/providers", { cache: "no-store" });
        if (!response.ok) throw new Error("capabilities");
        const snapshot = await response.json() as EngineSnapshot;
        if (active) {
          setEngineReady(snapshot.providers.some((provider) => provider.enabled && provider.modalities.includes("text") && provider.runtime_health === "healthy" && provider.health_model_available === true));
        }
      } catch {
        if (active) setEngineReady(false);
      } finally {
        if (active) setCheckingEngine(false);
      }
    };
    void refreshEngine();
    // Recheck periodically so a locally started engine becomes available without a page reload.
    const interval = setInterval(() => { void refreshEngine(); }, 15000);
    return () => {
      active = false;
      clearInterval(interval);
    };
  }, []);


  useEffect(() => {
    let active = true;
    const refreshSummary = async () => {
      try {
        const response = await fetch("/api/generation-jobs/summary", { cache: "no-store" });
        if (!response.ok) return;
        const summary = await response.json() as QueueSummary;
        if (active) setQueueSummary(summary);
      } catch {
        // Keep the last successfully loaded summary; do not replace it with invented zeroes.
      }
    };
    void refreshSummary();
    const interval = setInterval(() => { void refreshSummary(); }, 5000);
    return () => { active = false; clearInterval(interval); };
  }, []);

  const activeJobId = job?.id;
  const activeJobStatus = job?.status;

  useEffect(() => {
    if (!activeJobId || activeJobStatus === "succeeded" || activeJobStatus === "failed") return;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const poll = async () => {
      try {
        const response = await fetch("/api/generation-jobs/" + activeJobId, { cache: "no-store" });
        if (!response.ok) {
          const error = await response.json() as ApiError;
          if (active) setMessage(error.detail ?? labels.connection);
        } else if (active) {
          const updated = await response.json() as GenerationJob;
          setJob(updated);
        }
      } catch {
        if (active) setMessage(labels.connection);
      }
      if (active) timer = setTimeout(poll, 3000);
    };
    timer = setTimeout(poll, 1500);
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, [activeJobId, activeJobStatus, labels.connection]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const selectedProjectId = projectId || projects[0]?.id || "";
    if (!selectedProjectId || !prompt.trim() || busy || !engineReady) return;
    setBusy(true);
    setMessage("");
    setJob(null);
    setPreviewText("");
    try {
      const response = await fetch("/api/generation-jobs", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": crypto.randomUUID(),
        },
        body: JSON.stringify({
          project_id: selectedProjectId,
          modality: "text",
          prompt: prompt.trim(),
          language,
          output_format: "txt",
        }),
      });
      const data = await response.json() as GenerationJob & ApiError;
      if (!response.ok) {
        setMessage(data.detail ?? labels.connection);
        return;
      }
      setJob(data);
    } catch {
      setMessage(labels.connection);
    } finally {
      setBusy(false);
    }
  }

  async function previewOutput(assetId: string) {
    setPreviewBusy(true);
    setMessage("");
    try {
      const response = await fetch("/api/media/" + assetId + "/download", { cache: "no-store" });
      if (!response.ok) throw new Error("preview");
      const text = await response.text();
      if (!text.trim()) throw new Error("empty");
      setPreviewText(text);
    } catch {
      setMessage(labels.previewError);
    } finally {
      setPreviewBusy(false);
    }
  }

  async function copyPreview() {
    try {
      await navigator.clipboard.writeText(previewText);
      setMessage(labels.copied);
    } catch {
      setMessage(labels.copyError);
    }
  }

  function downloadEditedPreview() {
    const blob = new Blob([previewText], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "tibraai-edited-text.txt";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const statusLabel = job?.status === "queued" ? labels.queued
    : job?.status === "running" ? labels.running
    : job?.status === "succeeded" ? labels.succeeded
    : job?.status === "failed" ? labels.failed : "";

  return <section className="generation-panel" data-guide="generation-panel">
    <div className="section-heading">
      <div><p className="eyebrow">SMART MEDIA STUDIO · AI</p><h2>{labels.title}</h2></div>
    </div>
    <p className="muted">{labels.intro}</p>
    {queueSummary&&<section className="generation-queue-summary" aria-live="polite" aria-label={labels.queueTitle}><h3>{labels.queueTitle}</h3><div><article><span>{labels.queueTotal}</span><strong>{queueSummary.total}</strong></article><article><span>{labels.queueQueued}</span><strong>{queueSummary.by_status.queued}</strong></article><article><span>{labels.queueRunning}</span><strong>{queueSummary.by_status.running}</strong></article><article><span>{labels.queueSucceeded}</span><strong>{queueSummary.by_status.succeeded}</strong></article><article><span>{labels.queueFailed}</span><strong>{queueSummary.by_status.failed}</strong></article><article><span>{labels.queueRetrying}</span><strong>{queueSummary.retrying}</strong></article></div><h4>{labels.failureTitle}</h4><ul className="generation-failure-categories"><li>{labels.failureUnavailable}: <b>{queueSummary.failure_categories.provider_unavailable}</b></li><li>{labels.failureRejected}: <b>{queueSummary.failure_categories.provider_rejected}</b></li><li>{labels.failureLease}: <b>{queueSummary.failure_categories.lease_expired}</b></li><li>{labels.failureSafety}: <b>{queueSummary.failure_categories.safety_blocked}</b></li><li>{labels.failureQuality}: <b>{queueSummary.failure_categories.quality_check}</b></li><li>{labels.failureOther}: <b>{queueSummary.failure_categories.other}</b></li></ul></section>}
    <form className="generation-form" onSubmit={submit}>
      <label>{labels.project}
        <select value={projectId || projects[0]?.id || ""} onChange={(event) => setProjectId(event.target.value)} disabled={!projects.length || busy} required>
          <option value="">{labels.chooseProject}</option>
          {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
        </select>
      </label>
      <label>{labels.language}
        <select value={language} onChange={(event) => { const value = event.target.value; if (value in LOCALES) setLanguage(value as Locale); }} disabled={busy}>
          {Object.entries(LOCALES).map(([code, item]) => <option key={code} value={code}>{item.label}</option>)}
        </select>
      </label>
      <label>{labels.prompt}
        <textarea value={prompt} onChange={(event) => setPrompt(event.target.value)} maxLength={10000} rows={5} required disabled={busy} placeholder={labels.placeholder} />
      </label>
      <button type="submit" disabled={busy || checkingEngine || !engineReady || !projects.length || !prompt.trim()}>{busy ? labels.waiting : labels.submit}</button>
    </form>
    {!projects.length && <p className="muted">{labels.noProjects}</p>}
    <p className="generation-note">{labels.localNote}</p>
    {!checkingEngine && !engineReady && <p className="notice" role="status">{labels.engineMissing}</p>}
    {checkingEngine && <p className="muted" role="status">{labels.waiting}</p>}
    {message && <p className="notice" role="status">{message}</p>}
    {job && <div className="generation-result" aria-live="polite">
      <strong>{statusLabel}</strong>
      <span className="muted">ID: {job.id}</span>
      {job.provider_id && <span className="muted">Engine: {job.provider_id}</span>}
      {job.status === "failed" && job.last_error && <p className="notice">{job.last_error}</p>}
      {job.status === "succeeded" && job.output_asset_id && <div className="generation-output-actions"><button type="button" className="secondary-button" disabled={previewBusy} onClick={() => void previewOutput(job.output_asset_id!)}>{previewBusy ? labels.previewLoading : labels.preview}</button><a href={"/api/media/" + job.output_asset_id + "/download"}>{labels.download}</a></div>}
      {previewText && <div className="generation-output-editor"><div className="generation-output-toolbar"><strong>{labels.preview}</strong><div><button type="button" className="secondary-button" onClick={() => void copyPreview()}>{labels.copyText}</button><button type="button" className="secondary-button" onClick={downloadEditedPreview}>{labels.downloadEdited}</button></div></div><textarea className="generation-output-preview" aria-label={labels.preview} dir={language === "fa" || language === "ar" ? "rtl" : "auto"} value={previewText} onChange={(event) => setPreviewText(event.target.value)} rows={12} /></div>}
    </div>}
  </section>;
}
