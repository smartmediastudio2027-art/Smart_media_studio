import { hasSameOrigin } from "@/lib/csrf";
import { NextResponse } from "next/server";

export async function POST(request: Request) {
  if (!hasSameOrigin(request)) return NextResponse.json({ detail: "مبدأ درخواست معتبر نیست." }, { status: 403 });
  const baseUrl = process.env.API_INTERNAL_URL;
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس حساب کاربری تنظیم نشده است." }, { status: 503 });
  let payload: unknown;
  try { payload = await request.json(); } catch { return NextResponse.json({ detail: "درخواست نامعتبر است." }, { status: 400 }); }
  try {
    const upstream = await fetch(`${baseUrl}/api/v1/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    const data = await upstream.json();
    return NextResponse.json(data, { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502 });
  }
}
