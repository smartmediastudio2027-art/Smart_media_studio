import { cookies } from "next/headers";
import { NextResponse } from "next/server";

function privateJson(body: unknown, status = 200) {
  return NextResponse.json(body, {
    status,
    headers: {
      "Cache-Control": "private, no-store",
      Pragma: "no-cache",
    },
  });
}

export async function GET() {
  const baseUrl = process.env.API_INTERNAL_URL;
  const token = (await cookies()).get("sms_session")?.value;
  if (!token) return privateJson({ authenticated: false }, 401);
  if (!baseUrl) return privateJson({ detail: "اتصال به سرویس حساب کاربری تنظیم نشده است." }, 503);
  try {
    const upstream = await fetch(`${baseUrl}/api/v1/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    const data = await upstream.json();
    if (!upstream.ok) return privateJson({ authenticated: false }, upstream.status);
    return privateJson({ authenticated: true, user: data });
  } catch {
    return privateJson({ detail: "ارتباط با سرویس برقرار نشد." }, 502);
  }
}
