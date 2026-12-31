import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "استودیوی هوشمند چندرسانه‌ای",
  description: "محیط فارسی برای برنامه‌ریزی و مدیریت تولید محتوای چندرسانه‌ای",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="fa" dir="rtl"><body>{children}</body></html>;
}