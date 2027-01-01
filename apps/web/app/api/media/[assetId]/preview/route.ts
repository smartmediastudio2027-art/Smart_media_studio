import { cookies } from "next/headers";
import { NextResponse } from "next/server";

const privateHeaders = { "Cache-Control": "private, no-store" };

export async function GET(_request: Request, context: { params: Promise<{ assetId: string }> }) {
  const baseUrl = process.env.API_INTERNAL_URL;
  const token = (await cookies()).get("sms_session")?.value;
  if (!token) return NextResponse.json({ detail: "برای مشاهده پیش‌نمایش وارد شوید." }, { status: 401, headers: privateHeaders });
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503, headers: privateHeaders });
  const { assetId } = await context.params;
  if (!/^[a-zA-Z0-9-]{1,64}$/.test(assetId)) return NextResponse.json({ detail: "شناسه فایل نامعتبر است." }, { status: 400, headers: privateHeaders });
  try {
    const upstream = await fetch(baseUrl + "/api/v1/media/" + assetId + "/preview", {
      headers: { Authorization: "Bearer " + token }, cache: "no-store",
    });
    if (!upstream.ok) return NextResponse.json(await upstream.json(), { status: upstream.status, headers: privateHeaders });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("content-type") ?? "application/octet-stream",
        "Content-Disposition": upstream.headers.get("content-disposition") ?? "inline",
        ...privateHeaders,
        "X-Content-Type-Options": "nosniff",
      },
    });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502, headers: privateHeaders });
  }
}
