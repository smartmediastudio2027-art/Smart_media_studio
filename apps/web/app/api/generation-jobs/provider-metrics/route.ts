import { cookies } from "next/headers";
import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET() {
  const token = (await cookies()).get("sms_session")?.value;
  if (!token) {
    return NextResponse.json({ detail: "برای مشاهده گزارش عملکرد وارد شوید." }, { status: 401 });
  }
  const baseUrl = process.env.API_INTERNAL_URL;
  if (!baseUrl) {
    return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503 });
  }
  try {
    const upstream = await fetch(baseUrl + "/api/v1/generation-jobs/provider-metrics", {
      headers: { Authorization: "Bearer " + token },
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    const data: unknown = await upstream.json();
    return NextResponse.json(data, {
      status: upstream.status,
      headers: { "Cache-Control": "private, no-store" },
    });
  } catch {
    return NextResponse.json({ detail: "گزارش عملکرد موتورها فعلاً دریافت نشد." }, { status: 502 });
  }
}
