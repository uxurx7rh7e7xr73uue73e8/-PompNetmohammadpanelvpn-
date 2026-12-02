# POMP NET MOHAMMAD — SIGNATURE VPN PANEL

**Premium branded build based on the upstream Panel Technamooz VPN project.**

- Panel HTTP port: `8080`
- VPN configuration default port: `443`
- Admin username: `ADMIN_tanel9990`
- Set the requested password privately using the `ADMIN_PASSWORD` deployment variable. Credentials are intentionally not stored in this public repository.
- Upstream subscription routes: `/sub/{uuid}` and `/sub-group/{uuid_key}`, including supported Clash and sing-box variants.

## Deployment variables

Set `PORT=8080`, `ADMIN_USERNAME=ADMIN_tanel9990`, `ADMIN_PASSWORD` (your private password), `SECRET_KEY` (long random secret), and `RAILWAY_PUBLIC_DOMAIN` in the deployment platform's private Variables/Secrets screen.

The upstream API, persistence and protocol generation remain the application base. POMP NET branding, visual skin, logo and exported profile naming are customized separately.

**HTTPS:** port 443 requires a domain, valid TLS certificate, and platform ingress/reverse proxy routing to the panel service. The app listener remains on 8080 while generated VPN profiles default to 443. Build success alone does not prove a real VPN client connection.
