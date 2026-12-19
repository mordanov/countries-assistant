# Claude Code Task: Countries of the World Assistant

## 1. Role and Objective

Act as a senior Python backend engineer and solution architect.

Your task is to design and implement a small, production-ready application called **Countries of the World Assistant**.

The application helps a parent prepare and manage educational materials about countries for two children aged 5 and 9.

The parent uses a separate ChatGPT Project to generate educational content. Your application must NOT generate content using an AI API or automate the ChatGPT interface.

The application has only two user-facing components:
- A REST API.
- A Telegram Bot.

There must be no web frontend.

Prioritize simplicity, maintainability, reliability, and low operational overhead. Do not introduce unnecessary abstractions or infrastructure.

## 2. User Workflow

The expected workflow is:

1. A new lesson is created for a country.
2. The application provides the country name and lesson identifier.
3. The parent opens the ChatGPT Project and requests educational materials for that country.
4. ChatGPT generates two Markdown files:
   - `presentation.md`
   - `speech.md`
5. The parent sends both files to the Telegram Bot.
6. The application validates and stores the Markdown files using the existing Archive Bundle API.
7. The application generates two PDF documents.
8. The PDF documents are uploaded to Hetzner Object Storage.
9. The bot confirms successful processing and provides download links.
10. The parent can view the lesson history and retrieve previously generated materials.

The parent manually controls the workflow. The application must not attempt to interact with ChatGPT.

## 3. Educational Content Context

The educational materials are intended for:
- A 5-year-old child.
- A 9-year-old child.

The parent is the storyteller.

Each country lesson contains:
- One visual presentation.
- One speaking script.

Requirements:
- Language: Russian.
- Speaking duration: approximately 10–15 minutes.
- Presentation: approximately 10–12 slides.
- The speaking script must correspond to the presentation.
- The content should be interesting and understandable for both children.
- Include several questions that the parent can ask the children during the story.
- Do not require children to prepare or deliver presentations.
- Do not include mandatory comparisons with Spain.

The application stores and converts the materials. It does not evaluate their educational quality.

## 4. Technology Stack

Use the following technologies:

| Area | Technology |
|---|---|
| Language | Python 3.13+ |
| Backend | FastAPI |
| Telegram Bot | python-telegram-bot |
| Database | PostgreSQL |
| ORM | SQLAlchemy 2.x |
| Migrations | Alembic |
| Validation | Pydantic v2 |
| Object Storage | Hetzner Object Storage |
| Storage protocol | S3-compatible API |
| Deployment | Docker Compose |
| Configuration | Environment variables |

Use asynchronous interfaces where they provide a clear benefit. Avoid introducing unnecessary complexity.

## 5. Application Architecture

Implement a single modular Python application.

Suggested structure:

```text
countries-assistant/
├── app/
│   ├── api/
│   │   ├── routes/
│   │   └── dependencies.py
│   ├── bot/
│   │   ├── handlers/
│   │   ├── keyboards.py
│   │   └── application.py
│   ├── core/
│   │   ├── config.py
│   │   ├── database.py
│   │   └── logging.py
│   ├── models/
│   ├── schemas/
│   ├── services/
│   │   ├── country_service.py
│   │   ├── lesson_service.py
│   │   ├── archive_service.py
│   │   ├── pdf_service.py
│   │   └── storage_service.py
│   └── main.py
├── migrations/
├── tests/
├── scripts/
├── docs/
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── .env.example
└── README.md
```

This structure is a starting point, not a requirement to create empty modules. Keep the implementation proportional to the actual functionality.

Do not create microservices.

## 6. Database Model

Use PostgreSQL as the application's database.

Implement the following entities.

### 6.1. Country

Fields:
- `id`: UUID, primary key.
- `iso_code`: ISO 3166-1 alpha-2, unique.
- `name_ru`: Russian country name.
- `name_en`: English country name.
- `created_at`.

Populate the database with a complete country catalogue based on ISO 3166-1.

Avoid duplicate country records.

### 6.2. Lesson

Fields:
- `id`: UUID, primary key.
- `country_id`: foreign key to Country.
- `status`: lesson status.
- `created_at`.
- `updated_at`.
- `completed_at`: nullable.
- `archive_folder_id`: nullable, identifier returned by Archive Bundle API.

Suggested statuses:

- `CONTENT_PENDING`: waiting for Markdown files.
- `PROCESSING`: Markdown files received and documents are being generated.
- `READY`: both PDF documents are available.
- `COMPLETED`: the parent has completed the lesson.
- `FAILED`: processing failed.

