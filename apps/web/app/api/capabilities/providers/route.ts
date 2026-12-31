import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET() {
  const baseUrl = process.env.API_INTERNAL_URL;
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503 });
  try {
    const upstream = await fetch(`${baseUrl}/api/v1/capabilities/providers`, { cache: "no-store", signal: AbortSignal.timeout(5000) });
    const data: unknown = await upstream.json();
    return NextResponse.json(data, { status: upstream.status, headers: { "Cache-Control": "no-store" } });
  } catch {
    return NextResponse.json({ detail: "وضعیت موتورهای هوش مصنوعی فعلاً دریافت نشد." }, { status: 502 });
  }
}
