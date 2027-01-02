"use client";

import { useMemo, useRef, useState } from "react";
import type { Locale } from "../lib/i18n/locales";

type MediaAsset = {
  id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  created_at: string;
};

type SpeechResult = {
  detail?: string;
  normalized_transcript?: string;
  status?: string;
  estimated_words_per_minute?: number;
  engine?: string;
  notice?: string;
  duration_seconds?: number;
  checks?: Array<{ code: string; passed: boolean; message: string }>;
  segments?: Array<{ start_seconds: number; end_seconds: number; text: string }>;
};

const copy: Record<Locale, {
  title: string; intro: string; choose: string; run: string; running: string; segments: string; editTranscript: string; reviewTranscript: string; reviewing: string; exportSrt: string; cueText: string; cueHelp: string;
  noAudio: string; selectAudio: string; transcript: string; speed: string;
  pass: string; review: string; notice: string; error: string; preview: string; chooseVideo: string; syncNote: string; previewError: string; jump: string; burn: string; rendering: string; downloadRendered: string; trimTitle: string; trimStart: string; trimEnd: string; trimAction: string; trimming: string; trimDuration: string; setTrimStartHere: string; setTrimEndHere: string; quarantinedOutput: string;
}> = {
  fa: { title: "تبدیل گفتار فارسی به متن", segments: "قطعه‌های زمان‌بندی‌شده", editTranscript: "متن را در صورت نیاز اصلاح کنید", reviewTranscript: "ارزیابی متن اصلاح‌شده", reviewing: "در حال ارزیابی…", exportSrt: "دریافت زیرنویس SRT", cueText: "متن زیرنویس", cueHelp: "برای خروجی SRT، متن هر قطعه را در همین بخش اصلاح کنید؛ اصلاح کادر بالایی به‌تنهایی متن قطعه‌ها را تغییر نمی‌دهد.", intro: "فایل صوتی یا ویدئویی بارگذاری‌شده را با موتور محلی به متن تبدیل کنید؛ نتیجه خودکار است و نیاز به بازبینی دارد.", choose: "انتخاب فایل صوتی یا ویدئو", run: "تبدیل و ارزیابی", running: "در حال پردازش…", noAudio: "ابتدا یک فایل صوتی یا ویدئویی بارگذاری کنید.", selectAudio: "یک فایل صوتی انتخاب کنید", transcript: "متن تشخیص‌داده‌شده", speed: "سرعت گفتار تخمینی", pass: "بررسی اولیه مناسب", review: "نیازمند بازبینی", notice: "تشخیص خودکار ممکن است اشتباه داشته باشد؛ به‌ویژه نام‌ها و اصطلاحات حقوقی را کنترل کنید.", error: "پردازش انجام نشد.", preview: "پیش‌نمایش ویدئو و زیرنویس", chooseVideo: "انتخاب ویدئو", syncNote: "برای هماهنگی دقیق، صدای ویدئو و فایل صوتیِ تبدیل‌شده باید از یک نقطه شروع شده باشند.", previewError: "پیش‌نمایش ویدئو بارگذاری نشد.", jump: "رفتن به این بخش", burn: "ساخت ویدئوی نهایی با زیرنویس", rendering: "در حال ساخت ویدئوی نهایی…", downloadRendered: "دریافت ویدئوی پردازش‌شده", trimTitle: "برش ویدئو", trimStart: "شروع برش (ثانیه)", trimEnd: "پایان برش (ثانیه)", trimAction: "ساخت کلیپ برش‌خورده", trimming: "در حال برش ویدئو…", trimDuration: "مدت ویدئو", setTrimStartHere: "شروع از زمان فعلی", setTrimEndHere: "پایان در زمان فعلی", quarantinedOutput: "خروجی ساخته شد اما تا تأیید ایمنی رسانه در قرنطینه می‌ماند و فعلاً قابل دریافت نیست." },
  en: { title: "Persian speech to text", segments: "Timestamped segments", editTranscript: "Edit the transcript if needed", reviewTranscript: "Evaluate corrected transcript", reviewing: "Evaluating…", exportSrt: "Download SRT subtitles", cueText: "Subtitle text", cueHelp: "Edit each cue here before exporting SRT. Editing the transcript above does not automatically rewrite timed cues.", intro: "Transcribe an uploaded audio or video file locally. Automatic results require review.", choose: "Choose audio or video", run: "Transcribe and check", running: "Processing…", noAudio: "Upload an audio or video file first.", selectAudio: "Select an audio file", transcript: "Recognized transcript", speed: "Estimated speech rate", pass: "Initial checks passed", review: "Review required", notice: "Automatic transcription can be wrong. Check names and specialist terms.", error: "Processing failed.", preview: "Video and subtitle preview", chooseVideo: "Choose video", syncNote: "For accurate sync, the video audio and the transcribed audio must share the same starting point.", previewError: "The video preview could not be loaded.", jump: "Jump to cue", burn: "Render final video with subtitles", rendering: "Rendering final video…", downloadRendered: "Download processed video", trimTitle: "Trim video", trimStart: "Start (seconds)", trimEnd: "End (seconds)", trimAction: "Create trimmed clip", trimming: "Trimming video…", trimDuration: "Video duration", setTrimStartHere: "Set start to current time", setTrimEndHere: "Set end to current time", quarantinedOutput: "The output was created but remains quarantined and cannot be downloaded until media safety approval is available." },
  ar: { title: "تحويل الكلام الفارسي إلى نص", segments: "المقاطع مع التوقيت", editTranscript: "عدّل النص عند الحاجة", reviewTranscript: "تقييم النص المصحح", reviewing: "جارٍ التقييم…", exportSrt: "تنزيل ترجمة SRT", cueText: "نص الترجمة", cueHelp: "عدّل نص كل مقطع هنا قبل تصدير SRT؛ تعديل النص أعلاه لا يغيّر المقاطع الموقّتة تلقائياً.", intro: "حوّل ملفاً صوتياً أو فيديو مرفوعاً محلياً؛ النتيجة الآلية تحتاج إلى مراجعة.", choose: "اختر ملفاً صوتياً أو فيديو", run: "تحويل وفحص", running: "جارٍ المعالجة…", noAudio: "ارفع ملفاً صوتياً أو فيديو أولاً.", selectAudio: "اختر ملفاً صوتياً", transcript: "النص المتعرّف عليه", speed: "سرعة الكلام المقدّرة", pass: "اجتاز الفحص الأولي", review: "يتطلب المراجعة", notice: "قد يحتوي التفريغ الآلي على أخطاء؛ راجع الأسماء والمصطلحات.", error: "فشلت المعالجة.", preview: "معاينة الفيديو والترجمة", chooseVideo: "اختر فيديو", syncNote: "للمزامنة الدقيقة، يجب أن يبدأ صوت الفيديو والصوت الذي تم تفريغه من النقطة نفسها.", previewError: "تعذر تحميل معاينة الفيديو.", jump: "انتقل إلى المقطع", burn: "إنشاء الفيديو النهائي مع الترجمة", rendering: "جارٍ إنشاء الفيديو النهائي…", downloadRendered: "تنزيل الفيديو المعالج", trimTitle: "قص الفيديو", trimStart: "البداية (ثوانٍ)", trimEnd: "النهاية (ثوانٍ)", trimAction: "إنشاء مقطع مقصوص", trimming: "جارٍ قص الفيديو…", trimDuration: "مدة الفيديو", setTrimStartHere: "تعيين البداية عند الوقت الحالي", setTrimEndHere: "تعيين النهاية عند الوقت الحالي", quarantinedOutput: "تم إنشاء الملف لكنه يبقى في الحجر ولا يمكن تنزيله حتى تتوفر موافقة فحص سلامة الوسائط." },
  tr: { title: "Farsça konuşmayı metne çevir", segments: "Zaman damgalı bölümler", editTranscript: "Gerekirse metni düzenleyin", reviewTranscript: "Düzeltilmiş metni değerlendir", reviewing: "Değerlendiriliyor…", exportSrt: "SRT altyazısını indir", cueText: "Altyazı metni", cueHelp: "SRT dışa aktarmadan önce her altyazı parçasını burada düzenleyin.", intro: "Yüklenen ses veya video dosyasını yerel olarak yazıya dökün. Otomatik sonuç gözden geçirilmelidir.", choose: "Ses veya video dosyası seç", run: "Dönüştür ve denetle", running: "İşleniyor…", noAudio: "Önce bir ses veya video dosyası yükleyin.", selectAudio: "Bir ses dosyası seçin", transcript: "Tanınan metin", speed: "Tahmini konuşma hızı", pass: "İlk kontroller başarılı", review: "İnceleme gerekli", notice: "Otomatik döküm hatalı olabilir; adları ve terimleri kontrol edin.", error: "İşlem başarısız.", preview: "Video ve altyazı önizlemesi", chooseVideo: "Video seç", syncNote: "Doğru eşitleme için video sesi ve yazıya dökülen ses aynı noktadan başlamalıdır.", previewError: "Video önizlemesi yüklenemedi.", jump: "Altyazıya git", burn: "Altyazılı son videoyu oluştur", rendering: "Son video oluşturuluyor…", downloadRendered: "İşlenmiş videoyu indir", trimTitle: "Videoyu kırp", trimStart: "Başlangıç (saniye)", trimEnd: "Bitiş (saniye)", trimAction: "Kırpılmış klip oluştur", trimming: "Video kırpılıyor…", trimDuration: "Video süresi", setTrimStartHere: "Başlangıcı geçerli zamana ayarla", setTrimEndHere: "Bitişi geçerli zamana ayarla", quarantinedOutput: "Çıktı oluşturuldu ancak medya güvenliği onayı alınana kadar karantinada kalır ve indirilemez." },
  de: { title: "Persische Sprache zu Text", segments: "Zeitmarkierte Abschnitte", editTranscript: "Text bei Bedarf bearbeiten", reviewTranscript: "Korrigierten Text prüfen", reviewing: "Wird geprüft…", exportSrt: "SRT-Untertitel herunterladen", cueText: "Untertiteltext", cueHelp: "Bearbeiten Sie jeden Untertitelabschnitt hier vor dem SRT-Export.", intro: "Eine hochgeladene Audio- oder Videodatei lokal transkribieren. Automatische Ergebnisse müssen geprüft werden.", choose: "Audio- oder Videodatei wählen", run: "Transkribieren und prüfen", running: "Wird verarbeitet…", noAudio: "Bitte zuerst eine Audio- oder Videodatei hochladen.", selectAudio: "Audiodatei auswählen", transcript: "Erkannter Text", speed: "Geschätzte Sprechgeschwindigkeit", pass: "Erste Prüfung bestanden", review: "Überprüfung erforderlich", notice: "Automatische Transkription kann Fehler enthalten. Namen und Fachbegriffe prüfen.", error: "Verarbeitung fehlgeschlagen.", preview: "Video- und Untertitelvorschau", chooseVideo: "Video auswählen", syncNote: "Für eine genaue Synchronisierung müssen Videoton und transkribiertes Audio am selben Punkt beginnen.", previewError: "Die Videovorschau konnte nicht geladen werden.", jump: "Zu diesem Cue springen", burn: "Finales Video mit Untertiteln rendern", rendering: "Finales Video wird erstellt…", downloadRendered: "Bearbeitetes Video herunterladen", trimTitle: "Video zuschneiden", trimStart: "Start (Sekunden)", trimEnd: "Ende (Sekunden)", trimAction: "Zuschnitt erstellen", trimming: "Video wird zugeschnitten…", trimDuration: "Videodauer", setTrimStartHere: "Start auf aktuelle Zeit setzen", setTrimEndHere: "Ende auf aktuelle Zeit setzen", quarantinedOutput: "Die Ausgabe wurde erstellt, bleibt aber bis zur Medien-Sicherheitsfreigabe unter Quarantäne und kann nicht heruntergeladen werden." },
  fr: { title: "Transcription du persan", segments: "Segments horodatés", editTranscript: "Modifiez le texte si nécessaire", reviewTranscript: "Évaluer le texte corrigé", reviewing: "Évaluation…", exportSrt: "Télécharger les sous-titres SRT", cueText: "Texte du sous-titre", cueHelp: "Modifiez chaque segment ici avant l’export SRT.", intro: "Transcrivez localement un fichier audio ou vidéo envoyé. Le résultat automatique doit être vérifié.", choose: "Choisir un fichier audio ou vidéo", run: "Transcrire et vérifier", running: "Traitement…", noAudio: "Veuillez d’abord importer un fichier audio ou vidéo.", selectAudio: "Sélectionner un fichier audio", transcript: "Texte reconnu", speed: "Débit estimé", pass: "Contrôle initial réussi", review: "Vérification nécessaire", notice: "La transcription automatique peut comporter des erreurs. Vérifiez les noms et les termes.", error: "Échec du traitement.", preview: "Aperçu vidéo et sous-titres", chooseVideo: "Choisir une vidéo", syncNote: "Pour une synchronisation précise, l’audio vidéo et l’audio transcrit doivent commencer au même point.", previewError: "Impossible de charger l’aperçu vidéo.", jump: "Aller à ce segment", burn: "Créer la vidéo finale sous-titrée", rendering: "Création de la vidéo finale…", downloadRendered: "Télécharger la vidéo traitée", trimTitle: "Rogner la vidéo", trimStart: "Début (secondes)", trimEnd: "Fin (secondes)", trimAction: "Créer le clip rogné", trimming: "Rognage de la vidéo…", trimDuration: "Durée de la vidéo", setTrimStartHere: "Définir le début à l’instant actuel", setTrimEndHere: "Définir la fin à l’instant actuel", quarantinedOutput: "Le fichier a été créé, mais reste en quarantaine et ne peut pas être téléchargé avant l’approbation de sécurité des médias." },
};

