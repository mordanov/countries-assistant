# Decision log

Record each decision that changes a rule, a tool or the architecture. Do not reverse a recorded decision without asking the owner. A recorded exception to a mandatory platform rule also goes here with its rule ID, scope and review date.

| Date | Decision | Reason |
|---|---|---|
| 2026 | Project countries-assistant is created from the platform template with Python 3.12. | Start from the platform defaults: uv, ruff, mypy strict, pytest, Docker, GitHub Actions. |
| 2026-12-19 | Stay on Python 3.12, keep `app/config.py` and `app/db.py`, keep the three guides in `docs/` and the health paths `/health/*`. | The spec asks for 3.13+, `app/core/` and extra docs. The platform rules win. |
| 2026-12-19 | At most one active lesson (`CONTENT_PENDING`, `PROCESSING`, `READY`) at any time, enforced by the partial unique index `uq_lessons_one_active`. | The bot has one current lesson and files belong to it. |
| 2026-12-19 | The current lesson is the newest lesson unless it is `COMPLETED`, so a `FAILED` lesson stays current until a newer lesson replaces it. | Retrying a failed lesson needs it to be addressable by the bot and the API. |
| 2026-12-19 | A country with a `FAILED` lesson stays eligible for `POST /lessons/next`. Sending the files again retries the failed lesson. | A failure must not remove a country from the rotation. |
| 2026-12-19 | Only `POST /api/v1/lessons/next` needs the planner API key for now. Other `/api/v1` endpoints are open inside the network. | Owner decision. Revisit before the API is exposed through nginx. |
| 2026-12-19 | The country catalogue is seeded by migration `0003` from a generated, committed list (pycountry codes, CLDR names). | The seed must not change when a library is updated. |
| 2026-12-19 | PDFs are rendered with markdown-it-py and WeasyPrint (no browser). Raw HTML is ignored. Only https and data: images from public hosts load. | Reliable Cyrillic output with small code. The image rules limit server-side request forgery. |
| 2026-12-19 | Processing order is: render PDFs, store the bundle in the archive, upload PDFs to S3, then set `READY`. The spec lists the archive first. | Rendering fails most often and has no side effects, so a bad file never reaches the archive. |
| 2026-12-20 | The application no longer uses S3. The two PDF files go to the archive together with the two Markdown files, in one bundle. The bot and the API give the archive folder, not download links. Migration `0005` drops `lesson_artifacts`. | Owner decision: the family archive is the only file store. This replaces the 2026-12-19 decision about uploading PDFs to S3. The Archive Bundle API cannot read files, so the application cannot create download links. |
| 2026-12-19 | `archive_folder_id` is read from a `folder_id` or `id` field of the archive response, and falls back to the bundle id. | The response body of the Archive Bundle API is not specified. Confirm it against the real service. |
| 2026-12-25 | `presentation.pdf` is built by `presentation_service` as a 16:9 slide deck (HTML and CSS layouts, bundled Nunito font). Images are downloaded first by `image_service` (https only, public hosts, size and type limits, re-encoded as JPEG). An image that fails is left out and listed in `missing-images.txt` in the archive bundle. `speech.pdf` is unchanged. | Photographs must be large and visible on a television. Fetching before rendering lets the app check every image and report failures. |
