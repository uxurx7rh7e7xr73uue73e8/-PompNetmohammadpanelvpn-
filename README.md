<div align="center">

<img src="assets/pompnet-login.svg" width="180" alt="POMP NET MOHAMMAD">

# POMP NET MOHAMMAD
### پنل مدیریت اختصاصی

**قدرت ساخت، آزادی انتخاب، کنترل در دستان تو**

</div>

---

## معرفی

این مخزن نسخه برندشده **POMP NET MOHAMMAD** از پنل اصلی مبتنی بر Python و FastAPI است. هسته برنامه و قالب‌های اصلی آن از پروژه مرجع گرفته شده‌اند و نام، ظاهر، رنگ‌بندی و راه‌های ارتباطی برای برند POMP NET MOHAMMAD سفارشی شده‌اند.

رابط پنل به API و داده‌های برنامه متصل است؛ این پروژه صرفاً تصویر یا داشبورد نمایشی نیست. با این حال، «وجود کد» یا «موفقیت Build» به‌تنهایی اتصال VPN عمومی، TLS معتبر یا کارکرد کلاینت را اثبات نمی‌کند.

## امکانات موجود در هسته برنامه

| بخش | وضعیت کد |
|---|---|
| پنل وب | FastAPI، ورود مدیر، نشست و CAPTCHA |
| مدیریت لینک‌ها | ساخت، ویرایش، فعال/غیرفعال‌سازی و حذف |
| پروتکل‌های اصلی | VLESS WebSocket، Trojan WebSocket، XHTTP Packet-Up و XHTTP Stream-Up |
| اشتراک‌ها | گروه‌بندی لینک‌ها و صفحات اشتراک عمومی |
| خروجی کلاینت | URI، Clash/Mihomo و sing-box بر اساس نوع لینک پشتیبانی‌شده |
| محدودیت‌ها | تاریخ انقضا، سقف حجم، محدودیت IP و محدودیت سرعت در مسیرهایی که هسته پیاده‌سازی کرده است |
| ربات تلگرام | تنظیم و راه‌اندازی با متغیرهای محیطی |
| ذخیره‌سازی | فایل state و کلید برنامه در مسیر داده پایدار |
| زبان و ظاهر | رابط فارسی/انگلیسی، RTL و تم مشکی/بنفش برند |

## مرزهای فنی مهم

- پروتکل‌های اصلی تعریف‌شده در هسته فعلی: `vless-ws`، `trojan-ws`، `xhttp-packet-up` و `xhttp-stream-up`.
- وجود فایل‌های افزوده مانند `xray_core.py`، `singbox_core.py`، Docker و تست‌های قدیمی در مخزن، به معنی اتصال خودکار آن‌ها به چرخه اجرای `main.py` نیست.
- VMess، REALITY، gRPC، Hysteria2 و TUIC در این نسخه به‌عنوان قابلیت عملیاتی و یکپارچه با پنل تأیید نشده‌اند.
- خروجی sing-box در برنامه به معنی اجرای سرور sing-box نیست؛ خروجی فایل کلاینت و هسته سرور دو موضوع جدا هستند.
- برای تأیید اتصال واقعی باید نسخه روی سرور عمومی با دامنه، TLS، مسیرهای شبکه و پورت‌های درست اجرا شود و با کلاینت واقعی آزمایش شود.

## پورت‌ها

- پورت پیش‌فرض پنل وب: `8080`؛ در میزبان‌هایی که `PORT` تزریق می‌کنند همان مقدار محیطی استفاده می‌شود.
- پورت پیش‌فرضی که لینک‌های کانفیگ تولید می‌کنند: `443`.
- تنظیم پورت کانفیگ به‌تنهایی listener، گواهی TLS، reverse proxy یا بازبودن پورت سرور را ایجاد نمی‌کند.

## نصب و اجرای محلی

نیازمند Python 3.11 یا نسخه سازگار:

```bash
git clone https://github.com/uxurx7rh7e7xr73uue73e8/-PompNetmohammadpanelvpn-.git
cd -PompNetmohammadpanelvpn-

python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

export ADMIN_USERNAME=ADMIN_tanel9990
export DATA_DIR=./data
export PORT=8080
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"

# بهتر است رمز محرمانه خودتان را در محیط اجرا تنظیم کنید:
export ADMIN_PASSWORD='رمز-محرمانه-خودت'

uvicorn main:app --host 0.0.0.0 --port "${PORT}"
```

سپس پنل را در مرورگر از مسیر `/login` باز کنید.

### رمز اولیه مدیر

- نام کاربری پیش‌فرض: `ADMIN_tanel9990`.
- رمز ثابت و عمومی در سورس قرار داده نشده است.
- اگر `ADMIN_PASSWORD` تنظیم نشود، برنامه یک رمز تصادفی می‌سازد، آن را در فایل خصوصی `DATA_DIR/.initial_admin_password` با دسترسی محدود ذخیره می‌کند و فقط در لاگ شروع اولیه هشدار می‌دهد.
- پوشه داده را خصوصی نگه دارید و حتماً Volume پایدار به `DATA_DIR` متصل کنید. رمز و فایل state را در GitHub منتشر نکنید.

## متغیرهای محیطی اصلی

| متغیر | کاربرد |
|---|---|
| `PORT` | پورت وب؛ پیش‌فرض 8080 |
| `DATA_DIR` | محل ذخیره state و کلید؛ پیش‌فرض `/data` |
| `SECRET_KEY` | کلید محرمانه نشست‌ها؛ در استقرار ثابت و امن تنظیم شود |
| `ADMIN_USERNAME` | نام کاربری مدیر؛ پیش‌فرض `ADMIN_tanel9990` |
| `ADMIN_PASSWORD` | رمز انتخابی مدیر؛ در Secrets میزبان تنظیم شود |
| `TELEGRAM_BOT_TOKEN` | توکن ربات تلگرام؛ اختیاری و محرمانه |
| `TELEGRAM_ADMIN_IDS` | شناسه عددی مدیران ربات؛ اختیاری |

## برند و پشتیبانی

- کانال تلگرام: [@pompnet](https://t.me/pompnet)
- گروه تلگرام: [PompNett](https://t.me/PompNett)
- پشتیبانی: [@NovaTunneli](https://t.me/NovaTunneli)
- اینستاگرام: [mohammad_panel_pomp_net](https://www.instagram.com/mohammad_panel_pomp_net/)
- یوتیوب: [POMP NET MOHAMMAD](https://youtube.com/@pompnetmohammad_m)
- گیت‌هاب: [POMP NET MOHAMMAD](https://github.com/uxurx7rh7e7xr73uue73e8)

## مجوز

مجوز MIT و اعلان‌های حقوق نشر فایل‌های اصلی حفظ می‌شوند. این مخزن نسخه سفارشی‌شده با برند POMP NET MOHAMMAD است؛ حفظ اعلان‌های حقوقی مجوز، به معنی نمایش برند upstream در رابط محصول نیست.
