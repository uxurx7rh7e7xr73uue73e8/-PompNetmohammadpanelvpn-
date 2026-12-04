# Upstream base integration

The production Docker build starts from the public MIT-licensed
`technamooz/Panel_Technamooz_VPN` repository at the immutable commit:

`ea66728bc6192579188a1d49993b990f444be2c9`

The Dockerfile checks out that exact revision, keeps its license notice in
`/usr/share/pompnet/UPSTREAM_LICENSE`, then overlays the tracked POMP NET
application files from this repository. The overlay contains the POMP NET
branding and UI, the VLESS UUID validation changes, and the project's
deployment/runtime integrations.

This is a build-time source integration, not a runtime dependency on an
unversioned upstream branch. Updating the upstream base requires changing
`TECHNAMOOZ_BASE_COMMIT` and rerunning CI and the production image build.

The upstream license and copyright notice must remain available in
redistributions. The POMP NET public interface uses its own product identity.
