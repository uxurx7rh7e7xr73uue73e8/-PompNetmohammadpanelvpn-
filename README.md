<div align="center">

<img src="assets/pompnet-login.svg" width="180" alt="POMP NET MOHAMMAD">

# 👑 POMP NET MOHAMMAD
### ADVANCED VPN MANAGEMENT PANEL

**قدرت ساخت، آزادی انتخاب، کنترل در دستان تو**

`SECURITY`　·　`CONTROL`　·　`PRECISION`　·　`POMP NET`

---

### ⚡ یک مرکز کنترل اختصاصی برای مدیریت سرویس‌های VPN

</div>

## 🖤 درباره پروژه

**POMP NET MOHAMMAD** یک پنل مدیریتی تحت وب است که با هدف یکپارچه‌سازی ابزارهای مدیریت کانفیگ، اشتراک کاربران و ربات تلگرام توسعه داده شده است.

این پروژه بر پایه Python و FastAPI ساخته شده و تلاش می‌کند تجربه‌ای ساده، منظم و کاربردی را در کنار هویت بصری اختصاصی POMP NET ارائه دهد؛ از مدیریت پنل تا نمایش اطلاعات اشتراک کاربران.

> این مخزن شامل کد اجرایی برنامه است. قابلیت‌ها بر اساس پیاده‌سازی موجود در کد معرفی شده‌اند؛ عملکرد نهایی شبکه و تونل‌ها باید روی زیرساخت واقعی آزمایش شود.

## ✨ امکانات و بخش‌ها

| بخش | توضیحات |
|:--|:--|
| 👤 **مدیریت پنل** | پنل وب مبتنی بر FastAPI، ورود مدیر و کپچای سمت سرور |
| 🔗 **سیستم اشتراک** | مدیریت گروه‌های اشتراک، لینک‌های عمومی و صفحه پرتال کاربران |
| ⚡ **مدیریت کانفیگ** | ابزارهای ساخت و مدیریت کانفیگ‌های تعریف‌شده در برنامه |
| 🌐 **هسته پروتکل‌ها** | پیاده‌سازی VLESS WS، Trojan WS و حالت‌های XHTTP |
| 📊 **ترافیک و اتصال‌ها** | آمار ترافیک، وضعیت اتصالات، لاگ‌ها و کنترل‌های پنل |
| 🤖 **ربات تلگرام** | مرکز تنظیمات ربات، ساخت کانفیگ و مدیریت گروه‌ها |
| 💾 **ذخیره‌سازی** | نگهداری state و secret در مسیر داده پایدار |
| 🛡️ **تنظیمات امنیتی** | دریافت اطلاعات محرمانه از متغیرهای محیطی |

## 💜 طراحی با امضای POMP NET

- 🖤 رابط کاربری مشکی با هویت بصری اختصاصی
- 💜 جلوه‌های بنفش نئونی و طراحی مدرن
- 📱 سازگار با نمایشگر موبایل و دسکتاپ
- 🌐 رابط فارسی و راست‌چین
- 👑 هویت برند یکپارچه در پنل و صفحه اشتراک

## 🧬 فناوری‌ها

`PYTHON`　`FASTAPI`　`TELEGRAM BOT`　`GITHUB ACTIONS`　`RAILWAY`

## 🚀 راه‌اندازی سریع

به Python 3.11 یا نسخه سازگار نیاز دارید.

```bash
pip install -r requirements.txt

export ADMIN_USERNAME=admin
export ADMIN_PASSWORD='یک-رمز-قوی-حداقل-۱۲-کاراکتر'
export DATA_DIR=./data

uvicorn main:app --host 0.0.0.0 --port 8000
```

سپس آدرس `/login` را باز کنید.

**نکات مهم راه‌اندازی:**
- رمز مدیر باید از طریق متغیر محیطی تنظیم شود و حداقل ۱۲ کاراکتر باشد.
- برای محیط پایدار، `DATA_DIR` را به Volume متصل کنید.
- مقدار تصادفی و محرمانه‌ای برای `SECRET_KEY` تنظیم کنید.
- برای فعال‌سازی ربات، `TELEGRAM_BOT_TOKEN` و `TELEGRAM_ADMIN_IDS` را در Variables قرار دهید.

