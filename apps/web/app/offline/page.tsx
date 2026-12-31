export default function OfflinePage() {
  return (
    <main dir="rtl" lang="fa" style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 24, background: "#0b1020", color: "#f2f5fb", fontFamily: "Tahoma, Arial, sans-serif" }}>
      <section style={{ maxWidth: 560, padding: 28, border: "1px solid #34415a", borderRadius: 18, background: "#131b30", lineHeight: 2 }}>
        <h1>حالت آفلاین استودیو</h1>
        <p>اتصال اینترنت در دسترس نیست. پوسته برنامه بارگذاری شده است، اما ورود، همگام‌سازی حساب و موتورهای ابری تا بازگشت اتصال کار نمی‌کنند.</p>
        <p>فایل‌ها و پروژه‌های خصوصی برای امنیت در حافظه عمومی مرورگر ذخیره نمی‌شوند.</p>
        <a href="/" style={{ display: "inline-block", padding: "10px 16px", borderRadius: 9, background: "#a9c8f5", color: "#101b32", textDecoration: "none" }}>تلاش دوباره</a>
      </section>
    </main>
  );
}