export default function SpeechTranscriptionPanel({ locale, media }: { locale: Locale; media: MediaAsset[] }) {
  const strings = copy[locale];
  const transcribableFiles = useMemo(() => media.filter((asset) => asset.mime_type.startsWith("audio/") || asset.mime_type.startsWith("video/")), [media]);
  const [assetId, setAssetId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<SpeechResult | null>(null);
  const [draft, setDraft] = useState("");
  const [reviewBusy, setReviewBusy] = useState(false);
  const [editedSegments, setEditedSegments] = useState<Array<{ start_seconds: number; end_seconds: number; text: string }>>([]);
  const videoFiles = useMemo(() => media.filter((asset) => asset.mime_type.startsWith("video/")), [media]);
  const [videoAssetId, setVideoAssetId] = useState("");
  const [playbackTime, setPlaybackTime] = useState(0);
  const [previewError, setPreviewError] = useState(false);
  const [renderBusy, setRenderBusy] = useState(false);
  const [trimStart, setTrimStart] = useState("0");
  const [trimEnd, setTrimEnd] = useState("30");
  const [videoDuration, setVideoDuration] = useState(0);
  const [trimBusy, setTrimBusy] = useState(false);
  const [renderedAsset, setRenderedAsset] = useState<{ id: string; filename: string; safety_status?: string } | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const activeCue = editedSegments.find((segment) => playbackTime >= segment.start_seconds && playbackTime < segment.end_seconds && segment.text.trim());

  async function transcribe() {
    if (!assetId || busy) return;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const response = await fetch("/api/quality/speech/assets/" + assetId + "/transcribe", {
        method: "POST",
        cache: "no-store",
      });
      const data = await response.json() as SpeechResult;
      if (!response.ok) {
        setError(data.detail ?? strings.error);
        return;
      }
      setResult(data);
      setDraft(data.normalized_transcript ?? "");
      setEditedSegments(data.segments ?? []);
    } catch {
      setError(strings.error);
    } finally {
      setBusy(false);
    }
  }

  async function reviewCorrectedTranscript() {
    if (!result?.duration_seconds || !draft.trim() || reviewBusy) return;
    setReviewBusy(true);
    setError("");
    try {
      const response = await fetch("/api/quality/speech/preflight", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({
          transcript: draft,
          duration_seconds: result.duration_seconds,
          segments: editedSegments,
        }),
      });
      const data = await response.json() as SpeechResult;
      if (!response.ok) {
        setError(data.detail ?? strings.error);
        return;
      }
      setResult({ ...result, ...data, segments: result.segments });
      setDraft(data.normalized_transcript ?? draft);
    } catch {
      setError(strings.error);
    } finally {
      setReviewBusy(false);
    }
  }

  async function burnSubtitles() {
    if (!videoAssetId || !editedSegments.length || renderBusy) return;
    setRenderBusy(true);
    setError("");
    setRenderedAsset(null);
    try {
      const response = await fetch("/api/media/" + videoAssetId + "/burn-subtitles", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({ cues: editedSegments }),
      });
      const data = await response.json() as { id?: string; filename?: string; safety_status?: string; detail?: string };
      if (!response.ok || !data.id || !data.filename) {
        setError(data.detail ?? strings.error);
        return;
      }
      setRenderedAsset({ id: data.id, filename: data.filename, safety_status: data.safety_status });
    } catch {
      setError(strings.error);
    } finally {
      setRenderBusy(false);
    }
  }

  async function trimSelectedVideo() {
    if (!videoAssetId || trimBusy) return;
    const start = Number(trimStart);
    const end = Number(trimEnd);
    if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end <= start || end - start > 600 || (videoDuration > 0 && end > videoDuration + 0.05)) {
      setError(locale === "fa" ? "بازه برش نامعتبر است؛ پایان باید داخل مدت ویدئو و طول کلیپ حداکثر ۶۰۰ ثانیه باشد." : "Invalid trim range. The end must be within the video and the clip no longer than 600 seconds.");
      return;
    }
    setTrimBusy(true);
    setError("");
    setRenderedAsset(null);
    try {
      const response = await fetch("/api/media/" + videoAssetId + "/trim", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({ start_seconds: start, end_seconds: end }),
      });
      const data = await response.json() as { id?: string; filename?: string; detail?: string };
      if (!response.ok || !data.id || !data.filename) {
        setError(data.detail ?? strings.error);
        return;
      }
      setRenderedAsset({ id: data.id, filename: data.filename });
    } catch {
      setError(strings.error);
    } finally {
      setTrimBusy(false);
    }
  }

  function jumpToCue(seconds: number) {
    if (!videoRef.current) return;
    videoRef.current.currentTime = Math.max(0, seconds);
    void videoRef.current.play().catch(() => undefined);
  }

  function updateSegment(index: number, text: string) {
    setEditedSegments((current) => current.map((segment, i) => i === index ? { ...segment, text } : segment));
  }

  function downloadSrt() {
    const cues = editedSegments
      .filter((segment) => segment.text.trim() && Number.isFinite(segment.start_seconds) &&
        Number.isFinite(segment.end_seconds) && segment.start_seconds >= 0 &&
        segment.end_seconds > segment.start_seconds)
      .map((segment, index) => {
        const stamp = (seconds: number) => {
          const totalMs = Math.max(0, Math.round(seconds * 1000));
          const hours = Math.floor(totalMs / 3600000);
          const minutes = Math.floor((totalMs % 3600000) / 60000);
          const secs = Math.floor((totalMs % 60000) / 1000);
          const millis = totalMs % 1000;
          return [hours, minutes, secs].map((part) => String(part).padStart(2, "0")).join(":") + "," + String(millis).padStart(3, "0");
        };
        const subtitleText = segment.text.trim().replace(/\r?\n/g, " ");
        return (index + 1) + "\n" + stamp(segment.start_seconds) + " --> " + stamp(segment.end_seconds) + "\n" + subtitleText + "\n";
      });
    if (!cues.length) return;
    const blob = new Blob(["\uFEFF", cues.join("\n")], { type: "application/x-subrip;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "persian-subtitles.srt";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <section className="speech-panel" aria-labelledby="speech-panel-title">
    <div className="section-heading"><div><p className="eyebrow">AI SPEECH QUALITY</p><h2 id="speech-panel-title">{strings.title}</h2></div></div>
    <p className="muted">{strings.intro}</p>
    {transcribableFiles.length ? <>
      <div className="speech-controls">
        <label htmlFor="speech-asset">{strings.choose}</label>
        <select id="speech-asset" value={assetId} onChange={(event) => { setAssetId(event.target.value); setResult(null); setError(""); }}>
          <option value="">{strings.selectAudio}</option>
          {transcribableFiles.map((asset) => <option key={asset.id} value={asset.id}>{asset.filename}</option>)}
        </select>
        <button type="button" disabled={!assetId || busy} onClick={() => void transcribe()}>{busy ? strings.running : strings.run}</button>
      </div>
    </> : <p className="empty-state">{strings.noAudio}</p>}
    {error && <p className="notice" role="alert">{error}</p>}
    {result && <div className="speech-result" aria-live="polite">
      <p className="speech-result-status">{result.status === "preflight_pass" ? strings.pass : strings.review}</p>
      <h3>{strings.transcript}</h3>
      <label className="speech-edit-label" htmlFor="speech-corrected-transcript">{strings.editTranscript}</label>
      <textarea id="speech-corrected-transcript" className="speech-edit-area" dir="rtl" value={draft} onChange={(event) => setDraft(event.target.value)} maxLength={30000} />
      <button type="button" className="speech-review-button" disabled={!draft.trim() || reviewBusy} onClick={() => void reviewCorrectedTranscript()}>{reviewBusy ? strings.reviewing : strings.reviewTranscript}</button>
      {videoFiles.length > 0 && editedSegments.length > 0 && <div className="speech-video-preview">
        <h3>{strings.preview}</h3>
        <label className="speech-edit-label" htmlFor="speech-video-asset">{strings.chooseVideo}</label>
        <select id="speech-video-asset" className="speech-video-select" value={videoAssetId} onChange={(event) => { setVideoAssetId(event.target.value); setPlaybackTime(0); setVideoDuration(0); setTrimStart("0"); setTrimEnd("30"); setPreviewError(false); setRenderedAsset(null); }}>
          <option value="">{strings.selectAudio}</option>
          {videoFiles.map((asset) => <option key={asset.id} value={asset.id}>{asset.filename}</option>)}
        </select>
        {videoAssetId && !previewError && <div className="speech-video-frame">
          <video ref={videoRef} src={"/api/media/" + videoAssetId + "/preview"} controls playsInline preload="metadata"
            onLoadedMetadata={(event) => { const duration = event.currentTarget.duration; if (Number.isFinite(duration) && duration > 0) { setVideoDuration(duration); setTrimEnd(String(Math.min(30, duration))); } }}
            onTimeUpdate={(event) => setPlaybackTime(event.currentTarget.currentTime)}
            onSeeked={(event) => setPlaybackTime(event.currentTarget.currentTime)}
            onError={() => setPreviewError(true)} />
          {activeCue && <div className="speech-video-caption" dir="auto">{activeCue.text}</div>}
        </div>}
        {previewError && <p className="notice" role="alert">{strings.previewError}</p>}
        <p className="muted">{strings.syncNote}</p>
        <div className="speech-trim-tools">
          <h4>{strings.trimTitle}</h4>
          <p className="muted">{strings.trimDuration}: {videoDuration > 0 ? videoDuration.toFixed(1) + "s" : "—"}</p>
          <div className="speech-trim-fields">
            <label>{strings.trimStart}<input type="number" min="0" max={videoDuration || undefined} step="0.1" value={trimStart} onChange={(event) => setTrimStart(event.target.value)} /></label>
            <label>{strings.trimEnd}<input type="number" min="0.1" max={videoDuration || undefined} step="0.1" value={trimEnd} onChange={(event) => setTrimEnd(event.target.value)} /></label>
          </div>
          {videoDuration > 0 && <div className="speech-trim-sliders">
            <label>{strings.trimStart}
              <input aria-label={strings.trimStart} type="range" min="0" max={videoDuration} step="0.1" value={Math.min(videoDuration, Math.max(0, Number(trimStart) || 0))} onChange={(event) => setTrimStart(event.target.value)} />
            </label>
            <label>{strings.trimEnd}
              <input aria-label={strings.trimEnd} type="range" min="0" max={videoDuration} step="0.1" value={Math.min(videoDuration, Math.max(0, Number(trimEnd) || 0))} onChange={(event) => setTrimEnd(event.target.value)} />
            </label>
          </div>}
          <div className="speech-trim-actions">
            <button type="button" onClick={() => setTrimStart(playbackTime.toFixed(1))} disabled={!videoDuration}>{strings.setTrimStartHere}</button>
            <button type="button" onClick={() => setTrimEnd(playbackTime.toFixed(1))} disabled={!videoDuration}>{strings.setTrimEndHere}</button>
          </div>
          <button type="button" className="speech-render-button" disabled={!videoAssetId || !videoDuration || previewError || trimBusy} onClick={() => void trimSelectedVideo()}>{trimBusy ? strings.trimming : strings.trimAction}</button>
        </div>
      </div>}
      {editedSegments.length > 0 && <div className="speech-segments">
        <h3>{strings.segments}</h3>
        <p className="muted">{strings.cueHelp}</p>
        <ol dir="rtl">
          {editedSegments.map((segment, index) => <li key={index}>
            <button type="button" className="speech-cue-jump" disabled={!videoAssetId || previewError} onClick={() => jumpToCue(segment.start_seconds)}>{strings.jump}: {segment.start_seconds.toFixed(2)}s – {segment.end_seconds.toFixed(2)}s</button>
            <label className="speech-edit-label" htmlFor={"speech-segment-" + index}>{strings.cueText} {index + 1}</label>
            <textarea id={"speech-segment-" + index} className="speech-edit-area speech-cue-area" dir="rtl" value={segment.text} onChange={(event) => updateSegment(index, event.target.value)} maxLength={4000} />
          </li>)}
        </ol>
        <div className="speech-export-actions">
          <button type="button" className="speech-review-button" onClick={downloadSrt}>{strings.exportSrt}</button>
          <button type="button" className="speech-render-button" disabled={!videoAssetId || renderBusy || !editedSegments.length} onClick={() => void burnSubtitles()}>{renderBusy ? strings.rendering : strings.burn}</button>
        </div>
        {renderedAsset && (renderedAsset.safety_status === "approved" ? <a className="speech-render-download" href={"/api/media/" + renderedAsset.id + "/download"}>{strings.downloadRendered}: {renderedAsset.filename}</a> : <p className="notice" role="status">{strings.quarantinedOutput}</p>)}
      </div>}
      {typeof result.estimated_words_per_minute === "number" && <p className="muted">{strings.speed}: {result.estimated_words_per_minute} {locale === "fa" ? "واژه در دقیقه" : "WPM"}</p>}
      {result.checks?.map((check) => <p className="speech-check" key={check.code}><span aria-hidden="true">{check.passed ? "✓" : "!"}</span> {check.message}</p>)}
      <p className="muted">{result.notice ?? strings.notice}</p>
    </div>}
  </section>;
}
