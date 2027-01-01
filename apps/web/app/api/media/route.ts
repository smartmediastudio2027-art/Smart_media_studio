import { hasSameOrigin } from "@/lib/csrf";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";

const privateHeaders = { "Cache-Control": "private, no-store" };

async function session() {
  return (await cookies()).get("sms_session")?.value;
}

export async function GET() {
  const baseUrl = process.env.API_INTERNAL_URL;
  const token = await session();
  if (!token) return NextResponse.json({ detail: "برای مشاهده فایل‌ها وارد شوید." }, { status: 401, headers: privateHeaders });
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503, headers: privateHeaders });
  try {
    const upstream = await fetch(baseUrl + "/api/v1/media", {
      headers: { Authorization: "Bearer " + token }, cache: "no-store",
    });
    return NextResponse.json(await upstream.json(), { status: upstream.status, headers: privateHeaders });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502, headers: privateHeaders });
  }
}

export async function POST(request: Request) {
  if (!hasSameOrigin(request)) return NextResponse.json({ detail: "مبدأ درخواست معتبر نیست." }, { status: 403, headers: privateHeaders });
  const baseUrl = process.env.API_INTERNAL_URL;
  const token = await session();
  if (!token) return NextResponse.json({ detail: "برای بارگذاری فایل وارد شوید." }, { status: 401, headers: privateHeaders });
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503, headers: privateHeaders });
  try {
    const form = await request.formData();
    const upstream = await fetch(baseUrl + "/api/v1/media", {
      method: "POST",
      headers: { Authorization: "Bearer " + token },
      body: form,
      cache: "no-store",
    });
    return NextResponse.json(await upstream.json(), { status: upstream.status, headers: privateHeaders });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502, headers: privateHeaders });
  }
}
