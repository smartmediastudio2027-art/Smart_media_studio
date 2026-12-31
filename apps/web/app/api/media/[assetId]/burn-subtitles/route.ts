import { hasSameOrigin } from "@/lib/csrf";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";

export async function POST(request: Request, context: { params: Promise<{ assetId: string }> }) {
  if (!hasSameOrigin(request)) return NextResponse.json({ detail: "مبدأ درخواست معتبر نیست." }, { status: 403 });
  const baseUrl = process.env.API_INTERNAL_URL;
  const token = (await cookies()).get("sms_session")?.value;
  if (!token) return NextResponse.json({ detail: "برای ساخت خروجی وارد شوید." }, { status: 401 });
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503 });
  const { assetId } = await context.params;
  if (!/^[a-zA-Z0-9-]{1,64}$/.test(assetId)) return NextResponse.json({ detail: "شناسه فایل نامعتبر است." }, { status: 400 });
  let payload: unknown;
  try { payload = await request.json(); } catch {
    return NextResponse.json({ detail: "بدنه درخواست معتبر نیست." }, { status: 400 });
  }
  try {
    const upstream = await fetch(baseUrl + "/api/v1/media/" + assetId + "/burn-subtitles", {
      method: "POST",
      headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
      signal: AbortSignal.timeout(620_000),
    });
    return NextResponse.json(await upstream.json(), {
      status: upstream.status,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد یا زمان پردازش پایان یافت." }, { status: 502 });
  }
}
