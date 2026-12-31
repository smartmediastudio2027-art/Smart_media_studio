import { hasSameOrigin } from "@/lib/csrf";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";

const cookieName = "sms_session";

export async function POST(request: Request) {
  if (!hasSameOrigin(request)) return NextResponse.json({ detail: "مبدأ درخواست معتبر نیست." }, { status: 403 });
  const baseUrl = process.env.API_INTERNAL_URL;
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس حساب کاربری تنظیم نشده است." }, { status: 503 });

  let payload: { email?: string; password?: string };
  try { payload = await request.json(); } catch { return NextResponse.json({ detail: "درخواست نامعتبر است." }, { status: 400 }); }

  try {
    const upstream = await fetch(`${baseUrl}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    const data = await upstream.json();
    if (!upstream.ok) return NextResponse.json(data, { status: upstream.status });

    const store = await cookies();
    store.set(cookieName, data.access_token, {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "lax",
      path: "/",
      maxAge: Math.max(60, Number(data.expires_in) || 1200),
    });
    return NextResponse.json({ authenticated: true });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502 });
  }
}
