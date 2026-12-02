# POMP NET MOHAMMAD — گزارش فنی و ممیزی همگام‌سازی Technamooz

آخرین ممیزی مستقیم فایل‌ها: 2026-12-02  
شاخه هر دو مخزن: `main`

## مخزن مرجع

- upstream: https://github.com/technamooz/Panel_Technamooz_VPN
- نسخه POMP NET: https://github.com/uxurx7rh7e7xr73uue73e8/-PompNetmohammadpanelvpn-/tree/main
- چارچوب پایه: Python / FastAPI

## مقایسه مستقیم فایل‌های اصلی

محتوای هر فایل از هر دو شاخه `main` مستقیماً دریافت شد. ستون طول، تعداد نویسه‌های محتوای UTF-8 پس از دریافت است؛ این عدد اندازه بایتی نیست. SHAها شناسه blob همان نسخه فایل در زمان ممیزی هستند.

| فایل | upstream نویسه | POMP NET نویسه | SHA blob نسخه POMP NET |
|---|---:|---:|---|
| `main.py` | 54,817 | 131,983 | `6b56fb1d6e3f1b69a9e87aee5eef8058df6bd789` |
| `pages.py` | 432,983 | 487,315 | `c75bb787ffd5ae2ef8e95e46928632259430fbe0` |
| `relay_vless.py` | 10,840 | 11,263 | `9976a1e4ce89fc01129b62f6d7410af6b709089e` |
| `speed_limit.py` | 3,156 | 3,178 | `ec2baa5ef33f84d43fad642b1e647d8d67d800b5` |
| `telegram_bot.py` | 48,887 | 48,923 | `6fa2927dabe8782d106d700ef99ab0301dd8eae6` |
| `xhttp_siz10.py` | 17,226 | 17,249 | `9880616dcc18b1344d32d2f66359f7d695ba7e68` |

SHA فایل‌های upstream در همان ترتیب:
- `main.py`: `42e9d2cffb2c96ffb70ff60c40d17f7b1d84a348`
- `pages.py`: `5cf93860ddeb45057515d2e7ec634019d1162d36`
- `relay_vless.py`: `a55ea185718bc6e9ad7cd2a7e6dba8af1c2527c5`
- `speed_limit.py`: `726860647b5587e0999efc2dbe5a1e7a146b00df`
- `telegram_bot.py`: `b64e91ddcf04297a8330d4613389f7a13038713d`
- `xhttp_siz10.py`: `c0fc4635e647e34e1e0ebcb530d4a8add39dcff7`

## نتیجه ممیزی

- هر شش ماژول اصلی بالا در شاخه `main` نسخه POMP NET وجود دارند.
- فایل‌های POMP NET با upstream یکسانِ بایت‌به‌بایت نیستند؛ آن‌ها نسخه‌های سفارشی‌شده/گسترش‌یافته‌اند. بزرگ‌تر بودن فایل به‌تنهایی اثبات حفظ همه رفتارهای upstream نیست.
- `requirements.txt` در دو مخزن در زمان بررسی محتوای یکسان داشت.
- `Procfile` نسخه POMP NET اجرای `docker-entrypoint.sh` را انتخاب می‌کند؛ upstream مستقیماً Uvicorn را اجرا می‌کند. این تفاوت عمدی و مرتبط با راه‌اندازی Docker/Xray است.
- `railway.json` نسخه POMP NET از Dockerfile استفاده می‌کند و دستور شروع اختصاصی دارد؛ نسخه upstream این تنظیمات Docker را ندارد.

## توسعه‌های اختصاصی نسخه POMP NET

- برند رابط: **POMP NET MOHAMMAD**؛ پوسته فارسی/RTL با تم مشکی و بنفش.
- فایل‌های Docker، Caddy و Xray Core برای مسیرهای حمل‌ونقل پشتیبانی‌شده.
- APIها و همگام‌سازی state پنل با پیکربندی Xray.
- تست‌های CI و تست‌های قراردادی/یکپارچگی در مخزن.

## مرزهای تأیید — مهم

وجود کد، تنظیم Docker یا سبز شدن CI به معنی Deploy عمومی موفق نیست. تا زمانی که روی میزبان عمومی دامنه و TLS و پورت 443 بررسی نشده و کلاینت واقعی آزمایش نشده باشد، اتصال عمومی v2rayNG تأییدشده نیست. این گزارش ادعای تست end-to-end یا دسترسی عمومی نمی‌کند.

طبق قرارداد مستندشده فعلی، قابلیت‌های حمل‌ونقل هدف شامل VLESS WebSocket، Trojan WebSocket و XHTTP packet-up/stream-up است. VMess، Reality، gRPC، Hysteria2، TUIC و UDP/443 را نباید فعال یا تأییدشده معرفی کرد مگر پس از پیاده‌سازی و آزمون مستقل.

## مجوز و انتساب

اعلان‌های حقوق نشر و مجوز upstream باید حفظ شوند. POMP NET MOHAMMAD نام نسخه سفارشی است و ادعای مالکیت بر پروژه upstream یا ارتباط رسمی با نگه‌دارندگان آن نیست.