Use an appropriate database constraint or transaction strategy to prevent duplicate active lessons for the same country.

### 6.3. Lesson Artifact

Fields:
- `id`: UUID, primary key.
- `lesson_id`: foreign key to Lesson.
- `artifact_type`: `PRESENTATION` or `SPEECH`.
- `bucket`.
- `object_key`.
- `filename`.
- `content_type`.
- `size_bytes`.
- `created_at`.

Store the S3 object key, not a permanent public URL.

### 6.4. Markdown Upload Handling

The Telegram Bot receives two separate files.

The application must temporarily store received Markdown content until both required files are available.

The temporary content must survive application restarts. Use PostgreSQL for this purpose.

When both files are received:
1. Validate both files.
2. Send them together to Archive Bundle API.
3. Generate both PDFs.
4. Upload PDFs to S3.
5. Update lesson metadata and status.

Do not mark a lesson as `READY` until all required operations have succeeded.

No artifact version history is required.

## 7. Archive Bundle API Integration

An existing Archive Backend is responsible for storing Markdown source files.

**Do not implement another Markdown file storage system. Do not access the archive database or its S3 storage directly.**

Use the existing API.

### 7.1. Endpoint

```http
PUT http://archive-backend:8000/api/v1/uploads/bundle/{bundle_id}
```

The endpoint is accessible only inside the Docker network.

Authentication:

```http
X-API-Key: <ARCHIVE_BUNDLE_API_KEY>
```

The application must read the key from an environment variable.

### 7.2. Bundle Identifier

Use the lesson UUID as `bundle_id`.

The archive creates or updates a folder named after this UUID.

### 7.3. Request

Send both files in one `multipart/form-data` request.

Field name for each file:

```text
files
```

Required files:

- `presentation.md`
- `speech.md`

Content type:

```text
text/markdown
```

Example:

```bash
curl -X PUT \
  "http://archive-backend:8000/api/v1/uploads/bundle/<LESSON_UUID>" \
  -H "X-API-Key: $ARCHIVE_BUNDLE_API_KEY" \
  -F "files=@presentation.md;type=text/markdown" \
  -F "files=@speech.md;type=text/markdown"
```

### 7.4. Important API Semantics

The API replaces the complete contents of the bundle folder.

- Existing files with matching names are replaced.
- Files absent from the request are moved to the archive trash.
- Repeating the same request is idempotent.
- The API accepts between 1 and 100 files.
- Duplicate filenames are rejected, case-insensitively.
- The API does not provide read, list, or delete operations.
- The operation is not transactional across the archive database and object storage.

The application must always send both required files together.

If a request fails with a server error, retry the same request. Do not assume that a failed request left the archive unchanged.

Handle API errors:
- `401`: invalid or disabled API key.
- `429`: IP temporarily blocked.
- `400`: invalid file set.
- `422`: invalid bundle UUID.
- `5xx`: retryable server-side failure.

Do not retry authentication or validation errors indefinitely.

### 7.5. Configuration

Use environment variables:

```dotenv
ARCHIVE_BUNDLE_API_URL=http://archive-backend:8000
ARCHIVE_BUNDLE_API_KEY=
```

The application must run without the archive service only if archive integration is explicitly disabled for local development. In normal production configuration, missing credentials must result in a clear startup/configuration error.

## 8. PDF Generation

The application must generate two PDF files from Markdown.

Output files:

- `presentation.pdf`
- `speech.pdf`

Requirements:
- Correct Russian Cyrillic rendering.
- Embedded or available fonts supporting Cyrillic.
- Reasonable page layout and margins.
- Support Markdown headings, paragraphs, lists, bold text, links and images.
- Meaningful handling of page breaks.
- Clear error reporting if Markdown cannot be rendered.

For presentations:
- Each slide must be rendered as a separate PDF page.
- Use `---` as the slide separator.
- Preserve slide headings and images.
- Avoid splitting an individual slide across multiple PDF pages where possible.

For speaking scripts:
- Render the document as a readable multi-page text document.
- Preserve headings and lists.

Choose a reliable Markdown-to-PDF approach. Prefer a solution that does not require running a full browser or maintaining a separate frontend.

Document the chosen rendering approach and its limitations.

## 9. Hetzner Object Storage

Upload generated PDFs to Hetzner Object Storage using its S3-compatible API.

