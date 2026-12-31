import { hasSameOrigin } from "@/lib/csrf";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";

async function getSession() {
  const token = (await cookies()).get("sms_session")?.value;
  return token;
}

export async function GET() {
  const baseUrl = process.env.API_INTERNAL_URL;
  const token = await getSession();
  if (!token) return NextResponse.json({ detail: "برای مشاهده پروژه‌ها وارد شوید." }, { status: 401 });
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503 });
  try {
    const upstream = await fetch(`${baseUrl}/api/v1/projects`, {
      headers: { Authorization: `Bearer ${token}` }, cache: "no-store",
    });
    return NextResponse.json(await upstream.json(), { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502 });
  }
}

export async function POST(request: Request) {
  if (!hasSameOrigin(request)) return NextResponse.json({ detail: "مبدأ درخواست معتبر نیست." }, { status: 403 });
  const baseUrl = process.env.API_INTERNAL_URL;
  const token = await getSession();
  if (!token) return NextResponse.json({ detail: "برای ساخت پروژه وارد شوید." }, { status: 401 });
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503 });
  let payload: unknown;
  try { payload = await request.json(); } catch { return NextResponse.json({ detail: "درخواست نامعتبر است." }, { status: 400 }); }
  try {
    const upstream = await fetch(`${baseUrl}/api/v1/projects`, {
      method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(payload), cache: "no-store",
    });
    return NextResponse.json(await upstream.json(), { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502 });
  }
}
