"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { DEFAULT_LOCALE, getLocaleDirection, isLocale, LOCALES, type Locale } from "../lib/i18n/locales";

type User = { id: string; email: string; created_at: string };
type Project = { id: string; name: string; description: string; created_at: string; updated_at: string };
type MediaAsset = { id: string; filename: string; mime_type: string; size_bytes: number; created_at: string };
type ApiError = { detail?: string };

export default function StudioClient() {
  const [user, setUser] = useState<User | null>(null);
  const [locale, setLocale] = useState<Locale>(DEFAULT_LOCALE);
  const [projects, setProjects] = useState<Project[]>([]);
  const [media, setMedia] = useState<MediaAsset[]>([]);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [projectName, setProjectName] = useState("");
  const [projectDescription, setProjectDescription] = useState("");
  const [registerMode, setRegisterMode] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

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
      .catch(() => { if (active) setMessage("فعلاً ارتباط با سرویس برقرار نشد."); });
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
          setMessage(error.detail ?? "ثبت‌نام انجام نشد.");
          return;
        }
      }
      const response = await fetch("/api/auth/login", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!response.ok) {
        const error = await response.json() as ApiError;
        setMessage(error.detail ?? "ورود انجام نشد.");
        return;
      }
      const me = await fetch("/api/auth/me", { cache: "no-store" });
      if (!me.ok) { setMessage("ورود انجام شد، اما دریافت مشخصات حساب ناموفق بود."); return; }
      const data = await me.json() as { user: User };
      setUser(data.user);
      setPassword("");
      await Promise.all([loadProjects(), loadMedia()]);
      setMessage("با موفقیت وارد شدید.");
    } catch {
      setMessage("ارتباط با سرویس برقرار نشد. تنظیمات سرور را بررسی کنید.");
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
        body: JSON.stringify({ name: projectName.trim(), description: projectDescription.trim() }),
      });
      if (!response.ok) {
        const error = await response.json() as ApiError;
        setMessage(error.detail ?? "ساخت پروژه ناموفق بود.");
        return;
      }
      setProjectName("");
      setProjectDescription("");
      await loadProjects();
      setMessage("پروژه ساخته شد.");
    } catch { setMessage("ارتباط با سرویس برقرار نشد."); }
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
        setMessage(error.detail ?? "بارگذاری فایل انجام نشد.");
        return;
      }
      await loadMedia();
      setMessage("فایل با موفقیت به کتابخانه اضافه شد.");
    } catch { setMessage("ارتباط با سرویس برقرار نشد."); }
    finally { setBusy(false); }
  }

  async function deleteMedia(id: string) {
    if (!window.confirm("این فایل از کتابخانه حذف شود؟")) return;
    const response = await fetch("/api/media/" + id, { method: "DELETE" });
    if (response.ok) {
      setMedia((current) => current.filter((asset) => asset.id !== id));
      setMessage("فایل حذف شد.");
    } else setMessage("حذف فایل انجام نشد.");
  }

  async function logout() {
    await fetch("/api/auth/logout", { method: "POST" });
    setUser(null);
    setProjects([]);
    setMedia([]);
    setMessage("از حساب خارج شدید.");
  }

  async function deleteProject(id: string) {
    if (!window.confirm("این پروژه حذف شود؟")) return;
    const response = await fetch(`/api/projects/${id}`, { method: "DELETE" });
    if (response.ok) {
      setProjects((current) => current.filter((project) => project.id !== id));
      setMessage("پروژه حذف شد.");
    } else setMessage("حذف پروژه انجام نشد.");
  }

  return <main className="shell">
    <header className="topbar">
      <div className="brand-mark" aria-hidden="true">م</div>
      <div><p className="eyebrow">SMART MEDIA STUDIO</p><h1>استودیوی هوشمند چندرسانه‌ای</h1></div>
      <div className="locale-control"><label htmlFor="locale-select">زبان رابط</label><select id="locale-select" value={locale} onChange={(event) => { const value = event.target.value; if (isLocale(value)) setLocale(value); }}>{Object.entries(LOCALES).map(([code, item]) => <option key={code} value={code}>{item.label}</option>)}</select></div>\n      <span className="version">نسخه آزمایشی ۰٫۲</span>
    </header>

    {locale !== "fa" && <p className="locale-preview" role="status">انتخاب زبان و جهت نمایش ذخیره شد. ترجمه کامل متن‌های رابط کاربری این زبان هنوز در حال توسعه است.</p>}\n\n    {!user ? <section className="auth-panel">
      <p className="eyebrow">فضای کاری امن</p>
      <h2>{registerMode ? "ساخت حساب کاربری" : "ورود به استودیو"}</h2>
      <p className="hero-copy">برای نگهداری و مدیریت پروژه‌های خود وارد شوید. گذرواژه باید دست‌کم ۱۲ نویسه داشته باشد.</p>
      <form className="auth-form" onSubmit={handleAuth}>
        <label htmlFor="email">ایمیل</label>
        <input id="email" type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
        <label htmlFor="password">گذرواژه</label>
        <input id="password" type="password" autoComplete={registerMode ? "new-password" : "current-password"} minLength={registerMode ? 12 : 1} maxLength={128} required value={password} onChange={(event) => setPassword(event.target.value)} />
        <button type="submit" disabled={busy}>{busy ? "لطفاً صبر کنید..." : registerMode ? "ثبت‌نام و ورود" : "ورود"}</button>
      </form>
      <button className="text-button" type="button" onClick={() => { setRegisterMode((value) => !value); setMessage(""); }}>
        {registerMode ? "قبلاً حساب ساخته‌اید؟ ورود" : "حساب ندارید؟ ثبت‌نام کنید"}
      </button>
      {message && <p className="notice" role="status">{message}</p>}
    </section> : <section className="workspace">
      <div className="workspace-head">
        <div><p className="eyebrow">فضای کاری شما</p><h2>سلام، خوش آمدید</h2><p className="muted">{user.email}</p></div>
        <button className="secondary-button" type="button" onClick={logout}>خروج از حساب</button>
      </div>
      <form className="project-form" onSubmit={createProject}>
        <h3>ساخت پروژه جدید</h3>
        <label htmlFor="project-name">نام پروژه</label>
        <input id="project-name" value={projectName} maxLength={120} required onChange={(event) => setProjectName(event.target.value)} placeholder="مثلاً معرفی محصول جدید" />
        <label htmlFor="project-description">توضیحات (اختیاری)</label>
        <textarea id="project-description" value={projectDescription} maxLength={5000} rows={3} onChange={(event) => setProjectDescription(event.target.value)} />
        <button type="submit" disabled={busy}>ایجاد پروژه</button>
      </form>
      <div className="section-heading"><div><p className="eyebrow">PROJECTS</p><h2>پروژه‌های من</h2></div><span className="muted">{projects.length} پروژه</span></div>
      {projects.length ? <div className="project-list">{projects.map((project) => <article className="project-card" key={project.id}>
        <div><h3>{project.name}</h3><p>{project.description || "بدون توضیحات"}</p></div>
        <button className="danger-button" type="button" onClick={() => deleteProject(project.id)}>حذف</button>
      </article>)}</div> : <p className="empty-state">هنوز پروژه‌ای نساخته‌اید. اولین پروژه را از فرم بالا ایجاد کنید.</p>}
      <div className="section-heading"><div><p className="eyebrow">PRIVATE MEDIA LIBRARY</p><h2>کتابخانه رسانه‌ای من</h2></div><span className="muted">{media.length} فایل</span></div>
      <div className="media-upload">
        <div><h3>افزودن فایل</h3><p>تصویر، ویدیو یا صوت؛ حداکثر ۵۰ مگابایت برای هر فایل.</p></div>
        <label className="upload-button">انتخاب و بارگذاری فایل
          <input type="file" accept="image/jpeg,image/png,image/webp,video/mp4,video/webm,audio/mpeg,audio/wav,audio/ogg" disabled={busy} onChange={(event) => { void uploadMedia(event.target.files?.[0]); event.currentTarget.value = ""; }} />
        </label>
      </div>
      {media.length ? <div className="media-list">{media.map((asset) => <article className="media-card" key={asset.id}>
        <div className="media-meta"><h3>{asset.filename}</h3><p>{asset.mime_type} · {(asset.size_bytes / 1024 / 1024).toFixed(2)} مگابایت</p></div>
        <div className="media-actions"><a href={"/api/media/" + asset.id + "/download"}>دریافت</a><button className="danger-button" type="button" onClick={() => deleteMedia(asset.id)}>حذف</button></div>
      </article>)}</div> : <p className="empty-state">کتابخانه شما هنوز خالی است. فایل‌های مجاز را از دکمه بالا اضافه کنید.</p>}
      {message && <p className="notice" role="status">{message}</p>}
    </section>}

    <section className="section-heading"><div><p className="eyebrow">WORKSPACE MODULES</p><h2>امکانات در حال توسعه</h2></div><span className="muted">۴ ماژول</span></section>
    <section className="module-grid">
      <article className="module-card"><span className="module-index">۰۱</span><h3>ایده و سناریو</h3><p>ایده‌پردازی و آماده‌سازی سناریو</p><span className="status">در نقشه راه</span></article>
      <article className="module-card"><span className="module-index">۰۲</span><h3>شخصیت‌ها و صحنه‌ها</h3><p>مدیریت تصاویر مرجع و تداوم بصری</p><span className="status">در نقشه راه</span></article>
      <article className="module-card"><span className="module-index">۰۳</span><h3>تولید تصویر و ویدیو</h3><p>اتصال کنترل‌شده به موتورهای تولید</p><span className="status">در نقشه راه</span></article>
      <article className="module-card"><span className="module-index">۰۴</span><h3>صدا و دوبله</h3><p>گفتار، صداگذاری و زیرنویس</p><span className="status">در نقشه راه</span></article>
    </section>
    <footer><span>امنیت و مالکیت مستقل پروژه‌ها در اولویت است.</span><span>هیچ سرویس پولی فعال نیست.</span></footer>
  </main>;
}
