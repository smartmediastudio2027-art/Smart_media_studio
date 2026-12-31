"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { DEFAULT_LOCALE, getLocaleDirection, isLocale, LOCALES, type Locale } from "../lib/i18n/locales";
import { getMessages } from "../lib/i18n/messages";
import { useLocale } from "../lib/i18n/use-locale";
import GuidePanel from "./guide-panel";
import EngineStatusPanel from "./engine-status-panel";
import BudgetPanel from "./budget-panel";
import SpeechTranscriptionPanel from "./speech-transcription-panel";
import GenerationPanel from "./generation-panel";
import ProviderMetricsPanel from "./provider-metrics-panel";

type User = { id: string; email: string; created_at: string };
type Project = { id: string; name: string; description: string; content_language: Locale; voice_language: Locale; subtitle_language: Locale; created_at: string; updated_at: string };
type MediaAsset = { id: string; filename: string; mime_type: string; size_bytes: number; created_at: string };
type ApiError = { detail?: string };
type AssetHealth = { status?: string; score?: number; file_integrity?: { passed: boolean; method: string; coverage_percent: number }; checks?: Array<{ code: string; passed: boolean; message: string }> };

export default function StudioClient() {
  const [user, setUser] = useState<User | null>(null);
  const [locale, setLocale] = useLocale();
  const [contentLanguage, setContentLanguage] = useState<Locale>(DEFAULT_LOCALE);
  const [voiceLanguage, setVoiceLanguage] = useState<Locale>(DEFAULT_LOCALE);
  const [subtitleLanguage, setSubtitleLanguage] = useState<Locale>(DEFAULT_LOCALE);
  const t = getMessages(locale);
  const [projects, setProjects] = useState<Project[]>([]);
  const [media, setMedia] = useState<MediaAsset[]>([]);
  const [healthReports, setHealthReports] = useState<Record<string, AssetHealth>>({});
  const [checkingAsset, setCheckingAsset] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [projectName, setProjectName] = useState("");
  const [projectDescription, setProjectDescription] = useState("");
  const [registerMode, setRegisterMode] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    document.documentElement.lang = locale;
    document.documentElement.dir = getLocaleDirection(locale);
    document.title = t.appName;
  }, [locale, t.appName]);

  const loadProjects = useCallback(async () => {
    const response = await fetch("/api/projects", { cache: "no-store" });
    if (response.ok) setProjects(await response.json() as Project[]);
    else setProjects([]);
  }, []);

  const loadMedia = useCallback(async () => {
    const response = await fetch("/api/media", { cache: "no-store" });
    if (response.ok) setMedia(await response.json() as MediaAsset[]);
    else setMedia([]);
  }, []);

  useEffect(() => {
    let active = true;
    fetch("/api/auth/me", { cache: "no-store" })
      .then(async (response) => response.ok ? await response.json() as { user: User } : null)
      .then(async (data) => {
        if (active && data?.user) {
          setUser(data.user);
          const response = await fetch("/api/projects", { cache: "no-store" });
          if (response.ok && active) setProjects(await response.json() as Project[]);
          const mediaResponse = await fetch("/api/media", { cache: "no-store" });
          if (mediaResponse.ok && active) setMedia(await mediaResponse.json() as MediaAsset[]);
        }
      })
      .catch(() => { if (active) setMessage(t.connectionFailed); });
    return () => { active = false; };
  }, []);

  async function handleAuth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      if (registerMode) {
        const registration = await fetch("/api/auth/register", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, password }),
        });
        if (!registration.ok) {
          const error = await registration.json() as ApiError;
          setMessage(error.detail ?? t.registrationFailed);
          return;
        }
      }
      const response = await fetch("/api/auth/login", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!response.ok) {
        const error = await response.json() as ApiError;
        setMessage(error.detail ?? t.loginFailed);
        return;
      }
      const me = await fetch("/api/auth/me", { cache: "no-store" });
      if (!me.ok) { setMessage(t.loginProfileFailed); return; }
      const data = await me.json() as { user: User };
      setUser(data.user);
      setPassword("");
      await Promise.all([loadProjects(), loadMedia()]);
      setMessage(t.loginSuccess);
    } catch {
      setMessage(t.serviceUnavailable);
    } finally {
      setBusy(false);
    }
  }

  async function createProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!projectName.trim()) return;
    setBusy(true);
    setMessage("");
    try {
      const response = await fetch("/api/projects", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: projectName.trim(), description: projectDescription.trim(), content_language: contentLanguage, voice_language: voiceLanguage, subtitle_language: subtitleLanguage }),
      });
      if (!response.ok) {
        const error = await response.json() as ApiError;
        setMessage(error.detail ?? t.projectFailed);
        return;
      }
      setProjectName("");
      setProjectDescription("");
      setContentLanguage(DEFAULT_LOCALE);
      setVoiceLanguage(DEFAULT_LOCALE);
      setSubtitleLanguage(DEFAULT_LOCALE);
      await loadProjects();
      setMessage(t.projectCreated);
    } catch { setMessage(t.serviceUnavailable); }
    finally { setBusy(false); }
  }

  async function uploadMedia(file?: File) {
    if (!file) return;
    setBusy(true);
    setMessage("");
    try {
      const form = new FormData();
      form.append("file", file);
      const response = await fetch("/api/media", { method: "POST", body: form });
      if (!response.ok) {
        const error = await response.json() as ApiError;
        setMessage(error.detail ?? t.uploadFailed);
        return;
      }
      await loadMedia();
      setMessage(t.uploadSuccess);
    } catch { setMessage(t.serviceUnavailable); }
    finally { setBusy(false); }
  }


  async function checkMediaHealth(id: string) {
    setCheckingAsset(id);
    try {
      const response = await fetch("/api/quality/assets/" + id, { method: "POST", cache: "no-store" });
      const data = await response.json() as AssetHealth & ApiError;
      if (!response.ok) {
        setMessage(data.detail ?? t.healthError);
        return;
      }
      setHealthReports((current) => ({ ...current, [id]: data }));
    } catch {
      setMessage(t.healthError);
    } finally {
      setCheckingAsset(null);
    }
  }

  async function deleteMedia(id: string) {
    if (!window.confirm(t.deleteFileConfirm)) return;
    const response = await fetch("/api/media/" + id, { method: "DELETE" });
    if (response.ok) {
      setMedia((current) => current.filter((asset) => asset.id !== id));
      setMessage(t.fileDeleted);
    } else setMessage(t.fileDeleteFailed);
  }

  async function logout() {
    await fetch("/api/auth/logout", { method: "POST" });
    setUser(null);
    setProjects([]);
    setMedia([]);
    setMessage(t.loggedOut);
  }

  async function deleteProject(id: string) {
    if (!window.confirm(t.deleteProjectConfirm)) return;
    const response = await fetch(`/api/projects/${id}`, { method: "DELETE" });
    if (response.ok) {
      setProjects((current) => current.filter((project) => project.id !== id));
      setMessage(t.projectDeleted);
    } else setMessage(t.projectDeleteFailed);
  }

  return <main className="shell">
    <header className="topbar">
      <div className="brand-mark" aria-hidden="true"><svg viewBox="0 0 48 48" role="img"><path d="M34.5 12.5c-3.1-2.8-6.8-4.2-11.2-4.2-7.7 0-13 4.2-13 10.2 0 5.4 4.2 8.1 12.2 9.8 5.4 1.2 7.1 2.1 7.1 4.1 0 2.1-2.2 3.4-5.8 3.4-4.3 0-8.2-1.7-11.5-4.9l-4.8 5.8c4.1 3.8 9.7 5.8 16 5.8 8.2 0 13.7-4 13.7-10.7 0-5.6-3.9-8.1-12-10-5.6-1.3-7.3-2-7.3-4 0-1.8 1.8-3 4.9-3 3.3 0 6.7 1.3 9.8 3.8z" fill="currentColor"/><path d="M34 7h7v7h-7z" fill="#fff" opacity=".7"/></svg></div>
      <div><p className="eyebrow">SMART MEDIA STUDIO</p><h1>{t.appName}</h1></div>
      <div className="locale-control"><label htmlFor="locale-select">{t.localeLabel}</label><select id="locale-select" value={locale} onChange={(event) => { const value = event.target.value; if (isLocale(value)) setLocale(value); }}>{Object.entries(LOCALES).map(([code, item]) => <option key={code} value={code}>{item.label}</option>)}</select></div>
      <span className="version">{t.version}</span>
    </header>

    <GuidePanel locale={locale} isAuthenticated={Boolean(user)} />
    <EngineStatusPanel locale={locale} />

    {!user ? <section className="auth-panel" data-guide="auth-panel">
      <p className="eyebrow">{t.secureWorkspace}</p>
      <h2>{registerMode ? t.createAccount : t.signIn}</h2>
      <p className="hero-copy">{t.signInHelp}</p>
      <form className="auth-form" onSubmit={handleAuth}>
        <label htmlFor="email">{t.email}</label>
        <input id="email" type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
        <label htmlFor="password">{t.password}</label>
        <input id="password" type="password" autoComplete={registerMode ? "new-password" : "current-password"} minLength={registerMode ? 12 : 1} maxLength={128} required value={password} onChange={(event) => setPassword(event.target.value)} />
        <button type="submit" disabled={busy}>{busy ? t.wait : registerMode ? t.signUpAndIn : t.signInButton}</button>
      </form>
      <button className="text-button" type="button" onClick={() => { setRegisterMode((value) => !value); setMessage(""); }}>
        {registerMode ? t.alreadyAccount : t.noAccount}
      </button>
      {message && <p className="notice" role="status">{message}</p>}
    </section> : <section className="workspace">
      <div className="workspace-head">
        <div><p className="eyebrow">{t.yourWorkspace}</p><h2>{t.welcome}</h2><p className="muted">{user.email}</p></div>
        <button className="secondary-button" type="button" onClick={logout}>{t.logout}</button>
      </div>
      <BudgetPanel locale={locale} />
      <ProviderMetricsPanel locale={locale} />
      <GenerationPanel locale={locale} projects={projects} />
      <form className="project-form" data-guide="project-form" onSubmit={createProject}>
        <h3>{t.newProject}</h3>
        <label htmlFor="project-name">{t.projectName}</label>
        <input id="project-name" value={projectName} maxLength={120} required onChange={(event) => setProjectName(event.target.value)} placeholder={t.projectExample} />
        <label htmlFor="project-description">{t.descriptionOptional}</label>
        <textarea id="project-description" value={projectDescription} maxLength={5000} rows={3} onChange={(event) => setProjectDescription(event.target.value)} />
        <p className="muted">{t.languageSupportNote}</p>
        <div className="project-language-grid">
          <label>{t.contentLanguage}
            <select value={contentLanguage} onChange={(event) => { if (isLocale(event.target.value)) setContentLanguage(event.target.value); }}>
              {Object.entries(LOCALES).map(([code, item]) => <option key={code} value={code}>{item.label}</option>)}
            </select>
          </label>
          <label>{t.voiceLanguage}
            <select value={voiceLanguage} onChange={(event) => { if (isLocale(event.target.value)) setVoiceLanguage(event.target.value); }}>
              {Object.entries(LOCALES).map(([code, item]) => <option key={code} value={code}>{item.label}</option>)}
            </select>
          </label>
          <label>{t.subtitleLanguage}
            <select value={subtitleLanguage} onChange={(event) => { if (isLocale(event.target.value)) setSubtitleLanguage(event.target.value); }}>
              {Object.entries(LOCALES).map(([code, item]) => <option key={code} value={code}>{item.label}</option>)}
            </select>
          </label>
        </div>
        <button type="submit" disabled={busy}>{t.createProject}</button>
      </form>
      <div className="section-heading"><div><p className="eyebrow">{t.projectsEyebrow}</p><h2>{t.myProjects}</h2></div><span className="muted">{projects.length} {t.projectsCount}</span></div>
      {projects.length ? <div className="project-list">{projects.map((project) => <article className="project-card" key={project.id}>
        <div><h3>{project.name}</h3><p>{project.description || t.noDescription}</p><p className="project-language-meta">{t.contentLanguage}: {LOCALES[project.content_language].label} · {t.voiceLanguage}: {LOCALES[project.voice_language].label} · {t.subtitleLanguage}: {LOCALES[project.subtitle_language].label}</p></div>
        <button className="danger-button" type="button" onClick={() => deleteProject(project.id)}>{t.delete}</button>
      </article>)}</div> : <p className="empty-state">{t.noProjects}</p>}
      <div className="section-heading"><div><p className="eyebrow">{t.mediaEyebrow}</p><h2>{t.myMedia}</h2></div><span className="muted">{media.length} {t.filesCount}</span></div>
      <div className="media-upload" data-guide="media-upload">
        <div><h3>{t.addFile}</h3><p>{t.mediaHelp}</p></div>
        <label className="upload-button">{t.chooseUpload}
          <input type="file" accept="image/jpeg,image/png,image/webp,video/mp4,video/webm,audio/mpeg,audio/wav,audio/ogg" disabled={busy} onChange={(event) => { void uploadMedia(event.target.files?.[0]); event.currentTarget.value = ""; }} />
        </label>
      </div>
      {media.length ? <div className="media-list">{media.map((asset) => <article className="media-card" key={asset.id}>
        <div className="media-meta"><h3>{asset.filename}</h3><p>{asset.mime_type} · {(asset.size_bytes / 1024 / 1024).toFixed(2)} MB</p></div>
        <div className="media-actions"><a href={"/api/media/" + asset.id + "/download"}>{t.download}</a>{(asset.mime_type.startsWith("image/") || asset.mime_type.startsWith("video/") || asset.mime_type.startsWith("audio/")) && <button className="secondary-button" type="button" disabled={checkingAsset === asset.id} onClick={() => void checkMediaHealth(asset.id)}>{checkingAsset === asset.id ? t.healthChecking : t.healthCheck}</button>}<button className="danger-button" type="button" onClick={() => deleteMedia(asset.id)}>{t.delete}</button></div>{healthReports[asset.id] && <p className="asset-health-result" role="status">{healthReports[asset.id].file_integrity?.passed && healthReports[asset.id].status === "preflight_pass" ? t.healthPassed : t.healthFailed} · {healthReports[asset.id].score ?? 0}/100 · {healthReports[asset.id].file_integrity?.coverage_percent ?? 0}%</p>}
      </article>)}</div> : <p className="empty-state">{t.emptyMedia}</p>}
      <SpeechTranscriptionPanel locale={locale} media={media} />
      {message && <p className="notice" role="status">{message}</p>}
    </section>}

    <section className="section-heading"><div><p className="eyebrow">{t.modulesEyebrow}</p><h2>{t.modules}</h2></div><span className="muted">{t.fourModules}</span></section>
    <section className="module-grid" data-guide="module-grid">
      <article className="module-card"><div className="module-card-top"><span className="module-index">۰۱</span><span className="module-art" aria-hidden="true"><svg viewBox="0 0 48 48"><path d="M10 8h28v32H10z" /><path d="M16 17h16M16 24h16M16 31h10" /><path d="m31 35 7-7" /></svg></span></div><h3>{t.ideaScript}</h3><p>{t.ideaHelp}</p><span className="status">{t.roadmap}</span></article>
      <article className="module-card"><div className="module-card-top"><span className="module-index">۰۲</span><span className="module-art" aria-hidden="true"><svg viewBox="0 0 48 48"><circle cx="24" cy="17" r="8"/><path d="M9 41c1-9 6-14 15-14s14 5 15 14" /><path d="M35 9h7v7" /></svg></span></div><h3>{t.characters}</h3><p>{t.charactersHelp}</p><span className="status">{t.roadmap}</span></article>
      <article className="module-card"><div className="module-card-top"><span className="module-index">۰۳</span><span className="module-art" aria-hidden="true"><svg viewBox="0 0 48 48"><rect x="7" y="10" width="34" height="28" rx="5"/><path d="m20 17 12 7-12 7z" /><path d="M13 5h22" /></svg></span></div><h3>{t.imageVideo}</h3><p>{t.imageVideoHelp}</p><span className="status">{t.roadmap}</span></article>
      <article className="module-card"><div className="module-card-top"><span className="module-index">۰۴</span><span className="module-art" aria-hidden="true"><svg viewBox="0 0 48 48"><path d="M7 25h5l4-12 7 23 6-19 4 8h8" /><path d="M8 7h32v34H8z" opacity=".28"/></svg></span></div><h3>{t.audioDubbing}</h3><p>{t.audioHelp}</p><span className="status">{t.roadmap}</span></article>
    </section>
    <footer><span>{t.securityFooter}</span><span>{t.noPaid}</span></footer>
  </main>;
}
