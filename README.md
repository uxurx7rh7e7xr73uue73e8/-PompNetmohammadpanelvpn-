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

این مخزن `Dockerfile` و `railway.json` دارد؛ Builder روی Dockerfile و Healthcheck روی `/health` تنظیم شده‌اند. پس از اتصال مخزن به Railway و انتخاب شاخه `main`، هر commit جدید می‌تواند Deploy خودکار Railway را فعال کند؛ این رفتار فقط وقتی برقرار است که اتصال GitHub در خود Railway فعال و شاخهٔ متصل‌شده `main` باشد. در این مخزن Workflow خودکار VPS وجود ندارد؛ نصب VPS فقط با اجرای دستی `scripts/install-vps.sh` روی سرور انجام می‌شود.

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

**محدودیت مهم:** دکمه بالا فقط صفحه شروع Deploy را باز می‌کند؛ خودش بدون تأیید حساب Railway، اتصال GitHub، تنظیم Secrets و ایجاد Volume، Deploy را انجام نمی‌دهد. ثبت Commit و موفقیت CI به معنی Deploy زنده نیست. پس از Deploy باید وضعیت آخرین Deployment در Railway برابر `SUCCESS`، تعداد Replica فعال، دامنه و پاسخ عمومی `/health` بررسی شود. سپس یک UUID آزمایشی بساز و پاسخ `/sub/<UUID>` را از دامنه عمومی بررسی کن. Railway برای این مخزن فقط سرویس وب HTTP/WebSocket را پوشش می‌دهد؛ پورت‌های UDP مربوط به Hysteria2/TUIC و listenerهای مستقیم Reality را در این استقرار فرض نکن. عبور واقعی ترافیک و تأیید V2RayNG فقط با آزمایش از یک دستگاه/شبکه بیرونی قابل تأیید است و CI آن را اثبات نمی‌کند.

## نصب مستقیم سورس اصلی Technamooz روی VPS

این نصب‌کننده عمداً **مخزن اصلی** `technamooz/Panel_Technamooz_VPN` را Clone و اجرا می‌کند؛ از کد اجرایی Fork پمپ‌نت یا Docker Compose این مخزن استفاده نمی‌کند. فایل‌های اصلی برنامه از جمله `main.py`، `pages.py`، `relay_vless.py`، `speed_limit.py` و `xhttp_siz10.py` متعلق به upstream باقی می‌مانند.

روی Ubuntu 22.04 یا 24.04 با دسترسی root اجرا کن:

```bash
apt-get update && apt-get install -y curl
curl -fsSL https://raw.githubusercontent.com/uxurx7rh7e7xr73uue73e8/-PompNetmohammadpanelvpn-/main/scripts/install-vps.sh -o /root/pompnet-install.sh
bash /root/pompnet-install.sh
```

نصب‌کننده دامنه و نام کاربری مدیر را می‌پرسد، سورس اصلی را در `/opt/pompnet-technamooz` می‌گیرد، وابستگی‌های واقعی `requirements.txt` را در Python venv نصب می‌کند، سرویس systemd می‌سازد و Caddy را برای HTTPS خودکار روی پورت 443 و WebSocket reverse proxy تنظیم می‌کند. همچنین یک ناسازگاری مشخص upstream را به‌صورت idempotent اصلاح می‌کند: مسیر لینک Trojan را با مسیر WebSocket ثبت‌شده `/trojan/{uuid}` هماهنگ می‌کند؛ سایر فایل‌ها و منطق اصلی دست‌نخورده می‌مانند. برنامه فقط روی `127.0.0.1:8000` گوش می‌دهد؛ دسترسی عمومی پنل و مسیرهای WS از دامنه و TLS روی 443 است.

پیش‌نیازها: رکورد DNS دامنه باید به IP همین VPS اشاره کند؛ پورت‌های TCP 80 و 443 باید از اینترنت قابل دسترس و روی سرور آزاد باشند. اگر Nginx یا وب‌سرور دیگری این پورت‌ها را گرفته باشد، نصب‌کننده برای جلوگیری از قطع سرویس فعلی متوقف می‌شود؛ روی سرور دارای وب‌سایت فعال بدون یکپارچه‌سازی Reverse Proxy اجرا نکن. داده‌ها و وضعیت حساب‌ها در `/var/lib/pompnet-technamooz` می‌مانند؛ رمز مدیر در `/etc/pompnet-technamooz/panel.env` با دسترسی root ذخیره می‌شود؛ در نصب تازه، کپی اطلاعات ورود نیز در `/root/POMP_NET_TECHNAMOOZ_ADMIN.txt` با مجوز 600 ساخته می‌شود. فایل‌ها و داده‌های موجود را حذف نکن.

فرمان‌های بررسی:

```bash
systemctl status pompnet-technamooz caddy
journalctl -u pompnet-technamooz -n 100 --no-pager
curl -fsS http://127.0.0.1:8000/health
curl -fsS https://YOUR_DOMAIN/health
```

**محدودیت صادقانه:** Health محلی فقط اجرای برنامه را تأیید می‌کند. HTTPS عمومی پس از صدور گواهی باید جداگانه بررسی شود و اتصال واقعی V2RayNG/کلاینت، عبور ترافیک و محاسبه حجم/سرعت تا انجام تست از اینترنت تأییدشده نیستند. upstream در حال حاضر VLESS-WS، Trojan-WS و دو حالت XHTTP را فهرست می‌کند؛ این نصب‌کننده Hysteria2، TUIC یا VLESS Reality را اضافه یا ادعا نمی‌کند.

Workflow قدیمی Docker/Compose که با نصب مستقیم upstream سازگار نبود حذف شده است. در حال حاضر هیچ Workflow خودکار برای Deploy به VPS تعریف نشده؛ برای نصب VPS از دستورالعمل نصب‌کننده دستی همین بخش استفاده کن.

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
