<div align="center">

<img src="assets/pompnet-login.svg" width="180" alt="POMP NET MOHAMMAD">

# POMP NET MOHAMMAD
### پنل مدیریت اختصاصی

**قدرت ساخت، آزادی انتخاب، کنترل در دستان تو**

</div>

---

## معرفی

این مخزن نسخه سفارشی‌شده و قابل استقرار **POMP NET MOHAMMAD** بر پایه پروژه اصلی [Panel Technamooz VPN](https://github.com/technamooz/Panel_Technamooz_VPN) است. رابط فارسی RTL، برند مشکی/بنفش، صفحه ورود، داشبورد و صفحات اشتراک با برند POMP NET تنظیم شده‌اند؛ هسته مدیریت کاربران و اشتراک‌ها حفظ شده است.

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

این مخزن فایل‌های `Dockerfile` و `railway.json` دارد.

1. در Railway از GitHub همین مخزن مقصد را Import کن و شاخه `main` را انتخاب کن.
2. Builder را روی Dockerfile بگذار؛ Healthcheck مسیر `/health` است.
3. یک Volume بساز و آن را روی `/data` متصل کن تا کاربران و اشتراک‌ها بعد از Deploy پاک نشوند.
4. این متغیرها را در بخش Variables/Secrets تنظیم کن:

| متغیر | مقدار |
|---|---|
| `ADMIN_USERNAME` | `ADMIN_tanel9990` یا نام دلخواه |
| `ADMIN_PASSWORD` | رمز قوی و خصوصی خودت |
| `SECRET_KEY` | رشته تصادفی طولانی و محرمانه |
| `DATA_DIR` | `/data` |
| `PANEL_DOMAIN` | دامنه عمومی پنل، در صورت استفاده از دامنه اختصاصی |

Railway مقدار `PORT` را خودش تزریق می‌کند؛ آن را به‌صورت رشته ثابت مثل `$PORT` تنظیم نکن. بعد از ساخت دامنه، مسیر `/health` باید پاسخ 200 بدهد.

**محدودیت Railway:** این روش سرویس وب و مسیرهای HTTP/WebSocket را Deploy می‌کند؛ فایل Docker Compose و سرویس Caddy جداگانه در این استقرار اجرا نمی‌شوند. بنابراین باز بودن UDP برای Hysteria2/TUIC و دسترسی عمومی به listenerهای مستقیم Xray مثل REALITY را از این روش فرض نکن. برای کل مجموعه پروتکل‌ها از استقرار VPS با Docker Compose استفاده کن.

## استقرار کامل روی VPS با Docker Compose و TLS

این روش برای اجرای Caddy، Xray، sing-box و مسیرهای عمومی پروتکل‌هاست.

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
