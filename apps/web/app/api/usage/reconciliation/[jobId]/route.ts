import { hasSameOrigin } from "@/lib/csrf";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";

export async function POST(request: Request, context: { params: Promise<{ jobId: string }> }) {
  if (!hasSameOrigin(request)) return NextResponse.json({ detail: "مبدأ درخواست معتبر نیست." }, { status: 403 });
  const token = (await cookies()).get("sms_session")?.value;
  const baseUrl = process.env.API_INTERNAL_URL;
  if (!token) return NextResponse.json({ detail: "برای ثبت نتیجه وارد شوید." }, { status: 401 });
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503 });
  let payload: unknown;
  try { payload = await request.json(); } catch { return NextResponse.json({ detail: "درخواست نامعتبر است." }, { status: 400 }); }
  const { jobId } = await context.params;
  if (!/^[a-zA-Z0-9_-]{1,100}$/.test(jobId)) return NextResponse.json({ detail: "شناسه درخواست نامعتبر است." }, { status: 400 });
  try {
    const upstream = await fetch(`${baseUrl}/api/v1/usage/reconciliation/${encodeURIComponent(jobId)}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(payload), cache: "no-store",
    });
    return NextResponse.json(await upstream.json(), { status: upstream.status, headers: { "Cache-Control": "no-store" } });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502 });
  }
}
