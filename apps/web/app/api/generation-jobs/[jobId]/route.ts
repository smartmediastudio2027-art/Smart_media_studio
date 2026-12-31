import { cookies } from "next/headers";
import { NextResponse } from "next/server";

export async function GET(_request: Request, context: { params: Promise<{ jobId: string }> }) {
  const baseUrl = process.env.API_INTERNAL_URL;
  const token = (await cookies()).get("sms_session")?.value;
  if (!token) return NextResponse.json({ detail: "برای مشاهده وضعیت وارد شوید." }, { status: 401 });
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503 });
  const { jobId } = await context.params;
  if (!/^[a-zA-Z0-9-]{1,64}$/.test(jobId)) {
    return NextResponse.json({ detail: "شناسه درخواست نامعتبر است." }, { status: 400 });
  }
  try {
    const upstream = await fetch(baseUrl + "/api/v1/generation-jobs/" + jobId, {
      headers: { Authorization: "Bearer " + token }, cache: "no-store",
    });
    return NextResponse.json(await upstream.json(), {
      status: upstream.status,
      headers: { "Cache-Control": "private, no-store" },
    });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502 });
  }
}
