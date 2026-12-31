import { cookies } from "next/headers";
import { NextResponse } from "next/server";

export async function GET() {
  const baseUrl = process.env.API_INTERNAL_URL;
  const token = (await cookies()).get("sms_session")?.value;
  if (!token) return NextResponse.json({ authenticated: false }, { status: 401 });
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس حساب کاربری تنظیم نشده است." }, { status: 503 });
  try {
    const upstream = await fetch(`${baseUrl}/api/v1/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    const data = await upstream.json();
    if (!upstream.ok) return NextResponse.json({ authenticated: false }, { status: upstream.status });
    return NextResponse.json({ authenticated: true, user: data });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502 });
  }
}
