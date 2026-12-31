"use client";

import { useMemo, useState } from "react";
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
  pass: string; review: string; notice: string; error: string;
}> = {
  fa: { title: "تبدیل گفتار فارسی به متن", segments: "قطعه‌های زمان‌بندی‌شده", editTranscript: "متن را در صورت نیاز اصلاح کنید", reviewTranscript: "ارزیابی متن اصلاح‌شده", reviewing: "در حال ارزیابی…", exportSrt: "دریافت زیرنویس SRT", cueText: "متن زیرنویس", cueHelp: "برای خروجی SRT، متن هر قطعه را در همین بخش اصلاح کنید؛ اصلاح کادر بالایی به‌تنهایی متن قطعه‌ها را تغییر نمی‌دهد.", intro: "فایل صوتی بارگذاری‌شده را با موتور محلی بررسی کنید؛ نتیجه خودکار است و نیاز به بازبینی دارد.", choose: "انتخاب فایل صوتی", run: "تبدیل و ارزیابی", running: "در حال پردازش…", noAudio: "ابتدا یک فایل صوتی بارگذاری کنید.", selectAudio: "یک فایل صوتی انتخاب کنید", transcript: "متن تشخیص‌داده‌شده", speed: "سرعت گفتار تخمینی", pass: "بررسی اولیه مناسب", review: "نیازمند بازبینی", notice: "تشخیص خودکار ممکن است اشتباه داشته باشد؛ به‌ویژه نام‌ها و اصطلاحات حقوقی را کنترل کنید.", error: "پردازش انجام نشد." },
  en: { title: "Persian speech to text", segments: "Timestamped segments", editTranscript: "Edit the transcript if needed", reviewTranscript: "Evaluate corrected transcript", reviewing: "Evaluating…", exportSrt: "Download SRT subtitles", cueText: "Subtitle text", cueHelp: "Edit each cue here before exporting SRT. Editing the transcript above does not automatically rewrite timed cues.", intro: "Transcribe an uploaded audio file locally. Automatic results require review.", choose: "Choose audio", run: "Transcribe and check", running: "Processing…", noAudio: "Upload an audio file first.", selectAudio: "Select an audio file", transcript: "Recognized transcript", speed: "Estimated speech rate", pass: "Initial checks passed", review: "Review required", notice: "Automatic transcription can be wrong. Check names and specialist terms.", error: "Processing failed." },
  ar: { title: "تحويل الكلام الفارسي إلى نص", segments: "المقاطع مع التوقيت", editTranscript: "عدّل النص عند الحاجة", reviewTranscript: "تقييم النص المصحح", reviewing: "جارٍ التقييم…", exportSrt: "تنزيل ترجمة SRT", cueText: "نص الترجمة", cueHelp: "عدّل نص كل مقطع هنا قبل تصدير SRT؛ تعديل النص أعلاه لا يغيّر المقاطع الموقّتة تلقائياً.", intro: "حوّل ملفاً صوتياً مرفوعاً محلياً؛ النتيجة الآلية تحتاج إلى مراجعة.", choose: "اختر ملفاً صوتياً", run: "تحويل وفحص", running: "جارٍ المعالجة…", noAudio: "ارفع ملفاً صوتياً أولاً.", selectAudio: "اختر ملفاً صوتياً", transcript: "النص المتعرّف عليه", speed: "سرعة الكلام المقدّرة", pass: "اجتاز الفحص الأولي", review: "يتطلب المراجعة", notice: "قد يحتوي التفريغ الآلي على أخطاء؛ راجع الأسماء والمصطلحات.", error: "فشلت المعالجة." },
  tr: { title: "Farsça konuşmayı metne çevir", segments: "Zaman damgalı bölümler", editTranscript: "Gerekirse metni düzenleyin", reviewTranscript: "Düzeltilmiş metni değerlendir", reviewing: "Değerlendiriliyor…", exportSrt: "SRT altyazısını indir", cueText: "Altyazı metni", cueHelp: "SRT dışa aktarmadan önce her altyazı parçasını burada düzenleyin.", intro: "Yüklenen ses dosyasını yerel olarak yazıya dökün. Otomatik sonuç gözden geçirilmelidir.", choose: "Ses dosyası seç", run: "Dönüştür ve denetle", running: "İşleniyor…", noAudio: "Önce bir ses dosyası yükleyin.", selectAudio: "Bir ses dosyası seçin", transcript: "Tanınan metin", speed: "Tahmini konuşma hızı", pass: "İlk kontroller başarılı", review: "İnceleme gerekli", notice: "Otomatik döküm hatalı olabilir; adları ve terimleri kontrol edin.", error: "İşlem başarısız." },
  de: { title: "Persische Sprache zu Text", segments: "Zeitmarkierte Abschnitte", editTranscript: "Text bei Bedarf bearbeiten", reviewTranscript: "Korrigierten Text prüfen", reviewing: "Wird geprüft…", exportSrt: "SRT-Untertitel herunterladen", cueText: "Untertiteltext", cueHelp: "Bearbeiten Sie jeden Untertitelabschnitt hier vor dem SRT-Export.", intro: "Eine hochgeladene Audiodatei lokal transkribieren. Automatische Ergebnisse müssen geprüft werden.", choose: "Audiodatei wählen", run: "Transkribieren und prüfen", running: "Wird verarbeitet…", noAudio: "Bitte zuerst eine Audiodatei hochladen.", selectAudio: "Audiodatei auswählen", transcript: "Erkannter Text", speed: "Geschätzte Sprechgeschwindigkeit", pass: "Erste Prüfung bestanden", review: "Überprüfung erforderlich", notice: "Automatische Transkription kann Fehler enthalten. Namen und Fachbegriffe prüfen.", error: "Verarbeitung fehlgeschlagen." },
  fr: { title: "Transcription du persan", segments: "Segments horodatés", editTranscript: "Modifiez le texte si nécessaire", reviewTranscript: "Évaluer le texte corrigé", reviewing: "Évaluation…", exportSrt: "Télécharger les sous-titres SRT", cueText: "Texte du sous-titre", cueHelp: "Modifiez chaque segment ici avant l’export SRT.", intro: "Transcrivez localement un fichier audio envoyé. Le résultat automatique doit être vérifié.", choose: "Choisir un fichier audio", run: "Transcrire et vérifier", running: "Traitement…", noAudio: "Veuillez d’abord importer un fichier audio.", selectAudio: "Sélectionner un fichier audio", transcript: "Texte reconnu", speed: "Débit estimé", pass: "Contrôle initial réussi", review: "Vérification nécessaire", notice: "La transcription automatique peut comporter des erreurs. Vérifiez les noms et les termes.", error: "Échec du traitement." },
};