Use a private bucket.

Configuration:

```dotenv
S3_ENDPOINT_URL=
S3_REGION=
S3_BUCKET=
S3_ACCESS_KEY_ID=
S3_SECRET_ACCESS_KEY=
```

Use a configurable endpoint and region.

Suggested object keys:

```text
lessons/<lesson_uuid>/presentation.pdf
lessons/<lesson_uuid>/speech.pdf
```

Store the object keys and metadata in PostgreSQL.

Generate presigned download URLs when the user requests a document.

Do not store permanent public URLs.

Handle upload failures and avoid marking a lesson as `READY` if either PDF upload fails.

## 10. REST API

Implement versioned endpoints under `/api/v1`.

At minimum:

### Countries

```http
GET /api/v1/countries
GET /api/v1/countries/{country_id}
```

### Lessons

```http
POST /api/v1/lessons
POST /api/v1/lessons/next
GET /api/v1/lessons
GET /api/v1/lessons/current
GET /api/v1/lessons/{lesson_id}
POST /api/v1/lessons/{lesson_id}/complete
```

`POST /lessons/next` must:
- Select a country that has not been completed.
- Avoid countries with active lessons.
- Create a new lesson.
- Return the lesson ID, country information and status.

This endpoint will be called by an external weekly planner.

If no eligible country is available, return a clear response without creating a lesson.

`POST /lessons` allows manual lesson creation for a selected country.

### Artifacts

```http
GET /api/v1/lessons/{lesson_id}/artifacts
GET /api/v1/lessons/{lesson_id}/artifacts/{artifact_type}/download
```

The download endpoint must return a short-lived presigned URL or redirect to one.

### Health

```http
GET /health
GET /ready
```

Protect operational endpoints as appropriate.

Use a simple API key for the planner-facing endpoint. Do not implement a complex authentication system.

Document the API with FastAPI OpenAPI documentation.

## 11. Telegram Bot

Use `python-telegram-bot`.

The bot is the only user-facing interface.

Restrict access to a configured Telegram user ID.

Configuration:

```dotenv
TELEGRAM_BOT_TOKEN=
TELEGRAM_ALLOWED_USER_ID=
```

### Commands

Implement:

- `/start` — welcome message and help.
- `/new` — create a lesson for a selected country or request the next available country.
- `/current` — show current lesson.
- `/history` — show completed and previous lessons.
- `/countries` — show available countries.
- `/help` — show available commands.

Use inline keyboards for common actions.

### File Upload Workflow

The user sends two Markdown files as Telegram document attachments.

The bot must:
- Accept only `.md` files.
- Identify files by their filenames.
- Recognize `presentation.md` and `speech.md`.
- Associate both files with the current active lesson.
- Accept files in either order.
- Inform the user which file has been received and which one is still missing.
- Reject unexpected filenames with a clear explanation.
- Reject uploads if there is no active lesson.
- Process the bundle only after both required files have been received.

After successful processing, send a confirmation with:
- Country name.
- Lesson status.
- Presentation download link.
- Speaking script download link.

The bot must not expose S3 credentials or archive API credentials.

### Telegram Reliability

Handle:
- Duplicate Telegram updates.
- Interrupted uploads.
- Application restarts.
- File download failures.
- PDF generation failures.
- Storage failures.

Avoid processing the same Telegram document multiple times.

## 12. Planner Integration

The weekly planner is a separate component and is NOT part of this application.

The application must expose:

```http
POST /api/v1/lessons/next
```

The planner will call this endpoint once per week.

The endpoint is responsible for country selection and lesson creation.

The application must not implement an internal scheduler or periodic background job.

## 13. Docker Deployment

Provide a Docker Compose setup.

Required services:
- `api`: FastAPI application.
- `bot`: Telegram Bot process.
- `postgres`: PostgreSQL database.

The API and bot should share application code and database configuration.

The application must be able to communicate with `archive-backend` over the existing Docker network.

Do not create a second archive service.

Document how to connect the application to the existing Docker network. Do not assume that a Docker network name is known in advance; make it configurable or document how to discover it.

Persist PostgreSQL data using a Docker volume.

Include health checks and sensible restart policies.

## 14. Configuration

Provide a complete `.env.example`.

Include at least:

