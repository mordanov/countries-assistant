# countries-assistant deployment and administration guide

Purpose: This guide explains how an administrator installs, deploys, operates, backs up and recovers countries-assistant.

Prerequisites:

- You have shell access to the server or to a local Docker host.
- You know the secret values from the password manager of the owner.

## Architecture overview

countries-assistant runs as three long-running services and one one-shot service from one image:

- `api`: the FastAPI application (REST API).
- `bot`: the Telegram bot, in polling mode. It processes the uploaded files.
- `migrate`: a one-shot service that applies the database migrations.
- `db`: PostgreSQL (standalone mode only).

The bot calls the existing `archive-backend` service to store the Markdown files and uploads the PDF files to a private bucket of Hetzner Object Storage. The image is built by the CI/CD pipeline and stored in GitHub Container Registry. The image tag is `sha-<full commit id>`.

Two deployment modes exist:

- **Shared server mode.** The infrastructure repository `web-folders` runs the image. The pipeline changes only the image tag of this application.
- **Standalone mode.** The application runs from its own `docker-compose.yml`.

Files for the shared server are in `deploy/web-folders/`.

## System requirements

- Docker Engine 24 or later with the Compose plugin.
- 512 MB of free memory for the application container.
- Outbound HTTPS access to Docker registries and, for a bot, to the Telegram API.

## Dependencies

| Dependency | Version | Required |
|---|---|---|
| Python in the image | 3.12 | Yes, inside the image only |
| PostgreSQL | 18 | Only when the project has a database |
| `archive-backend` | existing service with the Archive Bundle API | Yes, unless `ARCHIVE_ENABLED=false` |
| Hetzner Object Storage | S3-compatible private bucket | Yes |
| Telegram Bot API | outbound HTTPS | Yes, for the bot |
| Reverse proxy | shared `nginx` service | Only to publish the REST API |

## Installation

Prerequisites:

- You installed Docker and the Compose plugin.
- You have the image tag or the source code.

1. Copy `.env.example` to `.env`.
2. Fill in every required value. See the Environment configuration section.
3. Set `ARCHIVE_NETWORK` to the name of the Docker network of `archive-backend`. See the Connecting to the archive section.
4. Run `docker compose up -d --build`.
5. Check the health with the commands in the Health checks section.

For the shared server, follow `deploy/web-folders/README.md` instead.

## Environment configuration

`.env.example` lists each variable with a comment. The application reads variables only through its settings module.