export default function SpeechTranscriptionPanel({ locale, media }: { locale: Locale; media: MediaAsset[] }) {
  const strings = copy[locale];
  const audioFiles = useMemo(() => media.filter((asset) => asset.mime_type.startsWith("audio/")), [media]);
  const [assetId, setAssetId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<SpeechResult | null>(null);
  const [draft, setDraft] = useState("");
  const [reviewBusy, setReviewBusy] = useState(false);
  const [editedSegments, setEditedSegments] = useState<Array<{ start_seconds: number; end_seconds: number; text: string }>>([]);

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
    {audioFiles.length ? <>
      <div className="speech-controls">
        <label htmlFor="speech-asset">{strings.choose}</label>
        <select id="speech-asset" value={assetId} onChange={(event) => { setAssetId(event.target.value); setResult(null); setError(""); }}>
          <option value="">{strings.selectAudio}</option>
          {audioFiles.map((asset) => <option key={asset.id} value={asset.id}>{asset.filename}</option>)}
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
      {editedSegments.length > 0 && <div className="speech-segments">
        <h3>{strings.segments}</h3>
        <p className="muted">{strings.cueHelp}</p>
        <ol dir="rtl">
          {editedSegments.map((segment, index) => <li key={index}>
            <span className="speech-segment-time">{segment.start_seconds.toFixed(2)}s – {segment.end_seconds.toFixed(2)}s</span>
            <label className="speech-edit-label" htmlFor={"speech-segment-" + index}>{strings.cueText} {index + 1}</label>
            <textarea id={"speech-segment-" + index} className="speech-edit-area speech-cue-area" dir="rtl" value={segment.text} onChange={(event) => updateSegment(index, event.target.value)} maxLength={4000} />
          </li>)}
        </ol>
        <button type="button" className="speech-review-button" onClick={downloadSrt}>{strings.exportSrt}</button>
      </div>}
      {typeof result.estimated_words_per_minute === "number" && <p className="muted">{strings.speed}: {result.estimated_words_per_minute} {locale === "fa" ? "واژه در دقیقه" : "WPM"}</p>}
      {result.checks?.map((check) => <p className="speech-check" key={check.code}><span aria-hidden="true">{check.passed ? "✓" : "!"}</span> {check.message}</p>)}
      <p className="muted">{result.notice ?? strings.notice}</p>
    </div>}
  </section>;
}
