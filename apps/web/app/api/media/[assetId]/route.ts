import { hasSameOrigin } from "@/lib/csrf";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";

export async function DELETE(request: Request, context: { params: Promise<{ assetId: string }> }) {
  if (!hasSameOrigin(request)) return NextResponse.json({ detail: "مبدأ درخواست معتبر نیست." }, { status: 403 });
  const baseUrl = process.env.API_INTERNAL_URL;
  const token = (await cookies()).get("sms_session")?.value;
  if (!token) return NextResponse.json({ detail: "برای حذف فایل وارد شوید." }, { status: 401 });
  if (!baseUrl) return NextResponse.json({ detail: "اتصال به سرویس تنظیم نشده است." }, { status: 503 });
  const { assetId } = await context.params;
  if (!/^[a-zA-Z0-9-]{1,64}$/.test(assetId)) return NextResponse.json({ detail: "شناسه فایل نامعتبر است." }, { status: 400 });
  try {
    const upstream = await fetch(baseUrl + "/api/v1/media/" + assetId, {
      method: "DELETE", headers: { Authorization: "Bearer " + token }, cache: "no-store",
    });
    if (upstream.status === 204) return new NextResponse(null, { status: 204 });
    return NextResponse.json(await upstream.json(), { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "ارتباط با سرویس برقرار نشد." }, { status: 502 });
  }
}
