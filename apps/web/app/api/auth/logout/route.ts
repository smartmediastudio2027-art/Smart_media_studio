import { hasSameOrigin } from "@/lib/csrf";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";

export async function POST(request: Request) {
  if (!hasSameOrigin(request)) {
    return NextResponse.json(
      { detail: "مبدأ درخواست معتبر نیست." },
      {
        status: 403,
        headers: {
          "Cache-Control": "private, no-store",
          Pragma: "no-cache",
        },
      },
    );
  }
  (await cookies()).set("sms_session", "", {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: 0,
  });
  return NextResponse.json(
    { authenticated: false },
    {
      headers: {
        "Cache-Control": "private, no-store",
        Pragma: "no-cache",
      },
    },
  );
}
