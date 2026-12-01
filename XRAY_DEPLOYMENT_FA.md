# راه‌اندازی هسته واقعی Xray برای POMP NET MOHAMMAD

این مسیر، یک سرویس مستقل و ایزوله Xray برای POMP NET می‌سازد. کاربران و اشتراک‌های پنل منبع اصلی داده باقی می‌مانند؛ فایل دیتابیس/State پاسارگارد یا Xray موجود نباید دست‌کاری شود.

## وضعیت سازگاری را درست بدانید

- این روش برای Ubuntu VPS با systemd و Nginx طراحی شده است.
- این نسخه **اتصال مستقیم به Xray داخلی کانتینر PasarGuard را پیاده‌سازی نمی‌کند**. روی سروری که PasarGuard فعال دارد، تا زمان بررسی دقیق کانفیگ و پورت‌ها، نصب نکنید.
- Railway فقط میزبان پنل وب است؛ Xray و TLS عمومی باید روی VPS اجرا شوند.
- فقط VLESS-WS، Trojan-WS و VLESS-XHTTP در builder فعلی provision می‌شوند. Hysteria2، TUIC، REALITY و WireGuard در این ماژول پیاده‌سازی نشده‌اند.

## ایزوله‌سازی و حفاظت از کانفیگ

مسیر پیش‌فرض Xray مخصوص POMP NET است: `/var/lib/pompnet-xray/config.json` و سرویس systemd مستقل `pompnet-xray`. برنامه از جایگزین‌کردن فایل پیش‌فرض Xray یا PasarGuard خودداری می‌کند. اگر فایل از قبل وجود داشته باشد و marker مالکیت POMP NET نداشته باشد، عملیات با خطا متوقف می‌شود.

سرویس systemd در `deploy/pompnet-xray.service` قرار دارد. Xray به‌عنوان کاربر محدود `xray` اجرا می‌شود. نصب‌کننده باید باینری رسمی Xray را در `/usr/local/bin/xray` قرار دهد، کاربر و گروه `xray` را بسازد و سرویس را نصب کند.

## پیش‌نیازهای VPS

- Ubuntu با systemd
- دامنه‌ای که A/AAAA آن به همین VPS اشاره کند
- Nginx و گواهی TLS معتبر برای همان دامنه
- Xray Core در `/usr/local/bin/xray`
- کاربر و گروه سیستم `xray`
- باز بودن TCP پورت 443 از اینترنت
- پنل POMP NET روی همان سرور یا اتصال شبکه امن و قابل دسترس به API آن

## متغیرهای محیطی

```env
XRAY_AUTO_APPLY=1
XRAY_BINARY=/usr/local/bin/xray
XRAY_CONFIG=/var/lib/pompnet-xray/config.json
XRAY_CONFIG_GROUP=pompnet-xray
XRAY_CONFIG_MODE=0640
XRAY_SERVICE=pompnet-xray
XRAY_NGINX_MAP=/var/lib/pompnet-xray/nginx-map.conf
NGINX_SERVICE=nginx
XRAY_LOCAL_HOST=127.0.0.1
XRAY_LOCAL_PORT_START=21000
XRAY_PUBLIC_PORT=443
XRAY_API_SERVER=127.0.0.1:10085
XRAY_API_PORT=10085
XRAY_USAGE_STATE=/data/xray-usage.json
XRAY_RECONCILE_INTERVAL=30
```

**هشدار:** `XRAY_ALLOW_UNMANAGED_CONFIG=1` را فعال نکنید مگر اینکه مالکیت و مسیر فایل سفارشی را خودتان بررسی کرده باشید. فایل کانفیگ سرویس دیگر را به این integration ندهید.

## نصب سرویس مستقل Xray

نمونه مراحل (پس از اطمینان از اینکه پورت‌ها و سرویس‌ها با PasarGuard تداخل ندارند):

