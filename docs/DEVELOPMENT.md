# راهنمای توسعه محلی

## پیش‌نیازها
- Docker و Docker Compose
- یا Node.js 22+ و Python 3.12+ برای اجرای جداگانه سرویس‌ها

## اجرای کامل با Docker
1. فایل `.env.example` را به `.env` کپی کنید.
2. مقدار `POSTGRES_PASSWORD` و `JWT_SECRET_KEY` را به مقادیر تصادفی قوی تغییر دهید؛ کلید JWT حداقل ۳۲ نویسه باشد.
3. اجرا: `docker compose up --build` (مهاجرت پایگاه داده هنگام راه‌اندازی API اجرا می‌شود.)
4. رابط وب: http://localhost:3000
5. API: http://localhost:8000
6. مستندات API در محیط توسعه: http://localhost:8000/docs
7. آزمون سلامت: http://localhost:8000/api/v1/health

پورت‌ها در Compose به `127.0.0.1` متصل‌اند تا به‌صورت پیش‌فرض از شبکه عمومی قابل دسترسی نباشند.

## اجرای جداگانه API
```bash
cd services/api
python -m venv .venv
pip install -r requirements.txt
uvicorn app.main:app --reload
pytest
```

## اجرای جداگانه وب
```bash
cd apps/web
npm install
npm run dev
```

## محدودیت نسخه فعلی
رابط وب اکنون ثبت‌نام/ورود و مدیریت پایه پروژه‌ها را از طریق API انجام می‌دهد. تولید رسانه، اتصال موتورهای هوش مصنوعی، پرداخت و امکانات پیشرفته هنوز پیاده‌سازی نشده‌اند.


## مسیرهای API نسخه ۰٫۳
- `POST /api/v1/auth/register` — ثبت‌نام با ایمیل و گذرواژه حداقل ۱۲ نویسه
- `POST /api/v1/auth/login` — ورود و دریافت JWT با اعتبار ۲۰ دقیقه
- `GET /api/v1/auth/me` — اطلاعات حساب جاری (نیازمند Bearer token)
- `GET /api/v1/capabilities/languages` — فهرست زبان‌های رابط و وضعیت راستی‌آزمایی پشتیبانی موتورهای تولید
- `POST /api/v1/projects` — ایجاد پروژه؛ فیلدهای اختیاری `content_language`، `voice_language` و `subtitle_language` با کدهای `fa`, `en`, `ar`, `tr`, `de`, `fr` (پیش‌فرض هر سه `fa`)
- `GET /api/v1/projects` — فهرست پروژه‌های متعلق به کاربر
- `GET /api/v1/projects/{id}` — مشاهده پروژه متعلق به کاربر
- `DELETE /api/v1/projects/{id}` — حذف پروژه متعلق به کاربر
- `GET /api/v1/media` — فهرست فایل‌های خصوصی کاربر
- `POST /api/v1/media` — بارگذاری فایل تصویر/ویدیو/صوت تا ۵۰ مگابایت (multipart/form-data)
- `GET /api/v1/media/{id}/download` — دریافت فایل با بررسی مالکیت
- `DELETE /api/v1/media/{id}` — حذف فایل متعلق به کاربر

فایل‌ها در volume خصوصی `media_data` نگهداری می‌شوند. برای محیط محلی، حجم هر فایل حداکثر ۵۰ مگابایت است. فرمت‌های مجاز در کد API تعریف شده‌اند. این ذخیره‌سازی برای توسعه است و هنوز object storage یا اسکن بدافزار به آن متصل نیست.

برای اجرای آزمون‌ها: `cd services/api && pytest`.

## اتصال رابط وب به API
- در Docker Compose مقدار داخلی `API_INTERNAL_URL=http://api:8000` به سرویس وب داده می‌شود. سرویس Redis نیز برای محدودسازی نرخ ورود و ثبت‌نام استفاده می‌شود و API تا آماده‌شدن Redis و PostgreSQL منتظر می‌ماند.
- هنگام اجرای جداگانه، در محیط اجرای Next.js مقدار `API_INTERNAL_URL=http://localhost:8000` را تنظیم کنید.
- مسیرهای مرورگر با `/api/auth/*`، `/api/projects` و `/api/media` به API پشتیبان متصل می‌شوند.
- JWT فقط در کوکی HttpOnly با SameSite=Lax نگهداری می‌شود و در دسترس کد JavaScript صفحه نیست.
- خروج از حساب کوکی را پاک می‌کند؛ ابطال سمت سرور تا پیاده‌سازی فهرست نشست‌ها انجام نمی‌شود.


## زبان‌های پروژه
زبان رابط کاربری در مرورگر و با کلید `sms_locale` نگهداری می‌شود. این مقدار مستقل از تنظیمات هر پروژه است. هنگام ساخت پروژه می‌توان زبان متن/سناریو (`content_language`)، گفتار (`voice_language`) و زیرنویس (`subtitle_language`) را جداگانه انتخاب کرد. API فقط شش کد زبان تعریف‌شده را می‌پذیرد. ذخیره این تنظیمات به‌تنهایی به معنی پشتیبانی قطعی موتورهای تولید از آن زبان نیست؛ قابلیت هر ارائه‌دهنده باید پیش از فعال‌سازی آزمایش شود.