| Variable | Purpose |
|---|---|
| `ENVIRONMENT` | `development`, `test` or `production`. |
| `LOG_LEVEL` | Log detail. Default `INFO`. |
| `SECRET_KEY` | Required secret. In production at least 32 characters. |
| `DATABASE_URL` | Connection string. Compose builds it from `POSTGRES_PASSWORD`. |
| `POSTGRES_PASSWORD` | Password of the application role (standalone mode). |
| `PLANNER_API_KEY` | Secret of the weekly planner. It protects `POST /api/v1/lessons/next`. |
| `TELEGRAM_BOT_TOKEN` | Secret of the bot. Required by the bot. |
| `TELEGRAM_ALLOWED_USER_ID` | The only Telegram user ID the bot answers. Required by the bot. |
| `ARCHIVE_ENABLED` | `true` by default. Set `false` only for local development. |
| `ARCHIVE_BUNDLE_API_URL` | Default `http://archive-backend:8000`. |
| `ARCHIVE_BUNDLE_API_KEY` | Secret for the archive. Required when `ARCHIVE_ENABLED=true`. |
| `ARCHIVE_NETWORK` | Name of the Docker network of `archive-backend` (Compose only). |
| `S3_ENDPOINT_URL`, `S3_REGION`, `S3_BUCKET` | Hetzner Object Storage endpoint, region and private bucket. |
| `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | Secrets for the bucket. |

The application stops at startup with a clear message when a required value is missing.

On the shared server, the infrastructure `.env` adds the prefix `COUNTRIES_ASSISTANT_` to each name.

## Secrets management

WARNING: Never commit a secret. Rotate a leaked secret. Removing it from history is not enough.

- Keep production secrets in the server `.env` file. Set its mode to `0600`.
- Keep pipeline secrets in the GitHub `production` environment.
- Compose refuses to start when a required secret is missing.
- Generate a strong key with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

## Database setup

Not applicable when the project has no `DATABASE_URL` in `.env.example`: the application then stores no persistent data.

When a database exists:

Prerequisites:

- The database server runs and is healthy.

WARNING: The application role must not be a superuser. Never create tables by hand.

1. Create one database and one role for this application. In standalone mode Compose does it on first start.
2. Set the connection variables in `.env`.
3. Run the one-shot migration service: `docker compose run --rm migrate`.
4. Check that the service exits with code 0.

## Docker deployment

Prerequisites:

- The image exists locally or in the registry.

1. Pull the image: `docker compose pull`.
2. Start the application: `docker compose up -d`.
3. List the services: `docker compose ps`.

WARNING: Never run `docker compose down -v` or `docker volume prune`. They delete data.

The container runs as user ID 10001 with a read-only root file system.

## Connecting to the archive

The bot must reach `archive-backend` on port 8000 over the existing Docker network. The name of that network is not fixed. Find it:

1. Run `docker inspect archive-backend --format '{{json .NetworkSettings.Networks}}'`.
2. Copy the network name from the output.
3. Set `ARCHIVE_NETWORK=<name>` in `.env`.
4. Start the stack and test: `docker compose exec bot python -c "import urllib.request; print(urllib.request.urlopen('http://archive-backend:8000/').status)"`. Any HTTP answer, even an error status, proves the route works.

Without an archive, set `ARCHIVE_ENABLED=false` and create an empty network: `docker network create archive`.

The archive replaces the whole folder of a lesson on each upload. The application always sends both files together and retries server errors. A key error (`ARCHIVE_AUTH_FAILED`) or a block (`ARCHIVE_BLOCKED`) is not retried: fix the key or wait.

## Nginx integration

Optional. The bot needs no domain. Use this section only to publish the REST API through the shared `nginx` service. The planner calls `POST /api/v1/lessons/next` with its key. The other API endpoints have no authentication, so do not publish them without further protection.

Prerequisites:

- You can change the infrastructure repository.

1. Copy the three templates from `deploy/web-folders/nginx/templates/` to the infrastructure repository.
2. Add the domain variables to the infrastructure `.env`.
4. Test the configuration with `nginx -t` before each reload.

WARNING: Never ignore the result of `nginx -t`. Never edit the templates of another application.

## SSL configuration

Not applicable when the application has no public domain.

Certificates come from the free ACME certificate authority through the shared certbot service. The site serves HTTP until the certificate exists, then it redirects to HTTPS.

Prerequisites:

- The domain points to the server.
- Ports 80 and 443 are open.

1. Run the certificate script of the infrastructure repository for the new site.
2. Wait for nginx to detect the certificate. The default interval is 300 seconds.
3. Open the domain in a browser and check the lock symbol.

Certificates renew automatically. Check the certbot logs once a month.

## CI/CD

The workflow `.github/workflows/ci-cd.yml` has four jobs: `quality`, `test`, `build` and `deploy`.

- Pull requests run `quality`, `test` and a build that does not push.
- A push to `main` pushes the image and deploys it after the tests pass.
- The `deploy` job uses the `production` environment. It never cancels a running deployment.

The deploy step starts `countries-assistant-migrate`, `countries-assistant` and `countries-assistant-bot`. The workflow runs on pull requests into `main` and on pushes to `main`. A push to another branch starts nothing.

Required GitHub secrets: `VPS_HOST`, `VPS_USER`, `VPS_PORT`, `VPS_SSH_KEY`, `VPS_KNOWN_HOSTS`, `VPS_WEB_FOLDERS_DIR`.

The script `.github/scripts/deploy-web.sh` starts only the services of this application. It checks health and rolls back on failure.

## Updates

Prerequisites:

- The new image tag exists in the registry.

WARNING: Back up the database before an update that includes a migration.

1. Set the new tag in `.env`, for example `COUNTRIES_ASSISTANT_IMAGE_TAG=sha-<commit>`.
2. Pull the image: `docker compose pull`.
3. Start only this application: `docker compose up -d --no-deps api bot`.
4. Check the health.

The pipeline performs these steps on each push to `main`.

## Health checks

| Application type | Check |
|---|---|
| `api` | `GET /health/live` has no dependencies. `GET /health/ready` (also `GET /health`) checks the database. |
| `bot` | The bot updates `/tmp/bot-heartbeat` every 30 seconds. The health check fails when the file is older than 120 seconds. |

1. Show the container state: `docker compose ps`.
2. Read the health status: `docker inspect --format '{{.State.Health.Status}}' <container>`.

A container with the status `unhealthy` needs attention. See the Troubleshooting section.

## Logs

The application writes JSON lines to standard output. Docker rotates the files at 10 MB with 3 files.

1. Show recent logs: `docker compose logs --tail 100 api bot`.
2. Follow the logs: `docker compose logs -f bot`.

Each web request has a `request_id` field. The application hides secrets in logs and never logs file contents.

## Monitoring

- Watch the container health status.
- Watch the disk usage of Docker volumes and logs.
- Alert on repeated restarts: `docker inspect --format '{{.RestartCount}}' <container>`.

Assumption: the project has no central monitoring system. Add one when the number of applications grows.

## Backup and restore

The data is in two places: the database (lessons, document keys, files that wait for processing) and the Object Storage bucket (the PDF files). Back up the database as below. Keep the bucket versioned or copy it with an S3 tool. The Markdown sources are in the archive, which has its own backup.

Prerequisites:

- The database container is running.
- You have free disk space for the dump.

WARNING: A restore replaces the data. Restore into a new database first and check it.

To create a backup:

1. Run `docker compose exec db pg_dump -U <role> -Fc <database> > backup.dump`.
2. Copy the file to a second location.

To restore a backup:

1. Create an empty database.
2. Run `docker compose exec -T db pg_restore -U <role> -d <database> < backup.dump`.
3. Start the application and check the health.

Test the restore at least once. Record the date in the decision log. A scheduled backup job is an open item of the platform.

## Recovery procedures

WARNING: Do not delete volumes while you look for the cause of a failure.

Prerequisites:

- You know the last good image tag.

1. Read the logs of the failed container.
2. Fix the cause, for example a missing secret.
3. Restart only this application: `docker compose restart api bot`.
4. If the data has damage, restore the last backup.

A lesson in the status `FAILED` keeps its Markdown files. The user taps **Process files** in the bot to try again. At startup the bot sets a lesson that a crash left in `PROCESSING` to `FAILED`.

The planner calls `POST /api/v1/lessons/next` once a week. It gets `409 ACTIVE_LESSON_EXISTS` while the user has not completed the previous lesson. This is normal.

## Rollback

Prerequisites:

- The previous image tag is known. The pipeline keeps it in the infrastructure `.env`.

WARNING: A rollback does not reverse database migrations. Check that the old version works with the current schema.

1. Set the previous tag in `.env`.
2. Pull the image: `docker compose pull api bot`.
3. Start it: `docker compose up -d --no-deps api bot`.
4. Check the health.

The deployment script does this automatically when the new version fails its health check.

## Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| Compose stops with `set ... in .env` | A required secret is missing. | Add it to `.env`. |
| The container restarts in a loop | Invalid settings or a weak production secret. | Read the logs. Fix the value. |
| The status is `unhealthy` | The application cannot reach a dependency. | Check the database and the network. |
| The bot does not answer | The user ID is not allowed, or two pollers use one token. | Check `TELEGRAM_ALLOWED_USER_ID`. Stop the other poller. |
| `ARCHIVE_UNAVAILABLE` in the log | The bot cannot reach `archive-backend`. | Check `ARCHIVE_NETWORK` and the archive service. |
| `ARCHIVE_AUTH_FAILED` | The archive key is invalid or disabled. | Set a valid `ARCHIVE_BUNDLE_API_KEY`. |
| `STORAGE_FAILED` | The bucket, the endpoint or the keys are wrong. | Check the `S3_*` values and the bucket name. |
| `PDF_RENDER_FAILED` | The Markdown has no text or no slide. | Send corrected files. |
| A migration failed | The schema does not match. | Read the migration logs. Restore a backup if needed. |

## Topics owned by other documents

- Using the application: see the [user guide](user-guide.md).
- Changing the code, tests and Git rules: see the [contribution guide](contribution-guide.md).
- Terms: see the [glossary](glossary.md).
