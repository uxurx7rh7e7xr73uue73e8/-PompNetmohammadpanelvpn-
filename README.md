# POMP NET MOHAMMAD — SIGNATURE VPN PANEL

نسخه اختصاصی POMP NET MOHAMMAD بر پایه هسته اصلی پنل مرجع (با حفظ مجوز MIT و اعلان‌های حقوقی).

- Panel HTTP service: `8080`
- Generated VPN profile default: `443`
- Admin username default: `ADMIN_tanel9990`
- Set `ADMIN_PASSWORD` privately in the deployment Variables/Secrets screen to the password you requested. It is never committed to this public repository. If omitted, the app generates and stores a one-time initial password in its persistent data directory and logs a warning.
- Upstream subscription endpoints: `/sub/{uuid}` and `/sub-group/{uuid_key}`, including supported Clash and sing-box variants.

## Required deployment settings

`PORT=8080`, `ADMIN_USERNAME=ADMIN_tanel9990`, `ADMIN_PASSWORD=<private password>`, `SECRET_KEY=<long random secret>`, and the actual public domain in the platform's domain setting.

هسته API، ذخیره‌سازی و تولید پروتکل‌ها حفظ شده و هویت بصری و برند POMP NET MOHAMMAD روی آن اعمال شده است. The POMP NET identity, signature logo, dark-violet glass visual system and exported profile naming are customized.

**Port 443:** the app's web listener is 8080. Public HTTPS 443 requires a domain, valid TLS certificate, and platform ingress/reverse proxy routing. VPN profiles use 443 by default, but the port must be opened and the matching Xray/TLS transport deployed on the server. A build or generated subscription link alone does not prove a real V2RayNG connection.
