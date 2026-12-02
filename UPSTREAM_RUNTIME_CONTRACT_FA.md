# قرارداد نگهداری سورس مرجع Technamooz در POMP NET

آخرین commit مرجع که در این بررسی خوانده شد:
`ea66728bc6192579188a1d49993b990f444be2c9` (شاخه `main`).

مخزن مرجع: https://github.com/technamooz/Panel_Technamooz_VPN

## اجزای اجرایی که باید در نسخه سفارشی باقی بمانند

| جزء upstream | فایل متناظر در POMP NET | هدف |
|---|---|---|
| FastAPI و APIهای مدیریت | `main.py` | احراز هویت، مدیریت لینک/کاربر، گروه اشتراک و endpointها |
| صفحات وب | `pages.py` | ورود، داشبورد و صفحه عمومی اشتراک |
| تونل WebSocket | `relay_vless.py` | مسیر انتقال VLESS/Trojan |
| محدودیت سرعت/IP | `speed_limit.py` | محدودیت‌های اتصال |
| ربات تلگرام | `telegram_bot.py` | مدیریت از طریق ربات |
| انتقال XHTTP | `xhttp_siz10.py` | packet-up و stream-up |
| وابستگی‌های Python | `requirements.txt` | بسته‌های لازم برای اجرای upstream |
| اجرای ASGI | `Procfile` | فرمان اجرای میزبان‌های سازگار |
| تنظیم Railway | `railway.json` | پیکربندی استقرار Railway |
| مجوز | `LICENSE` | حفظ مجوز MIT |

وابستگی‌های upstream در `requirements.txt` نسخه POMP NET نیز نگهداری شده‌اند؛ وابستگی‌های اضافه فقط برای لایه‌های افزوده POMP NET هستند.

## کنترل خودکار

گردش‌کار `.github/workflows/upstream-compatibility.yml` به‌صورت هفتگی و با اجرای دستی، اسکریپت `scripts/check_upstream_compatibility.py` را اجرا می‌کند. این کنترل:
- وجود فایل‌های اجرایی پایه را بررسی می‌کند؛
- اطمینان می‌گیرد همه وابستگی‌های اعلام‌شده upstream در نسخه سفارشی موجود باشند؛
- callableها و routeهای تعریف‌شده در `main.py` مرجع را با نسخه سفارشی مقایسه می‌کند.

این کنترل عمداً فایل‌های سفارشی `Dockerfile`، `docker-compose.yml`، `Caddyfile`، `xray_core.py` و `singbox_core.py` را با فایل‌های upstream جایگزین نمی‌کند؛ آن‌ها لایه‌های افزوده‌اند و جایگزینی کورکورانه‌شان می‌تواند استقرار، داده‌ها یا قابلیت‌های اختصاصی را خراب کند.

## مرزهای فنی

حفظ سورس و وابستگی‌ها به معنی پشتیبانی عملیاتی همه پروتکل‌ها نیست. VLESS/Trojan WS و XHTTP در پایه upstream هستند. قابلیت‌های افزوده Xray و sing-box باید جداگانه با core واقعی، گواهی معتبر، پورت باز و تست کلاینت تأیید شوند. به‌خصوص Hysteria2/TUIC، حسابداری حجم آن‌ها، TCP/443، UDP/443 و اتصال v2rayNG را نباید صرفاً از روی وجود کد تأییدشده دانست.

هیچ state، رمز، کلید خصوصی، توکن یا فایل داده‌ای از نصب موجود نباید در جریان همگام‌سازی upstream بازنویسی یا commit شود. مجوز و اعلان‌های حقوقی upstream حفظ می‌شوند؛ برند رابط محصول POMP NET MOHAMMAD باقی می‌ماند.
