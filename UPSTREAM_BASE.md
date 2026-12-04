# Upstream base and customization

This repository's application base is **technamooz/Panel_Technamooz_VPN** (MIT).

Upstream: https://github.com/technamooz/Panel_Technamooz_VPN
Upstream default branch: main

## Production build integration

The production Dockerfile now clones the upstream repository at the immutable
revision `ea66728bc6192579188a1d49993b990f444be2c9`, verifies the checked-out
SHA, preserves its MIT license under `/usr/share/pompnet/UPSTREAM_LICENSE`,
and copies the upstream source into the image before the repository's own
`COPY . /app` overlay. The POMP NET source in this repository therefore takes
precedence at runtime while the upstream application is the pinned build base.
The upstream revision marker is stored at
`/usr/share/pompnet/UPSTREAM_BASE_COMMIT`.

## Integration policy

- Keep the upstream FastAPI application model, authentication flow, configuration/subscription endpoints, client export formats, and runtime integration as the foundation.
- Apply POMP NET MOHAMMAD branding and the black / neon-violet Persian RTL interface in this repository.
- Keep POMP NET additions in the application layer: extended protocol selection and runtime capability reporting, Xray/sing-box orchestration, user and subscription controls, backup/restore, representatives, Telegram integration, and persistent state migration.
- Do not overwrite the POMP NET application with an unreviewed upstream snapshot. Upstream updates must be reviewed against the custom API, persistence format, runtime hooks, and Docker entrypoint before merging.
- Preserve the upstream MIT license and copyright notices. Removing upstream branding from the product UI does not remove legal attribution.

## Deployment boundaries

Railway's web service is not a general-purpose UDP host. Hysteria2/TUIC UDP listeners and direct REALITY exposure require a host/network platform that supports the needed ports. A successful GitHub Actions run is not proof of public-domain connectivity or a successful V2RayNG import.

## Validation

The repository's GitHub Actions workflows are the source of truth for code checks. Public deployment, TLS, firewall, and real client connectivity must be tested separately after a deployable Railway account or a compatible VPS is available.
