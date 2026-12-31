# راهنمای توسعه محلی

## پیش‌نیازها
- Docker و Docker Compose
- یا Node.js 22+ و Python 3.12+ برای اجرای جداگانه سرویس‌ها

## اجرای کامل با Docker
1. فایل `.env.example` را به `.env` کپی کنید.
2. مقدار `POSTGRES_PASSWORD` را به یک رمز تصادفی محلی تغییر دهید.
3. اجرا: `docker compose up --build`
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
صفحه وب نمای اولیه است؛ API فقط endpoint پایه سلامت دارد. حساب کاربری، ذخیره پروژه، تولید رسانه، اتصال مدل‌ها و پرداخت هنوز پیاده‌سازی نشده‌اند. این موارد باید با آزمون و کنترل امنیتی به‌صورت مرحله‌ای اضافه شوند.