## 🚄 استقرار روی Railway

1. مخزن را به‌عنوان Source سرویس Web متصل کنید.
2. یک Volume پایدار با مسیر `/data` بسازید.
3. متغیرهای `ADMIN_USERNAME`، `ADMIN_PASSWORD` و `DATA_DIR=/data` را تنظیم کنید.
4. یک مقدار محرمانه برای `SECRET_KEY` قرار دهید.
5. در صورت نیاز، متغیرهای ربات تلگرام را اضافه کنید.
6. مسیر سلامت سرویس `/health` است.

برنامه از متغیر `PORT` میزبان استفاده می‌کند. پورت عمومی HTTPS یا تنظیم پورت 443 به‌تنهایی تضمین‌کننده کارکرد همه پروتکل‌های VPN نیست؛ مسیر اتصال هر پروتکل باید از کلاینت تا سرور واقعی تست شود.

## 🔌 مسیرهای کاربردی

| مسیر | کاربرد |
|:--|:--|
| `/login` | صفحه ورود مدیر |
| `/health` | بررسی سلامت برنامه |
| `/sub/{uuid}` | لینک عمومی اشتراک |
| `/portal/{uuid}` | صفحه اطلاعات اشتراک کاربر |
| `/assets/pompnet-login.svg` | تصویر برند پنل |

## 🧪 وضعیت اعتبارسنجی

- ✅ اجرای موفق تست‌های خودکار GitHub Actions
- ✅ بررسی کامپایل فایل‌های Python
- ✅ اجرای تست‌های Smoke
- ✅ بررسی وجود فایل‌های ضروری پروژه
- ⏳ استقرار نهایی روی Railway: نیازمند تأیید اجرای سرویس
- ⏳ اتصال واقعی VPN: نیازمند تست عملی با کلاینت

**شفافیت فنی:** سبز بودن CI نشان می‌دهد بررسی‌های خودکار تعریف‌شده موفق بوده‌اند؛ اما به‌تنهایی اثبات‌کننده اتصال واقعی VPN، عملکرد همه پروتکل‌ها یا آماده‌بودن سرویس برای استفاده عمومی نیست.

## 📂 ساختار پروژه

```text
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

## 📡 ارتباط با POMP NET

- پشتیبانی: [@NovaTunneli](https://t.me/NovaTunneli)
- گروه تلگرام: [POMP NET](https://t.me/PompNett)
- کانال تلگرام: [@pompnet](https://t.me/pompnet)
- کانال پروکسی: [@Myporoxy18](https://t.me/Myporoxy18)
- Instagram: [POMP NET MOHAMMAD](https://www.instagram.com/mohammad_panel_pomp_net?knvt=MW9sZTNyNHMxcGQ3ag==)
- YouTube: [POMP NET MOHAMMAD](https://youtube.com/@pompnetmohammad_m?si=M0M4RXEhIkfuOTfI)

## 🔐 امنیت و مجوز

- رمز مدیر، توکن ربات و کلیدهای محرمانه را در مخزن عمومی قرار ندهید.
- برای `DATA_DIR` از فضای ذخیره‌سازی پایدار استفاده کنید.
- دسترسی شناسه‌های مدیر ربات را محدود نگه دارید.
- فایل `LICENSE` و اعلان‌های حقوق نشر پروژه حفظ شده‌اند.
- گزارش‌های امنیتی و راهنمای استقرار در فایل‌های مخزن موجود هستند.

---

<div align="center">

### 👑 POMP NET MOHAMMAD

**BUILT WITH VISION. DESIGNED FOR CONTROL.**

قدرت ساخت، آزادی انتخاب، کنترل در دستان تو

<sub>یک پروژه اختصاصی از POMP NET MOHAMMAD</sub>

</div>