```dotenv
APP_ENV=development
APP_NAME=countries-assistant

DATABASE_URL=

TELEGRAM_BOT_TOKEN=
TELEGRAM_ALLOWED_USER_ID=

ARCHIVE_BUNDLE_API_URL=http://archive-backend:8000
ARCHIVE_BUNDLE_API_KEY=

S3_ENDPOINT_URL=
S3_REGION=
S3_BUCKET=
S3_ACCESS_KEY_ID=
S3_SECRET_ACCESS_KEY=

PLANNER_API_KEY=
```

Never commit real credentials.

Validate required configuration during startup.

## 15. Logging and Error Handling

Use structured application logging.

Log:
- Lesson creation.
- Country selection.
- Telegram document reception.
- Archive API requests and failures.
- PDF generation.
- S3 uploads.
- Lesson status changes.

Never log:
- API keys.
- Telegram bot tokens.
- S3 secrets.
- Full document contents.

Errors must be understandable and actionable.

## 16. Testing

Write tests for the important business logic.

At minimum:

### Unit Tests
- Country selection.
- Duplicate active lesson prevention.
- Lesson status transitions.
- Markdown validation.
- PDF generation.
- S3 object key generation.

### Integration Tests
- PostgreSQL persistence.
- Archive API integration using a mocked HTTP server.
- S3 integration using a mocked S3 client or local test service.
- Telegram file processing.
- Recovery after failed processing.

### API Tests
- Lesson creation.
- Next country selection.
- Lesson history.
- Artifact download URL generation.
- Authentication of planner endpoint.

Do not require real Telegram, archive or Hetzner credentials to run the test suite.

## 17. Development Quality Requirements

- Use type hints.
- Follow PEP 8.
- Use Ruff for linting and formatting.
- Use pytest.
- Use dependency injection where useful.
- Keep business logic out of Telegram handlers and API route functions.
- Avoid unnecessary generic frameworks and abstractions.
- Use database transactions appropriately.
- Make external operations retry-safe where possible.
- Keep dependencies minimal.

## 18. Documentation

Create:

- `README.md` — project overview, setup and operation.
- `.env.example` — all configuration variables.
- `docs/architecture.md` — concise architecture overview.
- `docs/api.md` — API endpoints and examples.
- `docs/deployment.md` — Docker deployment and network configuration.

Do not create excessive documentation.

## 19. Implementation Strategy

Work incrementally.

### Phase 1 — Project Foundation
- Initialize the project.
- Configure dependencies.
- Configure PostgreSQL.
- Implement SQLAlchemy models and Alembic migrations.
- Populate the country catalogue.
- Add health endpoints.

### Phase 2 — Core Functionality
- Implement country selection.
- Implement lesson management.
- Implement lesson statuses.
- Implement REST API.
- Add planner endpoint authentication.

### Phase 3 — File Processing
- Implement Telegram Markdown upload handling.
- Implement temporary upload persistence.
- Integrate Archive Bundle API.
- Implement Markdown validation.
- Implement PDF generation.
- Integrate Hetzner Object Storage.

### Phase 4 — Telegram Bot
- Implement commands.
- Implement inline keyboards.
- Implement file upload workflow.
- Implement document download links.
- Implement lesson history.

### Phase 5 — Quality and Deployment
- Add tests.
- Complete Docker Compose configuration.
- Verify integration with the existing archive network.
- Complete documentation.

After each phase, run relevant tests and quality checks.

Do not proceed by generating a large amount of untested code.

## 20. Definition of Done

The application is complete when:

1. It starts using Docker Compose.
2. PostgreSQL migrations execute successfully.
3. The country catalogue is populated.
4. A lesson can be created through the REST API.
5. The next-country endpoint selects an eligible country.
6. The Telegram Bot can display the current lesson.
7. The user can upload both Markdown files through Telegram.
8. Both files are saved using the existing Archive Bundle API.
9. The application generates presentation and speaking-script PDFs.
10. Both PDFs are uploaded to Hetzner Object Storage.
11. The bot provides working download links.
12. The lesson can be marked as completed.
13. Lesson history is available through Telegram.
14. Automated tests pass.
15. Deployment and configuration are documented.

## 21. Important Instructions

Before implementation:

1. Inspect the repository and existing files.
2. Identify existing conventions and infrastructure.
3. Check whether the project already contains reusable configuration or deployment components.
4. Do not overwrite existing user files without understanding their purpose.
5. If an important requirement is ambiguous, ask a focused question rather than inventing a major architectural decision.

Keep the implementation simple.

Do not add features that are not required by this specification.

The primary goal is a reliable personal assistant, not a general-purpose educational platform.