```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin xray 2>/dev/null || true
sudo groupadd --system pompnet-xray 2>/dev/null || true
sudo usermod -aG pompnet-xray xray
# نام کاربر اجرای FastAPI را جایگزین کنید:
sudo usermod -aG pompnet-xray PANEL_USER
sudo install -d -o root -g pompnet-xray -m 2770 /var/lib/pompnet-xray
sudo install -m 0644 deploy/pompnet-xray.service /etc/systemd/system/pompnet-xray.service
sudo systemctl daemon-reload
sudo systemctl enable pompnet-xray
# پس از افزودن گروه، سرویس پنل را restart کنید تا گروه جدید اعمال شود.
```

سرویس تا زمانی که پنل اولین کانفیگ معتبر را تولید نکند، ممکن است شروع نشود. ابتدا نصب Nginx/TLS و مسیرهای زیر را آماده کنید، سپس از API همگام‌سازی پنل استفاده کنید.

## Nginx و TLS روی دامنه

فایل `nginx/pompnet-xray-location.conf` باید داخل server block مربوط به HTTPS دامنه و قبل از location عمومی پنل include شود. فایل map تولیدی در `/var/lib/pompnet-xray/nginx-map.conf` باید با یک دستور `include /var/lib/pompnet-xray/nginx-map.conf;` در context `http` بارگذاری شود. مسیر `/var/lib` عمداً برای دسترسی نوشتن محدود پنل و خواندن توسط Nginx انتخاب شده است.

نمونه location:

```nginx
location ~ ^/(ws|xhttp-siz10)/ {
    proxy_pass http://$pompnet_xray_backend;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_buffering off;
    proxy_read_timeout 3600s;
    proxy_send_timeout 3600s;
}
```

پیش از reload:
```bash
sudo nginx -t
sudo systemctl reload nginx
```

## مجوز محدود برای کنترل سرویس

فرآیند پنل باید فقط سه فرمان مشخص را با sudo اجرا کند (اعتبارسنجی Nginx، restart سرویس Xray و reload Nginx). نام کاربر اجرای پنل را جایگزین `PANEL_USER` کنید و فایل sudoers را با `visudo` اعتبارسنجی کنید:

```sudoers
PANEL_USER ALL=(root) NOPASSWD: /usr/sbin/nginx -t, /bin/systemctl restart pompnet-xray, /bin/systemctl reload nginx
```

مسیر واقعی systemctl را با `command -v systemctl` بررسی کنید؛ اگر `/usr/bin/systemctl` بود، همان را در sudoers قرار دهید. هرگز دسترسی sudo عمومی به پنل ندهید.

## اتصال و تست واقعی

- وضعیت: `GET /api/system/xray-core` (نیازمند ورود ادمین)
- همگام‌سازی دستی: `POST /api/system/xray-core/sync`
- حلقه خودکار: فقط با `XRAY_AUTO_APPLY=1`
- Nginx باید مسیرهای UUIDدار را به پورت‌های loopback بفرستد.
- برای تست عمومی 443 از یک شبکه بیرونی استفاده کنید؛ چک loopback به‌تنهایی دسترسی اینترنتی را ثابت نمی‌کند.
- لینک را در v2rayNG وارد و handshake واقعی را بررسی کنید.
- مصرف فقط وقتی واقعی است که ترافیک از Xray همین سرویس عبور کند و StatsService آن را گزارش دهد.
- قطع کاربر منقضی/تمام‌حجم با حذف او از کانفیگ Xray در چرخه reconcile انجام می‌شود؛ بازه پیش‌فرض حداکثر حدود 30 ثانیه است، نه قطع آنی.

## محدودیت‌های تأیید

پاس‌شدن unit test یا `xray run -test` اتصال عمومی، TLS، v2rayNG، مصرف واقعی یا انقضای end-to-end را تأیید نمی‌کند. این موارد فقط پس از نصب روی VPS هدف و تست از اینترنت قابل علامت‌زدن به‌عنوان موفق هستند.
