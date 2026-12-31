import { hasSameOrigin } from "@/lib/csrf";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";

async function session() {
  return (await cookies()).get("sms_session")?.value;
}

export async function GET() {
  const baseUrl = process.env.API_INTERNAL_URL;
  const token = await session();
  if (!token) return NextResponse.json({ detail: "برای مشاهده فایل‌ها وارد شوید." }, { status: 401 });
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503 });
  try {
    const upstream = await fetch(baseUrl + "/api/v1/media", {
      headers: { Authorization: "Bearer " + token }, cache: "no-store",
    });
    return NextResponse.json(await upstream.json(), { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502 });
  }
}

export async function POST(request: Request) {
  if (!hasSameOrigin(request)) return NextResponse.json({ detail: "مبدأ درخواست معتبر نیست." }, { status: 403 });
  const baseUrl = process.env.API_INTERNAL_URL;
  const token = await session();
  if (!token) return NextResponse.json({ detail: "برای بارگذاری فایل وارد شوید." }, { status: 401 });
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503 });
  try {
    const form = await request.formData();
    const upstream = await fetch(baseUrl + "/api/v1/media", {
      method: "POST",
      headers: { Authorization: "Bearer " + token },
      body: form,
      cache: "no-store",
    });
    return NextResponse.json(await upstream.json(), { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502 });
  }
}
