# Shared VPS integration (web-folders)

Purpose: add this application to the shared `web-folders` infra repository without editing other applications.

Prerequisites:

- Access to the infra repository.
- The application image is published to GHCR by the CI workflow.

## Steps

1. Copy `compose.snippet.yaml` services into the infra `docker-compose.yaml`. Add new services only.
2. Add the variables from the snippet header to the infra `.env.example` and to the VPS `.env`.
4. Copy the three nginx templates from `deploy/web-folders/nginx/templates/` to the infra `nginx/templates/`. Public mode only.
5. Add the variables `COUNTRIES_ASSISTANT_PRIMARY_DOMAIN` and `COUNTRIES_ASSISTANT_SERVER_NAMES` to the nginx service environment in the infra compose file. Public mode only.
6. Open a pull request in the infra repository.

Assumption: the manifest accepts a site without a `domain` block only when the infra scripts allow it. This template always includes the block in public mode.

## Warnings

- Never edit the services, volumes or templates of another application.
- Run `nginx -t` before each reload. Never ignore its result.
- The first certificate is issued with the infra script `issue-certificates.sh`.
