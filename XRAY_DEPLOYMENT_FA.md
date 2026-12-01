# راه‌اندازی هسته واقعی Xray برای POMP NET MOHAMMAD

این integration کانفیگ واقعی Xray را از کاربران فعال پنل می‌سازد. پروتکل‌های فعلاً provision‌شونده: VLESS-WS، Trojan-WS و VLESS-XHTTP. فایل‌های قبلی پنل، دیتابیس و اشتراک‌ها حذف یا بازنویسی نمی‌شوند.

## معماری

- TLS عمومی روی Nginx و پورت 443 خاتمه می‌یابد.
- Nginx مسیرهای UUIDدار را به پورت‌های loopback مجزای Xray هدایت می‌کند.
- Xray فقط روی 127.0.0.1 گوش می‌دهد؛ پورت‌های داخلی نباید عمومی شوند.
- پنل همچنان مدیریت کاربران، حجم، انقضا و اشتراک‌ها را نگه می‌دارد.
- حلقه همگام‌سازی، فقط با XRAY_AUTO_APPLY=1 فعال می‌شود.

## نیازمندی‌ها

Ubuntu VPS با دسترسی root، Xray Core نصب‌شده، systemd و Nginx با TLS معتبر برای دامنه پنل. این بخش روی Railway به‌تنهایی قابل اجرا نیست؛ Railway جایگزین VPS دارای پورت عمومی TCP/UDP نیست.

## متغیرهای محیطی

- XRAY_AUTO_APPLY=1
- XRAY_BINARY=/usr/local/bin/xray (مسیر واقعی خروجی which xray)
- XRAY_CONFIG=/usr/local/etc/xray/config.json (باید دقیقاً همان فایلی باشد که سرویس systemd اجرا می‌کند)
- XRAY_CONFIG_GROUP=xray (گروهی که سرویس Xray با آن اجرا می‌شود و باید اجازه خواندن فایل کانفیگ داشته باشد)
- XRAY_CONFIG_MODE=0640
- XRAY_SERVICE=xray
- XRAY_NGINX_MAP=/etc/nginx/conf.d/pompnet-xray-map.conf
- NGINX_SERVICE=nginx
- XRAY_LOCAL_HOST=127.0.0.1
- XRAY_LOCAL_PORT_START=21000
- XRAY_PUBLIC_PORT=443
- XRAY_API_SERVER=127.0.0.1:10085
- XRAY_API_PORT=10085
- XRAY_USAGE_STATE=/data/xray-usage.json
- XRAY_NGINX_ROUTING_READY=1 (فقط پس از include کردن snippet و تست واقعی مسیرها)
- XRAY_RECONCILE_INTERVAL=30

**هشدار:** فعال‌کردن XRAY_AUTO_APPLY باعث جایگزینی فایل XRAY_CONFIG تعیین‌شده می‌شود. قبل از فعال‌سازی، از کانفیگ موجود backup بگیرید و مطمئن شوید آن فایل فقط متعلق به همین integration است. هرگز فایل کانفیگ Xray سرویس دیگری را بدون backup و بررسی مسیر ExecStart انتخاب نکنید.

## تنظیم Nginx

فایل تولیدشده pompnet-xray-map.conf شامل map مسیرها به پورت‌های داخلی است و باید در context بخش http بارگذاری شود (معمولاً include فایل‌های /etc/nginx/conf.d/*.conf همین کار را می‌کند).

فایل آماده nginx/pompnet-xray-location.conf را درون server مربوط به HTTPS دامنه include کنید، قبل از location عمومی پنل. همچنین فایل map تولیدشده باید در context http لود شود:

```nginx
location ~ ^/(ws|xhttp-siz10)/ {
    proxy_pass http://$pompnet_xray_backend;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_read_timeout 3600s;
    proxy_send_timeout 3600s;
}
```

این location فقط مسیرهای WS/XHTTP را به Xray می‌فرستد؛ سایر مسیرها به پنل فعلی می‌رسند. سپس ابتدا nginx -t و بعد systemctl reload nginx را اجرا کنید.

## همگام‌سازی و بررسی

پس از تنظیم سرویس‌ها و متغیرها، پنل را اجرا کنید. در صفحه ورود/داشبورد، با نشست ادمین:
- GET /api/system/xray-core وضعیت واقعی باینری، اعتبار کانفیگ و سرویس‌ها را گزارش می‌کند.
- POST /api/system/xray-core/sync همگام‌سازی فوری را اجرا می‌کند.
- با XRAY_AUTO_APPLY=1، reconciler هر 30 ثانیه تغییر کاربران را اعمال می‌کند و StatsService واقعی Xray را برای ثبت اختلاف مصرف هر کاربر می‌خواند.
- مقدار XRAY_NGINX_ROUTING_READY را فقط بعد از نصب و بررسی location در Nginx برابر 1 کنید؛ در غیر این صورت وضعیت ready نخواهد شد.

## محدودیت‌های صریح

- ساخت کانفیگ JSON و پاس‌شدن xray run -test به معنی تست اتصال کلاینت نیست.
- XHTTP نیازمند نسخه Xray دارای transport xhttp است.
- TLS، DNS، فایروال و مسیر Nginx باید روی VPS واقعی تنظیم شوند.
- مصرف واقعی حجم و قطع لحظه‌ای کاربر باید با Xray stats/API یا ابزار accounting متصل شود؛ آمار قدیمی relay پنل به‌صورت خودکار معادل مصرف Xray نیست.
- تا پیش از تست v2rayNG از شبکه بیرونی، اتصال واقعی را تأییدشده اعلام نکنید.
