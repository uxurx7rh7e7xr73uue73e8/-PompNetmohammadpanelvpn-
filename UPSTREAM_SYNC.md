# سند همگام‌سازی پروژهٔ اصلی Technamooz با POMP NET MOHAMMAD

این مخزن از پروژهٔ متن‌باز [technamooz/Panel_Technamooz_VPN](https://github.com/technamooz/Panel_Technamooz_VPN) منشعب و برای برند POMP NET MOHAMMAD سفارشی‌سازی شده است.

## وضعیت سورس در شاخهٔ main

در بازبینی شاخهٔ `main` در تاریخ 2026-12-02، اجزای اصلی پروژهٔ مرجع در مخزن حاضر وجود داشتند:

| جزء | فایل در این مخزن | کاربرد |
|---|---|---|
| برنامه و API اصلی FastAPI | `main.py` | ورود مدیر، مدیریت لینک‌ها و اشتراک‌ها، endpointها و سلامت سرویس |
| رابط کاربری و صفحات | `pages.py` | پنل مدیریت و صفحات عمومی اشتراک |
| رلهٔ انتقال | `relay_vless.py` | مسیر WebSocket برای VLESS و Trojan و relay به مقصد TCP |
| انتقال XHTTP | `xhttp_siz10.py` | مسیرهای packet-up و stream-up |
| محدودیت سرعت و IP | `speed_limit.py` | Token Bucket و ردیابی IP فعال |
| ربات تلگرام | `telegram_bot.py` | عملیات مدیریتی مجاز از طریق Telegram |
| مدیریت Xray Core | `xray_core.py` | ساخت تنظیمات VLESS/Trojan از لینک‌های پنل، اعتبارسنجی config و اجرای/توقف فرایند Xray |
| وابستگی‌ها | `requirements.txt` | کتابخانه‌های لازم برنامه |

این فایل‌ها با حفظ ساختار و ارتباط داخلی برنامه نگهداری شده‌اند؛ جایگزین‌کردن کورکورانهٔ آن‌ها با نسخهٔ خام upstream می‌تواند سفارشی‌سازی‌ها، اصلاحات امنیتی و سازگاری‌های افزوده‌شده را حذف کند.

## یکپارچه‌سازی‌های افزوده‌شده در این مخزن

- هویت بصری و نام محصول POMP NET MOHAMMAD / SUPER JINX.
- اصلاحات امنیتی و مدیریت امن رمزها و توکن ربات.
- پایداری داده‌ها با مسیر دادهٔ دائمی `/data`.
- تنظیمات Docker و Caddy برای HTTPS وب در استقرار VPS.
- پیکربندی Railway و health check.
- تست‌های regression و تست انتقال VLESS WebSocket به TCP echo محلی در CI.
- نصب Xray Core رسمی در Docker برای معماری‌های amd64/arm64؛ همگام‌سازی کاربران فعال VLESS/Trojan با lifecycle لینک‌های پنل؛ WebSocket bridge از FastAPI به inboundهای محلی Xray؛ API وضعیت هسته و تست اجرای واقعی فرایند Xray داخل کانتینر production.

## مرزهای فنی مهم

- Xray Core در Docker نصب و اجرا می‌شود. کاربران VLESS و Trojan از داده‌های پایدار پنل به config هسته تبدیل می‌شوند و عملیات ایجاد، ویرایش، فعال‌سازی و حذف لینک‌ها باعث sync مجدد config می‌شود.
- inboundهای Xray فقط روی loopback کانتینر گوش می‌دهند. WebSocket bridge در FastAPI ورودی عمومی را به inbound محلی متصل می‌کند؛ بنابراین TLS/HTTPS عمومی باید توسط Railway edge یا Caddy ارائه شود.
- سقف حجم از payloadهای WebSocket در bridge اعمال می‌شود؛ این شمارش معادل شمارندهٔ دقیق لایهٔ شبکه نیست. محدودیت IP و سرعت relay قدیمی به‌صورت خودکار به Xray منتقل نشده‌اند.
- XHTTP همچنان توسط handlerهای Python همین پروژه ارائه می‌شود. REALITY، gRPC، Hysteria2، TUIC و UDP/443 در این نسخه ادعا یا فعال نشده‌اند.
- CI نصب و اجرای فرایند Xray داخل کانتینر، اعتبار config، smoke tests و Docker build را بررسی می‌کند. این آزمایش‌ها اثبات اتصال اینترنتی عمومی یا import موفق در v2rayNG نیستند؛ آن تست به دامنه و استقرار زنده نیاز دارد.
- HTTPS وب روی TCP/443 با listener مستقل UDP/443 یکی نیست. برای اتصال نهایی باید دامنه، TLS، WebSocket و مسیر subscription روی میزبان عمومی بررسی شوند.

## لایسنس و انتساب

پروژهٔ مرجع با مجوز MIT منتشر شده است. فایل `LICENSE` و اطلاعیهٔ حق نشر upstream باید همراه توزیع این مشتق حفظ شوند. سفارشی‌سازی‌های این مخزن به معنی ادعای تألیف پروژهٔ اصلی Technamooz نیست.
