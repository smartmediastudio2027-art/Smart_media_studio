"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { DEFAULT_LOCALE, getLocaleDirection, isLocale, LOCALES, type Locale } from "../lib/i18n/locales";
import { getMessages } from "../lib/i18n/messages";
import { useLocale } from "../lib/i18n/use-locale";
import GuidePanel from "./guide-panel";

type User = { id: string; email: string; created_at: string };
type Project = { id: string; name: string; description: string; content_language: Locale; voice_language: Locale; subtitle_language: Locale; created_at: string; updated_at: string };
type MediaAsset = { id: string; filename: string; mime_type: string; size_bytes: number; created_at: string };
type ApiError = { detail?: string };

export default function StudioClient() {
  const [user, setUser] = useState<User | null>(null);
  const [locale, setLocale] = useLocale();
  const [contentLanguage, setContentLanguage] = useState<Locale>(DEFAULT_LOCALE);
  const [voiceLanguage, setVoiceLanguage] = useState<Locale>(DEFAULT_LOCALE);
  const [subtitleLanguage, setSubtitleLanguage] = useState<Locale>(DEFAULT_LOCALE);
  const t = getMessages(locale);
  const [projects, setProjects] = useState<Project[]>([]);
  const [media, setMedia] = useState<MediaAsset[]>([]);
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
      <div className="brand-mark" aria-hidden="true">S</div>
      <div><p className="eyebrow">SMART MEDIA STUDIO</p><h1>{t.appName}</h1></div>
      <div className="locale-control"><label htmlFor="locale-select">{t.localeLabel}</label><select id="locale-select" value={locale} onChange={(event) => { const value = event.target.value; if (isLocale(value)) setLocale(value); }}>{Object.entries(LOCALES).map(([code, item]) => <option key={code} value={code}>{item.label}</option>)}</select></div>
      <span className="version">{t.version}</span>
    </header>

    <GuidePanel locale={locale} isAuthenticated={Boolean(user)} />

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
        <div className="media-actions"><a href={"/api/media/" + asset.id + "/download"}>{t.download}</a><button className="danger-button" type="button" onClick={() => deleteMedia(asset.id)}>{t.delete}</button></div>
      </article>)}</div> : <p className="empty-state">{t.emptyMedia}</p>}
      {message && <p className="notice" role="status">{message}</p>}
    </section>}

    <section className="section-heading"><div><p className="eyebrow">{t.modulesEyebrow}</p><h2>{t.modules}</h2></div><span className="muted">{t.fourModules}</span></section>
    <section className="module-grid" data-guide="module-grid">
      <article className="module-card"><span className="module-index">۰۱</span><h3>{t.ideaScript}</h3><p>{t.ideaHelp}</p><span className="status">{t.roadmap}</span></article>
      <article className="module-card"><span className="module-index">۰۲</span><h3>{t.characters}</h3><p>{t.charactersHelp}</p><span className="status">{t.roadmap}</span></article>
      <article className="module-card"><span className="module-index">۰۳</span><h3>{t.imageVideo}</h3><p>{t.imageVideoHelp}</p><span className="status">{t.roadmap}</span></article>
      <article className="module-card"><span className="module-index">۰۴</span><h3>{t.audioDubbing}</h3><p>{t.audioHelp}</p><span className="status">{t.roadmap}</span></article>
    </section>
    <footer><span>{t.securityFooter}</span><span>{t.noPaid}</span></footer>
  </main>;
}
