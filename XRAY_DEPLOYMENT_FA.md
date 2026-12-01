# هسته واقعی Xray در POMP NET MOHAMMAD

برای نصب مستقل پنل و هسته Xray روی VPS تمیز، راهنمای اصلی را دنبال کن:

- `VPS_INSTALL_FA.md`
- نصب‌کننده: `deploy/install-ubuntu.sh`
- سرویس Xray: `deploy/pompnet-xray.service`

## معماری

- پنل FastAPI روی loopback پورت 8000 اجرا می‌شود.
- Nginx روی TCP پورت 443 TLS را terminate می‌کند و مسیرهای UUIDدار WebSocket/XHTTP را به Inboundهای محلی Xray هدایت می‌کند.
- Xray فقط روی loopback پورت‌های اختصاصی هر کاربر گوش می‌دهد؛ API و آمار روی loopback پورت 10085 هستند.
- داده کاربران و اشتراک‌ها در State خود پنل باقی می‌ماند؛ مصرف از آمار Xray جمع‌آوری می‌شود.
- سرویس Xray با کاربر محدود سیستم اجرا می‌شود و کانفیگ اختصاصی آن در `/var/lib/pompnet-xray/config.json` است.
- مسیر map مربوط به Nginx جداگانه permission می‌گیرد؛ فایل کانفیگ شامل UUID کاربران برای Nginx قابل خواندن نیست.
- اگر کانفیگ موجود فاقد marker مالکیت POMP NET باشد، برنامه از جایگزین‌کردن آن خودداری می‌کند.

## پروتکل‌های provision شده

این adapter در نسخه فعلی VLESS-WS، Trojan-WS و VLESS-XHTTP (حالت‌های packet-up و stream-up) را می‌سازد. پروتکل‌های Hysteria2، TUIC، REALITY و WireGuard در این ماژول پیاده‌سازی نشده‌اند.

## همگام‌سازی و آمار

با `XRAY_AUTO_APPLY=1` حلقه reconcile کاربران پنل را با Xray همگام می‌کند. مصرف uplink/downlink از StatsService خوانده و delta آن در فایل پایدار مصرف ثبت می‌شود. کاربران غیرفعال، منقضی یا تمام‌حجم در ساخت کانفیگ بعدی حذف می‌شوند؛ بازه پیش‌فرض reconcile برابر ۳۰ ثانیه است.

## وضعیت و تست

- `GET /api/system/xray-core`: وضعیت واقعی باینری، سرویس، اعتبار کانفیگ و listenerهای محلی.
- `POST /api/system/xray-core/sync`: همگام‌سازی دستی.
- CI، کامپایل Python، smoke tests و اعتبارسنجی کانفیگ با Xray رسمی را اجرا می‌کند.

**مواردی که فقط روی VPS و از اینترنت قابل تأییدند:** دریافت گواهی TLS برای دامنه واقعی، دسترسی عمومی TCP 443، handshake واقعی v2rayNG، عبور ترافیک، ثبت مصرف و قطع کاربر منقضی. سبز بودن CI این تست‌ها را جایگزین نمی‌کند.

این شاخه adapter مستقیم برای Xray داخلی کانتینر PasarGuard نیست. روی میزبان دارای PasarGuard/Marzban نصب مستقل انجام نده؛ ابتدا باید adapter مخصوص runtime همان کانتینر ساخته و پورت‌ها و کانفیگ‌های فعلی بررسی شوند.
