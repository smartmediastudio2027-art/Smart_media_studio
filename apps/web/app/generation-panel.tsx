"use client";

import { FormEvent, useEffect, useState } from "react";
import { LOCALES, type Locale } from "../lib/i18n/locales";

type ProjectOption = { id: string; name: string };
type GenerationJob = {
  id: string;
  project_id: string;
  modality: "text" | "image" | "audio" | "video";
  language: Locale;
  prompt: string;
  status: "queued" | "running" | "succeeded" | "failed";
  provider_id: string | null;
  provider_job_id: string | null;
  output_asset_id: string | null;
  last_error: string | null;
};

type ApiError = { detail?: string };
type EngineSnapshot = { providers: { enabled: boolean; modalities: string[]; runtime_health?: "healthy" | "degraded" | "unavailable" | "not_supported" | "not_probed"; health_model_available?: boolean }[] };
type JobHistoryItem = GenerationJob & { created_at?: string };
type QueueSummary = { total: number; by_status: { queued: number; running: number; succeeded: number; failed: number }; retrying: number; failure_categories: { provider_unavailable: number; provider_rejected: number; lease_expired: number; safety_blocked: number; quality_check: number; other: number } };

const copy: Record<Locale, {
  title: string; intro: string; project: string; language: string; prompt: string;
  placeholder: string; submit: string; waiting: string; queued: string; running: string;
  succeeded: string; failed: string; download: string; preview: string; previewLoading: string; previewError: string; copyText: string; copied: string; copyError: string; downloadEdited: string; templateLabel: string; templates: { label: string; prompt: string }[]; historyTitle: string; historyEmpty: string; reopenJob: string; reusePrompt: string; noProjects: string;
  chooseProject: string; connection: string; localNote: string; engineMissing: string;
  queueTitle: string; queueTotal: string; queueQueued: string; queueRunning: string; queueSucceeded: string; queueFailed: string;
  queueRetrying: string; failureTitle: string; failureUnavailable: string; failureRejected: string; failureLease: string; failureSafety: string; failureQuality: string; failureOther: string;
}> = {
  fa: { queueRetrying:"در حال تلاش مجدد",failureTitle:"دسته‌بندی خطاها",failureUnavailable:"عدم دسترسی موتور",failureRejected:"رد درخواست توسط موتور",failureLease:"پایان مهلت پردازش",failureSafety:"مسدودشده توسط ایمنی",failureQuality:"کنترل کیفیت",failureOther:"سایر خطاها",queueTitle:"وضعیت صف تولید",queueTotal:"کل درخواست‌ها",queueQueued:"در انتظار",queueRunning:"در حال اجرا",queueSucceeded:"موفق",queueFailed:"ناموفق",
    title: "تولید متن با موتور هوش مصنوعی", intro: "درخواست را ثبت کنید؛ موتور محلیِ فعال‌شده آن را پردازش می‌کند.",
    project: "پروژه", language: "زبان خروجی", prompt: "دستور تولید", placeholder: "مثلاً یک سناریوی ویدئویی کوتاه و دقیق به فارسی بنویس...",
    submit: "ثبت درخواست تولید", waiting: "در حال ارسال...", queued: "در صف انتظار", running: "در حال تولید",
    succeeded: "تولید با موفقیت انجام شد", failed: "تولید ناموفق بود", download: "دریافت متن تولیدشده", preview: "نمایش متن", previewLoading: "در حال دریافت متن...", previewError: "نمایش متن ممکن نشد.", copyText: "کپی متن", copied: "متن کپی شد.", copyError: "کپی متن انجام نشد؛ متن را انتخاب و کپی کنید.", downloadEdited: "دریافت نسخه ویرایش‌شده", templateLabel: "شروع سریع با الگو", historyTitle: "درخواست‌های اخیر", historyEmpty: "هنوز درخواستی ثبت نشده است.", reopenJob: "باز کردن", reusePrompt: "استفاده دوباره از دستور", templates: [{label:"سناریوی ویدئوی کوتاه",prompt:"یک سناریوی ویدئویی ۳۰ تا ۴۵ ثانیه‌ای به فارسی بنویس. موضوع: [موضوع].\nساختار: قلاب جذاب در ۳ ثانیه اول، توضیح روشن و کاربردی، جمع‌بندی و دعوت به اقدام.\nدیالوگ‌ها طبیعی و قابل اجرا باشند. ادعای بدون منبع نساز و موارد نامطمئن را مشخص کن."},{label:"مقاله آموزشی",prompt:"یک مقاله آموزشی دقیق و قابل فهم به فارسی درباره [موضوع] بنویس.\nتیتر، مقدمه کوتاه، بخش‌های منظم، مثال کاربردی و جمع‌بندی داشته باشد.\nواقعیت‌ها را از حدس جدا کن و اطلاعات تأییدنشده را قطعی بیان نکن."},{label:"پست شبکه اجتماعی",prompt:"برای موضوع [موضوع] یک پست فارسی مناسب شبکه‌های اجتماعی بنویس.\nشروع جلب‌توجه‌کننده، متن کوتاه و مفید، دعوت به تعامل و ۵ هشتگ مرتبط داشته باشد. از اغراق و ادعاهای بی‌پشتوانه پرهیز کن."},{label:"پرامپت ساخت تصویر",prompt:"یک پرامپت حرفه‌ای و دقیق برای ساخت تصویر درباره [موضوع] بنویس.\nسوژه، ترکیب‌بندی، نورپردازی، سبک بصری، رنگ‌ها، پس‌زمینه و نسبت تصویر را مشخص کن. متن داخل تصویر را فقط در صورت درخواست اضافه کن."}],
    noProjects: "ابتدا یک پروژه بسازید.", chooseProject: "انتخاب پروژه",
    connection: "ارتباط با سرویس برقرار نشد.", engineMissing: "هیچ موتور متنی فعالی تنظیم نشده است؛ تا نصب و فعال‌سازی موتور محلی، امکان ثبت درخواست وجود ندارد.", localNote: "این بخش فقط متن تولید می‌کند. اگر موتور محلی نصب یا فعال نباشد، درخواست در صف می‌ماند.",
  },
  en: { queueRetrying:"Retrying",failureTitle:"Failure categories",failureUnavailable:"Provider unavailable",failureRejected:"Provider rejected",failureLease:"Worker lease expired",failureSafety:"Safety blocked",failureQuality:"Quality check",failureOther:"Other failures",queueTitle:"Generation queue",queueTotal:"Total jobs",queueQueued:"Queued",queueRunning:"Running",queueSucceeded:"Succeeded",queueFailed:"Failed",
    title: "AI text generation", intro: "Submit a prompt for the enabled local engine.",
    project: "Project", language: "Output language", prompt: "Generation prompt", placeholder: "Write a concise video script about...",
    submit: "Submit generation", waiting: "Submitting...", queued: "Queued", running: "Generating",
    succeeded: "Generation completed", failed: "Generation failed", download: "Download generated text", preview: "Preview text", previewLoading: "Loading text...", previewError: "Could not preview text.", copyText: "Copy text", copied: "Text copied.", copyError: "Could not copy text; select and copy it manually.", downloadEdited: "Download edited version", templateLabel: "Start with a template", historyTitle: "Recent requests", historyEmpty: "No generation requests yet.", reopenJob: "Open", reusePrompt: "Reuse prompt", templates: [{label:"Short video script",prompt:"Write a 30–45 second video script in English about [topic].\nStructure: a compelling 3-second hook, clear practical explanation, concise conclusion and call to action. Use natural spoken dialogue. Do not invent unsupported claims; flag uncertainty."},{label:"Educational article",prompt:"Write a clear, accurate educational article about [topic].\nInclude a title, concise introduction, organized sections, a practical example and a conclusion. Separate verified facts from assumptions."},{label:"Social post",prompt:"Write an engaging social media post about [topic]. Include a strong opening, useful concise copy, a call to engage and five relevant hashtags. Avoid exaggeration and unsupported claims."},{label:"Image-generation prompt",prompt:"Create a detailed image-generation prompt about [topic]. Specify subject, composition, lighting, visual style, palette, background and aspect ratio. Include text in the image only if requested."}],
    noProjects: "Create a project first.", chooseProject: "Choose a project",
    connection: "Could not connect to the service.", engineMissing: "No text engine is enabled. Install and enable the local engine before submitting a job.", localNote: "Text only. Without an installed and enabled local engine, jobs remain queued.",
  },
  ar: { queueRetrying:"إعادة المحاولة",failureTitle:"فئات الإخفاق",failureUnavailable:"المحرك غير متاح",failureRejected:"رفض المحرك الطلب",failureLease:"انتهاء مهلة العامل",failureSafety:"حظر الأمان",failureQuality:"فحص الجودة",failureOther:"إخفاقات أخرى",queueTitle:"قائمة مهام التوليد",queueTotal:"إجمالي الطلبات",queueQueued:"قيد الانتظار",queueRunning:"قيد التنفيذ",queueSucceeded:"ناجح",queueFailed:"فشل",
    title: "إنشاء النص بالذكاء الاصطناعي", intro: "أرسل الطلب إلى المحرك المحلي المفعّل.",
    project: "المشروع", language: "لغة الإخراج", prompt: "طلب الإنشاء", placeholder: "اكتب سيناريو فيديو قصيرًا...",
    submit: "إرسال الطلب", waiting: "جارٍ الإرسال...", queued: "في قائمة الانتظار", running: "جارٍ الإنشاء",
    succeeded: "اكتمل الإنشاء", failed: "فشل الإنشاء", download: "تنزيل النص", preview: "معاينة النص", previewLoading: "جارٍ تحميل النص...", previewError: "تعذرت معاينة النص.", copyText: "نسخ النص", copied: "تم نسخ النص.", copyError: "تعذر نسخ النص؛ حدده وانسخه يدويًا.", downloadEdited: "تنزيل النسخة المعدلة", templateLabel: "ابدأ بقالب جاهز", historyTitle: "الطلبات الأخيرة", historyEmpty: "لا توجد طلبات بعد.", reopenJob: "فتح", reusePrompt: "إعادة استخدام الطلب", templates: [{label:"سيناريو فيديو قصير",prompt:"اكتب سيناريو فيديو من ٣٠ إلى ٤٥ ثانية باللغة العربية عن [الموضوع]. ابدأ بخطاف قوي، ثم شرح واضح وخلاصة ودعوة للتفاعل. لا تختلق معلومات."},{label:"مقال تعليمي",prompt:"اكتب مقالًا تعليميًا واضحًا عن [الموضوع] مع عنوان ومقدمة وأقسام منظمة ومثال وخلاصة. ميّز الحقائق عن الافتراضات."},{label:"منشور اجتماعي",prompt:"اكتب منشورًا جذابًا عن [الموضوع] مع بداية قوية ونص موجز ودعوة للتفاعل وخمسة وسوم مناسبة. تجنب المبالغة."},{label:"وصف لإنشاء صورة",prompt:"اكتب وصفًا احترافيًا لإنشاء صورة عن [الموضوع]، وحدد العنصر والتكوين والإضاءة والأسلوب والألوان والخلفية ونسبة الأبعاد."}],
    noProjects: "أنشئ مشروعًا أولاً.", chooseProject: "اختر مشروعًا",
    connection: "تعذر الاتصال بالخدمة.", engineMissing: "لا يوجد محرك نصي مفعّل. ثبّت المحرك المحلي وفعّله أولاً.", localNote: "إنشاء النص فقط. إذا لم يكن المحرك المحلي مثبتًا ومفعّلًا فسيبقى الطلب في الانتظار.",
  },
  tr: { queueRetrying:"Yeniden deneniyor",failureTitle:"Hata kategorileri",failureUnavailable:"Sağlayıcı kullanılamıyor",failureRejected:"Sağlayıcı isteği reddetti",failureLease:"İşçi süresi doldu",failureSafety:"Güvenlik engeli",failureQuality:"Kalite kontrolü",failureOther:"Diğer hatalar",queueTitle:"Üretim kuyruğu",queueTotal:"Toplam iş",queueQueued:"Sırada",queueRunning:"Çalışıyor",queueSucceeded:"Başarılı",queueFailed:"Başarısız",
    title: "Yapay zekâ metin üretimi", intro: "Etkin yerel motora bir istem gönderin.",
    project: "Proje", language: "Çıktı dili", prompt: "Üretim istemi", placeholder: "Kısa bir video senaryosu yaz...",
    submit: "Üretimi gönder", waiting: "Gönderiliyor...", queued: "Kuyrukta", running: "Üretiliyor",
    succeeded: "Üretim tamamlandı", failed: "Üretim başarısız", download: "Üretilen metni indir", preview: "Metni görüntüle", previewLoading: "Metin yükleniyor...", previewError: "Metin görüntülenemedi.", copyText: "Metni kopyala", copied: "Metin kopyalandı.", copyError: "Metin kopyalanamadı; manuel olarak seçip kopyalayın.", downloadEdited: "Düzenlenmiş sürümü indir", templateLabel: "Hazır şablonla başla", historyTitle: "Son istekler", historyEmpty: "Henüz üretim isteği yok.", reopenJob: "Aç", reusePrompt: "İstemi yeniden kullan", templates: [{label:"Kısa video senaryosu",prompt:"[Konu] hakkında 30–45 saniyelik Türkçe video senaryosu yaz. Güçlü bir giriş, açık anlatım, sonuç ve harekete geçirici mesaj ekle. Desteklenmeyen iddialar üretme."},{label:"Eğitici makale",prompt:"[Konu] hakkında başlık, giriş, düzenli bölümler, örnek ve sonuç içeren açık bir eğitim makalesi yaz. Gerçekleri varsayımlardan ayır."},{label:"Sosyal medya gönderisi",prompt:"[Konu] hakkında dikkat çekici bir sosyal medya gönderisi, etkileşim çağrısı ve beş ilgili etiket yaz. Abartıdan kaçın."},{label:"Görsel üretim istemi",prompt:"[Konu] için özne, kompozisyon, ışık, görsel stil, renk paleti, arka plan ve en-boy oranını belirten ayrıntılı bir görsel üretim istemi yaz."}],
    noProjects: "Önce bir proje oluşturun.", chooseProject: "Proje seçin",
    connection: "Hizmete bağlanılamadı.", engineMissing: "Etkin bir metin motoru yok. Önce yerel motoru kurup etkinleştirin.", localNote: "Yalnızca metin. Yerel motor etkin değilse işler kuyrukta kalır.",
  },
  de: { queueRetrying:"Wird erneut versucht",failureTitle:"Fehlerkategorien",failureUnavailable:"Anbieter nicht verfügbar",failureRejected:"Anbieter hat abgelehnt",failureLease:"Worker-Lease abgelaufen",failureSafety:"Durch Sicherheit blockiert",failureQuality:"Qualitätsprüfung",failureOther:"Sonstige Fehler",queueTitle:"Generierungswarteschlange",queueTotal:"Aufträge gesamt",queueQueued:"Wartend",queueRunning:"In Bearbeitung",queueSucceeded:"Erfolgreich",queueFailed:"Fehlgeschlagen",
    title: "KI-Textgenerierung", intro: "Senden Sie einen Prompt an die aktivierte lokale Engine.",
    project: "Projekt", language: "Ausgabesprache", prompt: "Generierungs-Prompt", placeholder: "Schreibe ein kurzes Videoskript über...",
    submit: "Generierung starten", waiting: "Wird gesendet...", queued: "In Warteschlange", running: "Wird erstellt",
    succeeded: "Generierung abgeschlossen", failed: "Generierung fehlgeschlagen", download: "Erzeugten Text herunterladen", preview: "Text anzeigen", previewLoading: "Text wird geladen...", previewError: "Text konnte nicht angezeigt werden.", copyText: "Text kopieren", copied: "Text kopiert.", copyError: "Text konnte nicht kopiert werden; bitte manuell markieren und kopieren.", downloadEdited: "Bearbeitete Version herunterladen", templateLabel: "Mit einer Vorlage beginnen", historyTitle: "Letzte Anfragen", historyEmpty: "Noch keine Generierungsaufträge.", reopenJob: "Öffnen", reusePrompt: "Prompt wiederverwenden", templates: [{label:"Kurzes Videoskript",prompt:"Schreibe ein 30–45 Sekunden langes Videoskript auf Deutsch über [Thema]. Mit starkem Einstieg, klarer Erklärung, Fazit und Handlungsaufforderung. Keine unbelegten Behauptungen."},{label:"Lernartikel",prompt:"Schreibe einen klaren Lernartikel über [Thema] mit Titel, Einleitung, Abschnitten, Beispiel und Fazit. Trenne Fakten von Annahmen."},{label:"Social-Media-Beitrag",prompt:"Verfasse einen ansprechenden Social-Media-Beitrag über [Thema] mit starkem Einstieg, Interaktionsaufruf und fünf passenden Hashtags. Vermeide Übertreibungen."},{label:"Bildgenerierungs-Prompt",prompt:"Erstelle einen detaillierten Bild-Prompt über [Thema] mit Motiv, Komposition, Licht, Stil, Farben, Hintergrund und Seitenverhältnis."}],
    noProjects: "Erstellen Sie zuerst ein Projekt.", chooseProject: "Projekt auswählen",
    connection: "Verbindung zum Dienst fehlgeschlagen.", engineMissing: "Keine Text-Engine aktiviert. Installieren und aktivieren Sie zuerst die lokale Engine.", localNote: "Nur Text. Ohne aktivierte lokale Engine bleiben Aufträge in der Warteschlange.",
  },
  fr: { queueRetrying:"Nouvelle tentative",failureTitle:"Catégories d’échec",failureUnavailable:"Fournisseur indisponible",failureRejected:"Demande refusée",failureLease:"Bail du worker expiré",failureSafety:"Bloqué par la sécurité",failureQuality:"Contrôle qualité",failureOther:"Autres échecs",queueTitle:"File de génération",queueTotal:"Total des tâches",queueQueued:"En attente",queueRunning:"En cours",queueSucceeded:"Réussies",queueFailed:"Échouées",
    title: "Génération de texte IA", intro: "Envoyez une consigne au moteur local activé.",
    project: "Projet", language: "Langue de sortie", prompt: "Consigne", placeholder: "Écrivez un court scénario vidéo sur...",
    submit: "Lancer la génération", waiting: "Envoi...", queued: "En attente", running: "Génération en cours",
    succeeded: "Génération terminée", failed: "Échec de la génération", download: "Télécharger le texte généré", preview: "Afficher le texte", previewLoading: "Chargement du texte...", previewError: "Impossible d’afficher le texte.", copyText: "Copier le texte", copied: "Texte copié.", copyError: "Copie impossible ; sélectionnez et copiez le texte manuellement.", downloadEdited: "Télécharger la version modifiée", templateLabel: "Commencer avec un modèle", historyTitle: "Demandes récentes", historyEmpty: "Aucune demande pour le moment.", reopenJob: "Ouvrir", reusePrompt: "Réutiliser le prompt", templates: [{label:"Script vidéo court",prompt:"Rédige un script vidéo de 30 à 45 secondes en français sur [sujet]. Ajoute une accroche forte, une explication claire, une conclusion et un appel à l’action. N’invente aucune affirmation."},{label:"Article pédagogique",prompt:"Rédige un article pédagogique clair sur [sujet], avec titre, introduction, sections, exemple et conclusion. Distingue les faits des hypothèses."},{label:"Publication sociale",prompt:"Rédige une publication engageante sur [sujet], avec une accroche, un texte utile, un appel à l’interaction et cinq hashtags pertinents. Évite les exagérations."},{label:"Prompt de génération d’image",prompt:"Rédige un prompt détaillé pour une image sur [sujet], en précisant le sujet, la composition, la lumière, le style, les couleurs, l’arrière-plan et le format."}],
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
  const [jobHistory, setJobHistory] = useState<JobHistoryItem[]>([]);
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

  function applyTemplate(templatePrompt: string) {
    setPrompt(templatePrompt);
    setMessage("");
  }

  const refreshHistory = async () => {
    try {
      const response = await fetch("/api/generation-jobs", { cache: "no-store" });
      if (response.ok) setJobHistory(await response.json() as JobHistoryItem[]);
    } catch { /* Preserve the last loaded history. */ }
  };

  useEffect(() => { void refreshHistory(); }, []);
  useEffect(() => { if (job?.status) void refreshHistory(); }, [job?.status]);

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
      void refreshHistory();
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
      <div className="generation-template-picker"><label>{labels.templateLabel}</label><div>{labels.templates.map((template, index) => <button key={index} type="button" className="secondary-button" disabled={busy} onClick={() => applyTemplate(template.prompt)}>{template.label}</button>)}</div></div>
      <label>{labels.prompt}
        <textarea value={prompt} onChange={(event) => setPrompt(event.target.value)} maxLength={10000} rows={5} required disabled={busy} placeholder={labels.placeholder} />
      </label>
      <button type="submit" disabled={busy || checkingEngine || !engineReady || !projects.length || !prompt.trim()}>{busy ? labels.waiting : labels.submit}</button>
    </form>
    <section className="generation-job-history"><h3>{labels.historyTitle}</h3>{jobHistory.length ? <ul>{jobHistory.slice(0,8).map((item) => <li key={item.id}><div><strong>{item.status === "succeeded" ? labels.succeeded : item.status === "failed" ? labels.failed : item.status === "running" ? labels.running : labels.queued}</strong><span>{item.prompt?.slice(0,100) || item.id}</span></div><div className="generation-history-actions"><button type="button" className="secondary-button" onClick={() => { setJob(item); setPreviewText(""); setMessage(""); }}>{labels.reopenJob}</button><button type="button" className="secondary-button" onClick={() => { setPrompt(item.prompt); setProjectId(item.project_id); setLanguage(item.language); setJob(null); setPreviewText(""); setMessage(""); }}>{labels.reusePrompt}</button></div></li>)}</ul> : <p className="muted">{labels.historyEmpty}</p>}</section>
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
