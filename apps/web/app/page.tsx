const modules = [
  { title: "ایده و سناریو", description: "ایده‌پردازی، نگارش و آماده‌سازی سناریو", state: "در نقشه راه" },
  { title: "شخصیت‌ها و صحنه‌ها", description: "مدیریت تصاویر مرجع و تداوم بصری", state: "در نقشه راه" },
  { title: "تولید تصویر و ویدیو", description: "اتصال کنترل‌شده به موتورهای تولید", state: "در نقشه راه" },
  { title: "صدا و دوبله", description: "گفتار، صداگذاری و زیرنویس", state: "در نقشه راه" },
];

export default function HomePage() {
  return <main className="shell">
    <header className="topbar"><div className="brand-mark" aria-hidden="true">م</div><div><p className="eyebrow">SMART MEDIA STUDIO</p><h1>استودیوی هوشمند چندرسانه‌ای</h1></div><span className="version">نسخه آزمایشی ۰٫۱</span></header>
    <section className="hero"><div><p className="eyebrow">فضای کاری شما</p><h2>از ایده تا محتوای نهایی، در یک استودیو</h2><p className="hero-copy">محیط پایه استودیو آماده توسعه است. در این مرحله، امکانات نمایشی هستند و هنوز تولید واقعی رسانه یا حساب کاربری فعال نشده است.</p></div><div className="hero-orb" aria-hidden="true"><span>SM</span></div></section>
    <section className="section-heading"><div><p className="eyebrow">WORKSPACE</p><h2>بخش‌های استودیو</h2></div><span className="muted">۴ ماژول برنامه‌ریزی‌شده</span></section>
    <section className="module-grid" aria-label="ماژول‌های استودیو">{modules.map((module,index)=><article className="module-card" key={module.title}><span className="module-index">{String(index+1).padStart(2,"0")}</span><h3>{module.title}</h3><p>{module.description}</p><span className="status">{module.state}</span></article>)}</section>
    <footer><span>ساخته‌شده با تمرکز بر امنیت، فارسی‌بودن و توسعه مرحله‌ای</span><span>هیچ سرویس پولی در این نسخه فعال نیست.</span></footer>
  </main>;
}