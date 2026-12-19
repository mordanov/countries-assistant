# countries-assistant deployment and administration guide

Purpose: This guide explains how an administrator installs, deploys, operates, backs up and recovers countries-assistant.

Prerequisites:

- You have shell access to the server or to a local Docker host.
- You know the secret values from the password manager of the owner.

## Architecture overview

World Countries Assistant Bot

The application runs as one container from one image. The image is built by the CI/CD pipeline and stored in GitHub Container Registry. The image tag is `sha-<full commit id>`.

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
| Reverse proxy | shared `nginx` service | Only for a public web application |

## Installation

Prerequisites:

- You installed Docker and the Compose plugin.
- You have the image tag or the source code.

1. Copy `.env.example` to `.env`.
2. Fill in every required value. See the Environment configuration section.
3. Run `docker compose up -d --build`.
4. Check the health with the commands in the Health checks section.

For the shared server, follow `deploy/web-folders/README.md` instead.

## Environment configuration

`.env.example` lists each variable with a comment. The application reads variables only through its settings module.

| Variable | Purpose |
|---|---|
| `ENVIRONMENT` | `development`, `test` or `production`. |
| `LOG_LEVEL` | Log detail. Default `INFO`. |
| `SECRET_KEY` or `TELEGRAM_BOT_TOKEN` | Required secret. Depends on the application type. |
| `ALLOWED_USER_IDS` | Bot only. Telegram user IDs. An empty value denies everyone. |
| `DATABASE_URL` | Database only. Connection string. |
| `POSTGRES_PASSWORD` | Database only. Password of the application role. |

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

## Nginx integration

Not applicable when the application has no public domain. Bots and internal services skip this section.

For a public application, the shared `nginx` service routes the domain to the container.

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

Required GitHub secrets: `VPS_HOST`, `VPS_USER`, `VPS_PORT`, `VPS_SSH_KEY`, `VPS_KNOWN_HOSTS`, `VPS_WEB_FOLDERS_DIR`.

The script `.github/scripts/deploy-web.sh` starts only the services of this application. It checks health and rolls back on failure.

## Updates

Prerequisites:

- The new image tag exists in the registry.

WARNING: Back up the database before an update that includes a migration.

1. Set the new tag in `.env`, for example `COUNTRIES_ASSISTANT_IMAGE_TAG=sha-<commit>`.
2. Pull the image: `docker compose pull`.
3. Start only this application: `docker compose up -d --no-deps countries-assistant`.
4. Check the health.

The pipeline performs these steps on each push to `main`.

## Health checks

| Application type | Check |
|---|---|
| Web application | `GET /health/live` has no dependencies. `GET /health/ready` checks the database. |
| Bot | The heartbeat file is updated every 30 seconds. |

1. Show the container state: `docker compose ps`.
2. Read the health status: `docker inspect --format '{{.State.Health.Status}}' <container>`.

A container with the status `unhealthy` needs attention. See the Troubleshooting section.

## Logs

The application writes JSON lines to standard output. Docker rotates the files at 10 MB with 3 files.

1. Show recent logs: `docker compose logs --tail 100 countries-assistant`.
2. Follow the logs: `docker compose logs -f countries-assistant`.

Each web request has a `request_id` field. The application hides secrets in logs.

## Monitoring

- Watch the container health status.
- Watch the disk usage of Docker volumes and logs.
- Alert on repeated restarts: `docker inspect --format '{{.RestartCount}}' <container>`.

Assumption: the project has no central monitoring system. Add one when the number of applications grows.

## Backup and restore

Not applicable when the project has no database.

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
3. Restart only this application: `docker compose restart countries-assistant`.
4. If the data has damage, restore the last backup.

## Rollback

Prerequisites:

- The previous image tag is known. The pipeline keeps it in the infrastructure `.env`.

WARNING: A rollback does not reverse database migrations. Check that the old version works with the current schema.

1. Set the previous tag in `.env`.
2. Pull the image: `docker compose pull countries-assistant`.
3. Start it: `docker compose up -d --no-deps countries-assistant`.
4. Check the health.

The deployment script does this automatically when the new version fails its health check.

## Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| Compose stops with `set ... in .env` | A required secret is missing. | Add it to `.env`. |
| The container restarts in a loop | Invalid settings or a weak production secret. | Read the logs. Fix the value. |
| The status is `unhealthy` | The application cannot reach a dependency. | Check the database and the network. |
| The bot does not answer | The user ID is not allowed, or two pollers use one token. | Check `ALLOWED_USER_IDS`. Stop the other poller. |
| A migration failed | The schema does not match. | Read the migration logs. Restore a backup if needed. |

## Topics owned by other documents

- Using the application: see the [user guide](user-guide.md).
- Changing the code, tests and Git rules: see the [contribution guide](contribution-guide.md).
- Terms: see the [glossary](glossary.md).
