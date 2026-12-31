import { hasSameOrigin } from "@/lib/csrf";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";

async function sessionToken() {
  return (await cookies()).get("sms_session")?.value;
}

export async function GET() {
  const baseUrl = process.env.API_INTERNAL_URL;
  const token = await sessionToken();
  if (!token) return NextResponse.json({ detail: "برای مشاهده درخواست‌ها وارد شوید." }, { status: 401 });
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503 });
  try {
    const upstream = await fetch(baseUrl + "/api/v1/generation-jobs", {
      headers: { Authorization: "Bearer " + token }, cache: "no-store",
    });
    return NextResponse.json(await upstream.json(), { status: upstream.status, headers: { "Cache-Control": "private, no-store" } });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502 });
  }
}

export async function POST(request: Request) {
  if (!hasSameOrigin(request)) return NextResponse.json({ detail: "مبدأ درخواست معتبر نیست." }, { status: 403 });
  const baseUrl = process.env.API_INTERNAL_URL;
  const token = await sessionToken();
  if (!token) return NextResponse.json({ detail: "برای تولید محتوا وارد شوید." }, { status: 401 });
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503 });

  let payload: unknown;
  try { payload = await request.json(); } catch {
    return NextResponse.json({ detail: "درخواست نامعتبر است." }, { status: 400 });
  }
  const idempotencyKey = request.headers.get("Idempotency-Key");
  if (!idempotencyKey || !/^[a-zA-Z0-9-]{8,128}$/.test(idempotencyKey)) {
    return NextResponse.json({ detail: "کلید یکتای درخواست معتبر نیست." }, { status: 400 });
  }
  try {
    const upstream = await fetch(baseUrl + "/api/v1/generation-jobs", {
      method: "POST",
      headers: {
        Authorization: "Bearer " + token,
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    return NextResponse.json(await upstream.json(), { status: upstream.status, headers: { "Cache-Control": "private, no-store" } });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502 });
  }
}
