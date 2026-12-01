# راهنمای استقرار POMP NET MOHAMMAD

## متغیرهای لازم
| متغیر | مقدار |
|---|---|
| `ADMIN_USERNAME` | نام کاربری مدیر دلخواه |
| `ADMIN_PASSWORD` | رمز قوی با حداقل ۱۲ کاراکتر |
| `DATA_DIR` | در Railway مقدار `/data` |
| `SECRET_KEY` | رشته تصادفی محرمانه و ثابت بین deployها |

## متغیرهای اختیاری ربات
- `TELEGRAM_BOT_TOKEN`: توکن ربات ساخته‌شده با BotFather
- `TELEGRAM_ADMIN_IDS`: شناسه عددی مدیران، جداشده با کاما

## Railway
1. مخزن GitHub را به یک Web Service متصل کنید.
2. Volume را به مسیر `/data` mount کنید.
3. متغیرهای بالا را در بخش Variables وارد کنید.
4. دستور Procfile از متغیر پورت Railway استفاده می‌کند.
5. Health check از مسیر `/health` انجام می‌شود.

## بررسی پس از استقرار
- صفحه ورود: `/login`
- داشبورد محافظت‌شده: `/dashboard`
- تصویر صفحه ورود: `/assets/pompnet-login.svg`
- سلامت سرویس: `/health`

## نکته مهم شبکه
دامنه HTTPS و پورت وب Railway به‌تنهایی تضمین‌کننده عبور VLESS، Trojan یا XHTTP نیست. هر پروتکل باید با سرور/شبکه مقصد و کلاینت واقعی آزمایش شود. این راهنما هیچ اتصال تست‌نشده‌ای را تأییدشده اعلام نمی‌کند.
