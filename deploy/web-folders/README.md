# Shared VPS integration (web-folders)

Purpose: add this application to the shared `web-folders` infra repository without editing other applications.

Prerequisites:

- Access to the infra repository.
- The application image is published to GHCR by the CI workflow.

## Steps

The procedure owner is `documentation/onboarding.md` in the infra repository. This application has no public domain, so it is a worker: use `workers:` in `sites.yaml`.

1. Copy `compose.snippet.yaml` services into the infra `docker-compose.yaml` services block. Add new services only.
2. Add `COUNTRIES_ASSISTANT_POSTGRES_DB`, `_USER` and `_PASSWORD` to the `environment:` of `recipes-db` and `db-password-sync`. The name and user may have defaults. The password has no default: use `${COUNTRIES_ASSISTANT_POSTGRES_PASSWORD:?...}`.
3. Add this entry under `workers:` in the infra `sites.yaml`:
   ```yaml
   - id: countries-assistant
     db:
       db_var: COUNTRIES_ASSISTANT_POSTGRES_DB
       user_var: COUNTRIES_ASSISTANT_POSTGRES_USER
       password_var: COUNTRIES_ASSISTANT_POSTGRES_PASSWORD
     compose_services: [countries-assistant, countries-assistant-migrate, countries-assistant-bot]
   ```
4. In the infra `.github/workflows/deploy-vps.yml`, add one `VAR="${VAR:-placeholder-...}" \` line for each `${VAR:?}` of the snippet to the step `Validate docker-compose`.
5. Add the variables from the snippet header to the infra `.env.example` and to the VPS `.env`. Do this BEFORE the infra change reaches the VPS: a missing `${VAR:?}` value breaks `docker compose` for all applications.
6. Open a pull request in the infra repository.

Public mode only (REST API through nginx):

7. Copy the three nginx templates from `deploy/web-folders/nginx/templates/` to the infra `nginx/templates/`.
8. Add `COUNTRIES_ASSISTANT_PRIMARY_DOMAIN` and `COUNTRIES_ASSISTANT_SERVER_NAMES` to the nginx service environment in the infra compose file, and add a `domain:` block to the `sites.yaml` entry (move it from `workers:` to `sites:`).

Assumption: the manifest accepts a site without a `domain` block only when the infra scripts allow it. This template always includes the block in public mode.

## Warnings

- Never edit the services, volumes or templates of another application.
- Run `nginx -t` before each reload. Never ignore its result.
- The first certificate is issued with the infra script `issue-certificates.sh`.
