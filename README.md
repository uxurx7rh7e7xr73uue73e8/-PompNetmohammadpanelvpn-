# 👑 POMP NET MOHAMMAD

![POMP NET MOHAMMAD — Neon Crown](assets/pompnet-login.svg)

**قدرت ساخت، آزادی انتخاب، کنترل در دستان تو**

پنل مدیریتی اختصاصی برای ساخت و مدیریت کانفیگ‌ها، گروه‌های اشتراک، لینک‌های اشتراک و ربات تلگرام. این مخزن شامل کد اجرایی برنامه و فایل‌های موردنیاز پروژه است؛ صفحه نمایشی یا داده آزمایشی به‌عنوان قابلیت واقعی معرفی نشده است.

## امکانات موجود در کد
- پنل وب مبتنی بر FastAPI با ورود مدیر و کپچای سمت سرور
- مدیریت کانفیگ‌ها، گروه‌های اشتراک و لینک‌های عمومی اشتراک
- پشتیبانی پیاده‌سازی‌شده در هسته از VLESS WS، Trojan WS و حالت‌های XHTTP
- آمار ترافیک، وضعیت اتصالات، لاگ‌ها و کنترل‌های پنل
- مرکز تنظیمات ربات تلگرام با ساخت کانفیگ و مدیریت گروه‌ها
- ذخیره‌سازی state و secret در مسیر داده پایدار
- صفحه اشتراک عمومی با تم اختصاصی POMP NET

> قابلیت‌های فوق از روی فایل‌های اجرایی پروژه فهرست شده‌اند. وضعیت عملکرد شبکه و اتصال VPN باید پس از استقرار روی زیرساخت مقصد جداگانه تست شود.

## راه‌اندازی
### اجرای محلی
Python 3.11 یا نسخه سازگار نصب کنید، سپس:

```bash
pip install -r requirements.txt
export ADMIN_USERNAME=admin
export ADMIN_PASSWORD='یک-رمز-قوی-حداقل-۱۲-کاراکتر'
export DATA_DIR=./data
uvicorn main:app --host 0.0.0.0 --port 8000
```

سپس مسیر `/login` را باز کنید. رمز مدیر در کد پیش‌فرض نشده و برنامه در صورت تنظیم نبودن رمز حداقل ۱۲ کاراکتری اجرا نمی‌شود.

### پورت و اشتراک
پنل روی پورت `$PORT` میزبان اجرا می‌شود. پورت پیش‌فرض کانفیگ‌ها `443` است. endpoint اشتراک `/sub/{uuid}` روی همان سرویس وب قرار دارد و پورت اشتراک مجزا ندارد. صفحه وب اطلاعات هر اشتراک در `/portal/{uuid}` است و خروجی خام سازگار با کلاینت‌ها را تغییر نمی‌دهد.

## Railway
1. مخزن را به Railway متصل و یک سرویس از نوع Web بسازید.
2. Volume پایدار را روی `/data` متصل کنید.
3. در Variables مقدارهای `ADMIN_USERNAME`، `ADMIN_PASSWORD` و `DATA_DIR=/data` را تنظیم کنید.
4. برای حفظ کلید نشست‌ها بین راه‌اندازی‌ها، `SECRET_KEY` را نیز به‌صورت یک مقدار تصادفی محرمانه تنظیم کنید.
5. برای فعال‌سازی ربات، `TELEGRAM_BOT_TOKEN` و `TELEGRAM_ADMIN_IDS` را در Variables قرار دهید.
6. مسیر سلامت `/health` در تنظیمات Railway ثبت شده است.

Railway به‌طور خودکار مقدار `PORT` را در اختیار سرویس قرار می‌دهد. پورت HTTPS عمومی به معنی تضمین عبور همه پروتکل‌ها نیست؛ اتصال واقعی هر پروتکل باید از کلاینت تا سرور مقصد آزمایش شود.

## راه‌های ارتباطی رسمی
- پشتیبانی: [@NovaTunneli](https://t.me/NovaTunneli)
- گروه: [POMP NET](https://t.me/PompNett)
- کانال: [@pompnet](https://t.me/pompnet)
- کانال پروکسی: [@Myporoxy18](https://t.me/Myporoxy18)
- Instagram: [POMP NET MOHAMMAD](https://www.instagram.com/mohammad_panel_pomp_net?knvt=MW9sZTNyNHMxcGQ3ag==)
- YouTube: [POMP NET MOHAMMAD](https://youtube.com/@pompnetmohammad_m?si=M0M4RXEhIkfuOTfI)

## ساختار کامل مخزن
```
.
├── main.py
├── pages.py
├── telegram_bot.py
├── relay_vless.py
├── speed_limit.py
├── xhttp_siz10.py
├── requirements.txt
├── Procfile
├── railway.json
├── assets/
│   └── pompnet-login.svg
├── tests/
│   └── test_smoke.py
├── .github/workflows/
│   └── ci.yml
├── LICENSE
├── SECURITY.md
├── SECURITY_AUDIT_FA.md
├── DEPLOYMENT_FA.md
├── DEBUG_REPORT_FA.md
├── CHANGELOG_FIXES_FA.md
├── POMP_NET_CHANGELOG.md
└── SOURCE_COMPARISON_FA.md
```

## امنیت و مجوز
- رمز مدیر، توکن ربات و کلید محرمانه را در GitHub commit نکنید.
- از Volume پایدار برای `DATA_DIR` استفاده کنید.
- دسترسی شناسه‌های مدیر ربات را محدود نگه دارید.
- فایل `LICENSE` و اعلان حقوق نشر اصلی حفظ شده است.

## آزمون خودکار
در هر push یا pull request، GitHub Actions باید همه فایل‌های Python را compile کند، تست‌های smoke مربوط به سلامت برنامه، ورود، تصویر صفحه ورود و مسیرهای اشتراک را اجرا کند و فایل checksum را به‌عنوان artifact بسازد. اجرای واقعی فقط زمانی تأیید می‌شود که یک run با job و نتیجه سبز در تب Actions ثبت شده باشد.

## وضعیت آزمون
ثبت فایل‌ها در GitHub به‌معنی اجرای موفق برنامه یا تست واقعی تونل نیست. تا زمان انجام build، اجرای سرویس و تست کلاینت، استقرار و عملکرد VPN تأییدشده محسوب نمی‌شوند.
