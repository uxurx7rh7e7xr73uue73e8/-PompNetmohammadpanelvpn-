<div align="center">

<img src="assets/pompnet-login.svg" width="180" alt="POMP NET MOHAMMAD">

# POMP NET MOHAMMAD
### پنل مدیریت اختصاصی

**قدرت ساخت، آزادی انتخاب، کنترل در دستان تو**

[![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/new)

</div>

---

## معرفی

این مخزن نسخه سفارشی‌شده و قابل استقرار **POMP NET MOHAMMAD** بر پایه پروژه اصلی [Panel Technamooz VPN](https://github.com/technamooz/Panel_Technamooz_VPN) است. رابط فارسی RTL، هویت بصری مشکی و بنفش نئونی، صفحه ورود، داشبورد و صفحات اشتراک با برند POMP NET تنظیم شده‌اند؛ هسته مدیریت کاربران و اشتراک‌ها حفظ شده است.

این برنامه یک پنل واقعی FastAPI است؛ اطلاعات داشبورد و لینک‌ها از backend خوانده می‌شوند و مقدارهای آماری نمایشی ثابت نیستند.

## قابلیت‌های پیاده‌سازی‌شده

| بخش | وضعیت |
|---|---|
| ورود مدیر | نشست امن، CAPTCHA تصویری، محدودیت تلاش و راه‌اندازی اولیه |
| مدیریت کانفیگ | ساخت، ویرایش، فعال/غیرفعال‌سازی، تمدید، ریست حجم و حذف |
| اشتراک | لینک تکی و گروهی، رمز گروه، صفحه عمومی، QR و خروجی‌های کلاینت |
| محدودیت‌ها | حجم، تاریخ انقضا، تعداد IP و سرعت |
| داشبورد | آمار واقعی backend، فعالیت‌ها، مصرف و توزیع پروتکل‌ها |
| Xray Core | نصب در Docker، ساخت کانفیگ واقعی و راه‌اندازی خودکار؛ همگام‌سازی پس از تغییر کاربران |
| sing-box | نصب در Docker و مدیریت listenerهای UDP در صورت آماده بودن گواهی TLS |
| پایداری داده | ذخیره state و کلیدها در مسیر داده پایدار `/data` |
| ظاهر | فارسی RTL، واکنش‌گرا برای موبایل، مشکی و بنفش نئونی |

### پروتکل‌ها و پیش‌نیازهای هرکدام

- **VLESS WebSocket** و **Trojan WebSocket**: مسیر عمومی HTTPS/WSS روی پورت TCP 443.
- **VMess WebSocket** و **XHTTP Packet-Up / Stream-Up**: هسته Xray و مسیرهای reverse-proxy تعریف‌شده در Caddy.
- **VLESS gRPC**: نیازمند تنظیم سرویس gRPC و مسیر Caddy.
- **VLESS REALITY**: نیازمند کلید خصوصی/عمومی، Short ID، نام سرور و پورت TCP جداگانه.
- **Hysteria2 و TUIC**: نیازمند sing-box، گواهی TLS معتبر و باز بودن پورت‌های UDP مربوطه.

انتخاب یک پروتکل در پنل به‌تنهایی به معنی باز بودن پورت یا آماده بودن گواهی نیست. وضعیت listenerها از بخش وضعیت هسته‌ها قابل بررسی است.

**محدودیت فعلی سهمیه در sing-box:** برای Hysteria2/TUIC هنوز شمارنده مصرف حجم، محدودیت سرعت و محدودیت IP به پنل متصل نشده‌اند. برای جلوگیری از دور زدن سقف حجم، لینک‌های دارای سقف حجم در listenerهای sing-box فعال نمی‌شوند؛ انقضا همچنان بررسی می‌شود. برای این دو پروتکل فعلاً روی کنترل حجم/سرعت/IP حساب نکن.

## پورت‌ها

| کاربرد | مقدار پیش‌فرض |
|---|---:|
| پنل وب | TCP 8080 |
| لینک‌های معمول VLESS/Trojan | TCP 443 از طریق HTTPS/WSS |
| XHTTP / gRPC / VMess | از طریق Caddy روی TCP 443 و پورت‌های داخلی |
| VLESS REALITY | TCP 8443 |
| Hysteria2 | UDP 443 |
| TUIC | UDP 8445 |

در Railway مقدار معتبر `PORT` که پلتفرم تزریق می‌کند اولویت دارد؛ در Docker Compose پورت پنل 8080 است. عدد 443 در URI کانفیگ، جایگزین listener، TLS یا تنظیم شبکه سرور نیست.

## استقرار روی Railway

**شروع استقرار:** روی دکمه Deploy on Railway بالای همین README بزن؛ یا از [صفحه ساخت پروژه Railway](https://railway.com/new) گزینه **Deploy from GitHub repo** را انتخاب و مخزن `uxurx7rh7e7xr73uue73e8/-PompNetmohammadpanelvpn-` و شاخه `main` را انتخاب کن. Railway باید به GitHub متصل باشد.

این مخزن `Dockerfile` و `railway.json` دارد؛ Builder روی Dockerfile و Healthcheck روی `/health` تنظیم شده‌اند. پس از اتصال مخزن، هر commit جدید روی شاخه متصل‌شده می‌تواند Deploy خودکار را فعال کند. برای VPS نیز Workflow با هر Push به `main` به‌صورت خودکار اجرا می‌شود؛ اگر Secrets لازم VPS تعریف نشده باشند، مرحله Deploy با پیام روشن Skip می‌شود و هیچ سروری دست‌کاری نمی‌شود.

### تنظیمات اجباری پس از اتصال مخزن

1. در سرویس Railway بخش **Variables** این موارد را به‌صورت Secret تنظیم کن:
   - `ADMIN_USERNAME`: نام کاربری مدیر دلخواه و غیرقابل حدس.
   - `ADMIN_PASSWORD`: رمز قوی و یکتا؛ هرگز آن را در GitHub قرار نده.
   - `SECRET_KEY`: مقدار تصادفی محرمانه و طولانی.
   - `DATA_DIR`: مقدار دقیق `/data`.
2. در بخش **Volumes** یک Volume دائمی بساز و به مسیر `/data` متصل کن. بدون Volume دائمی، ماندگاری کاربران و اشتراک‌ها پس از جایگزینی کانتینر تضمین نمی‌شود.
3. در **Networking** دامنه عمومی Railway را برای سرویس وب بساز. همین hostname خودکار مبنای لینک‌های اشتراک است؛ در حالت عادی نیازی به تعیین `PANEL_DOMAIN` نیست.
4. پس از Deploy، آدرس `https://YOUR-RAILWAY-DOMAIN/health` باید پاسخ HTTP 200 بدهد؛ سپس ورود مدیر و ایجاد یک کاربر آزمایشی را بررسی کن.

Railway مقدار `PORT` و دامنه عمومی خود را تزریق می‌کند؛ `PORT` را با مقدار ثابت یا رشته `$PORT` در Variables بازنویسی نکن. اگر `PANEL_DOMAIN` را قبلاً به‌عنوان Variable ساخته‌ای، برای استفاده از دامنه خودکار Railway آن را حذف یا خالی کن. رمز مدیر و `SECRET_KEY` را در Commit، Issue یا README منتشر نکن.

**دامنه سفارشی روی Railway:** اگر hostname دیگری را به سرویس متصل کردی، آن hostname را در Variable با نام `ALLOWED_PUBLIC_HOSTS` وارد کن. برای چند hostname از فهرست جداشده با کاما استفاده کن؛ مثلاً `panel.example.com,sub.example.com`. مقدار `PANEL_DOMAIN` فقط hostname پیش‌فرض/fallback است و برای دامنه Railway لازم نیست. هدر `Host` دلخواه و ناشناخته پذیرفته نمی‌شود تا امکان جعل لینک اشتراک از طریق Host Header ایجاد نشود.

**محدودیت مهم:** دکمه بالا فقط صفحه شروع Deploy را باز می‌کند؛ خودش بدون تأیید حساب Railway، اتصال GitHub، تنظیم Secrets و ایجاد Volume، Deploy را انجام نمی‌دهد. Railway برای این مخزن فقط سرویس وب HTTP/WebSocket را پوشش می‌دهد؛ پورت‌های UDP مربوط به Hysteria2/TUIC و listenerهای مستقیم Reality را در این استقرار فرض نکن.

## استقرار کامل روی VPS با Docker Compose و TLS

این روش برای اجرای Caddy، Xray، sing-box و مسیرهای عمومی پروتکل‌هاست. برای نصب اولیه روی Ubuntu 22.04/24.04، لازم نیست از قبل Docker یا فایل `.env` بسازی؛ نصب‌کننده رسمی مخزن این کارها را انجام می‌دهد. روی VPS با دسترسی root اجرا کن:

```bash
apt-get update && apt-get install -y curl
curl -fsSL https://raw.githubusercontent.com/uxurx7rh7e7xr73uue73e8/-PompNetmohammadpanelvpn-/main/scripts/install-vps.sh -o /root/pompnet-install.sh
bash /root/pompnet-install.sh
```

اسکریپت دامنه را می‌پرسد، Docker و Compose را آماده می‌کند، مخزن را در `/opt/pompnet-mohammad` دریافت می‌کند، `.env` خصوصی می‌سازد (در صورت خالی بودن رمز مدیر، رمز تصادفی ایجاد می‌کند)، کانتینرها را Build/Start می‌کند و Health محلی و HTTPS عمومی را بررسی می‌کند. فایل `.env` و Volume داده را حذف نکن. نصب‌کننده فقط روی Ubuntu 22.04/24.04 اجرا می‌شود؛ دامنه باید پیش از اجرا به IP VPS اشاره کند و ورودی TCP پورت‌های 80 و 443 از اینترنت مجاز باشد. اگر UFW از قبل فعال باشد، اسکریپت پورت‌های لازم را باز می‌کند؛ اگر غیرفعال باشد، آن را خودکار فعال نمی‌کند تا اتصال SSH قطع نشود.

برای فعال شدن Deploy خودکار بعد از هر تغییر در شاخه `main`، در GitHub بخش Settings → Secrets and variables → Actions این Secrets را تعریف کن: `VPS_HOST`، `VPS_USER`، `VPS_SSH_KEY`، `VPS_DEPLOY_PATH` و `PANEL_DOMAIN`؛ در صورت نیاز `VPS_PORT` را هم تعریف کن (پیش‌فرض 22). مسیر `VPS_DEPLOY_PATH` باید روی VPS از قبل شامل Clone همین مخزن و فایل محرمانه `.env` باشد. Workflow نسخه `main` را دریافت، Compose را اعتبارسنجی، سرویس‌ها را Build/Restart و HTTPS `/health` را بررسی می‌کند. اگر Secrets ناقص باشند، Deploy انجام نمی‌شود. این سازوکار VPS را از صفر provision نمی‌کند و DNS/Firewall/دامنه را به‌جای مالک تنظیم نمی‌کند.

1. یک دامنه به IP سرور وصل کن و رکورد DNS آن را آماده کن.
2. روی سرور پورت‌های TCP 80 و 443 را باز کن. برای پروتکل‌های اختیاری، TCP 8443 و UDP 443 و UDP 8445 را نیز مطابق نیاز باز کن.
3. فایل نمونه را کپی و مقادیرش را تنظیم کن:

```bash
cp .env.example .env
```

4. در `.env` مقدار واقعی `PANEL_DOMAIN`، نام ایمیل و رمزهای محرمانه را قرار بده. رمز مدیر و `SECRET_KEY` را هرگز در GitHub Commit نکن.
5. اجرا:

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f app
```

Caddy گواهی TLS دامنه را دریافت می‌کند. پنل از مسیر `https://YOUR_DOMAIN/login` در دسترس است. پورت مستقیم 8080 را در Firewall فقط برای IP مدیر باز بگذار یا دسترسی عمومی آن را ببند؛ دسترسی عمومی امن را از HTTPS روی 443 انجام بده.

## دامنه عمومی پنل و لینک‌های اشتراک

- روی Railway، اگر `PANEL_DOMAIN` تنظیم نشده باشد، دامنه عمومی تزریق‌شده توسط Railway مبنای لینک‌های پنل و اشتراک است.
- برای VPS، `PANEL_DOMAIN` را روی hostname عمومی تنظیم کن تا در ساخت لینک‌ها به‌عنوان hostname پیش‌فرض استفاده شود.
- hostnameهای عمومی اضافه، از جمله دامنه سفارشی متصل‌شده به Railway، فقط وقتی پذیرفته می‌شوند که در `ALLOWED_PUBLIC_HOSTS` فهرست شده باشند. این allowlist را با hostname دقیق و بدون scheme یا path تنظیم کن.
- اگر برنامه پشت reverse proxy است و باید `X-Forwarded-Host` را بخواند، `TRUST_PROXY_HEADERS=true` را فقط زمانی فعال کن که پراکسی مورد اعتماد این هدر را خودش بازنویسی می‌کند.
- پروژه دامنه ثابت Technamooz را کپی نمی‌کند؛ hostname خروجی از دامنه‌ای می‌آید که واقعاً به سرویس POMP NET متصل و در تنظیمات اعتماد مجاز شده است.

## راه‌اندازی مدیر و نگهداری داده

- نام کاربری پیش‌فرض: `ADMIN_tanel9990`.
- رمز ثابت داخل سورس قرار ندارد. روش پیشنهادی، تنظیم `ADMIN_PASSWORD` در Secrets پیش از اولین اجراست.
- اگر رمز محیطی تنظیم نشود، رمز اولیه تصادفی در فایل `/data/INITIAL_ADMIN_CREDENTIALS.txt` با مجوز محدود ذخیره می‌شود؛ Volume را خصوصی نگه دار.
- پوشه `/data` را حذف نکن؛ فایل state، کلید برنامه و اطلاعات کاربران آنجا نگهداری می‌شوند.
- برای ربات تلگرام، `TELEGRAM_BOT_TOKEN` و `TELEGRAM_ADMIN_IDS` را فقط در Secrets تنظیم کن.

## بررسی و مرز تست‌ها

GitHub Actions برای این مخزن بررسی‌های Python، تست‌های backend، اعتبارسنجی Docker Compose، ساخت Docker image و تست کانتینر انجام می‌دهد. تست کانتینری شامل بررسی پاسخ health و پردازش هدر VLESS توسط Xray از مسیر مستقیم و bridge برنامه است.

این تست‌ها **اثبات اتصال عمومی اینترنت یا تأیید نهایی V2RayNG روی دامنه واقعی نیستند**. پس از Deploy باید DNS، گواهی TLS، پورت‌ها و اتصال کلاینت واقعی روی سرور خودت جداگانه آزمایش شوند.

## برند و پشتیبانی

- کانال تلگرام: [@pompnet](https://t.me/pompnet)
- گروه تلگرام: [PompNett](https://t.me/PompNett)
- پشتیبانی: [@NovaTunneli](https://t.me/NovaTunneli)
- اینستاگرام: [mohammad_panel_pomp_net](https://www.instagram.com/mohammad_panel_pomp_net/)
- یوتیوب: [POMP NET MOHAMMAD](https://youtube.com/@pompnetmohammad_m)
- گیت‌هاب: [POMP NET MOHAMMAD](https://github.com/uxurx7rh7e7xr73uue73e8)

## مجوز

مجوز MIT و اعلان‌های حقوق نشر فایل‌های اصلی حفظ می‌شوند. تغییر برند رابط کاربری، اعلان‌های حقوقی و مجوز منبع اصلی را حذف نمی‌کند.


## Configuration naming

New configurations use the English signature **MOHAMMAD POMP NET** with a distinctive violet-edition suffix. Generated client remarks and exported node names carry the same brand prefix; the stored UUIDs, subscription tokens, user data, and existing configuration labels are not rewritten. Existing customer configurations remain intact. The default label is `MOHAMMAD POMP NET ✦ VIOLET PHANTOM`.
