# countries-assistant user guide

Purpose: This guide explains what countries-assistant does and how a user works with it.

Prerequisites:

- Your Telegram user ID is on the allow list of the application.
- You have access to a ChatGPT Project that creates the lesson content.

## Overview

countries-assistant helps a parent prepare lessons about countries for two children, aged 5 and 9. The application chooses a country and creates a lesson. The parent asks a separate ChatGPT Project for two Markdown files and sends them to the Telegram bot. The application stores the files and creates two PDF documents: a presentation and a speaking script. The application does not create content and does not talk to ChatGPT.

The Telegram bot and the REST API are the only interfaces. The application has no web frontend.

## Main features

- Choose the next country automatically, or pick a country.
- Keep one active lesson at a time, with its lesson ID and status.
- Receive `presentation.md` and `speech.md` in Telegram, in either order.
- Create `presentation.pdf` (one slide per page) and `speech.pdf`.
- Send download links that stay valid for 15 minutes.
- Show the history of lessons and open the documents of an earlier lesson.

## Getting started

Prerequisites:

- The administrator started the application and gave you the bot name.

1. Open the bot in Telegram.
2. Send `/start`. The bot shows the command list.
3. Send `/new` to create the first lesson.

## Installation or account setup

Prerequisites:

- Your administrator knows your Telegram user ID.

1. Ask the administrator to set your user ID as the allowed user.
2. Open the bot. The application needs no installation on your device.

The bot ignores every other Telegram user and gives no reply.

## User workflows

### Prepare a lesson

Prerequisites:

- The bot answers your commands.

1. Send `/new`. Tap **Next available country**, or send `/new Spain` to pick a country by name.
2. Copy the country name and the lesson ID from the reply.
3. Ask the ChatGPT Project for the materials of that country. You need two Markdown files named `presentation.md` and `speech.md`.
4. Send both files to the bot as document attachments. The order does not matter.
5. Wait for the confirmation. The bot shows the lesson status `READY` and two download buttons.
6. Tap a button to download a PDF. Tap **Complete lesson** when you finish the lesson.

Rules for the files:

- Use UTF-8 text. Each file is at most 1 MB and is not empty.
- In `presentation.md`, a line with only `---` starts a new slide. Each slide becomes one PDF page.
- Images need an `https` address on a public server, or a `data:` address. Other images are left out.
- The application ignores raw HTML in the files.

WARNING: Completing a lesson removes its country from the choice of `/new`. You cannot reopen a completed lesson.

### Retry a failed lesson

1. Send `/current`. The status is `FAILED`.
2. Tap **Process files** to try again with the stored files, or send corrected files.

## Commands and interface elements

| Command or element | What it does |
|---|---|
| `/start`, `/help` | Show the command list. |
| `/new` | Create a lesson. Without a name it shows two buttons. |
| `/new <name>` | Create a lesson for the country with this Russian or English name. |
| `/current` | Show the current lesson and what it waits for. |
| `/history` | List the lessons, newest first. Tap one to open it. |
| `/countries` | List the countries without a completed lesson. Tap one to create its lesson. |
| Process files | Create the documents again from the stored files. |
| Download PDFs | Send fresh download links. |
| Complete lesson | Finish a lesson in the status `READY`. |

### Lesson statuses

| Status | Meaning |
|---|---|
| `CONTENT_PENDING` | The lesson waits for the Markdown files. |
| `PROCESSING` | The files arrived and the application creates the documents. |
| `READY` | Both PDF documents exist. |
| `COMPLETED` | You finished the lesson. |
| `FAILED` | Processing failed. The stored files are kept. |

## REST API

The API serves the weekly planner and other tools. The interactive reference is at `/docs` (OpenAPI). All paths start with `/api/v1`.

| Method and path | What it does |
|---|---|
| `GET /countries`, `GET /countries/{id}` | List the countries or show one. |
| `POST /lessons` | Create a lesson. Body: `{"country_id": "<uuid>"}`. |
| `POST /lessons/next` | Create a lesson for a random country without a completed lesson. Needs the header `X-API-Key`. |
| `GET /lessons` | List lessons, newest first. Query: `status`, `limit`, `offset`. |
| `GET /lessons/current` | Show the current lesson. |
| `GET /lessons/{id}` | Show one lesson. |
| `POST /lessons/{id}/complete` | Complete a lesson in the status `READY`. |
| `GET /lessons/{id}/artifacts` | List the documents of a lesson. |
| `GET /lessons/{id}/artifacts/{PRESENTATION or SPEECH}/download` | Return `{"url", "expires_in"}` with a presigned link. |

The application returns errors as `{"error": "CODE"}`. Main codes:

| Code | Status | Meaning |
|---|---|---|
| `UNAUTHORIZED` | 401 | The `X-API-Key` header is missing or wrong. |
| `ACTIVE_LESSON_EXISTS` | 409 | A lesson is already active. |
| `INVALID_STATUS_TRANSITION` | 409 | The lesson status does not allow this action. |
| `NOT_FOUND`, `COUNTRY_NOT_FOUND`, `NO_ACTIVE_LESSON`, `ARTIFACT_NOT_FOUND` | 404 | The item does not exist. |

`POST /lessons/next` returns `200` with `{"lesson": null, "reason": "NO_ELIGIBLE_COUNTRY"}` when every country has a completed lesson. It creates nothing then.

Example:

```bash
curl -X POST https://<host>/api/v1/lessons/next -H "X-API-Key: $PLANNER_API_KEY"
```

## Settings

The user has no settings. The administrator sets the allowed user and the keys. See the [deployment and administration guide](deployment-administration-guide.md).

## Common errors

| Message or symptom | Cause | What to do |
|---|---|---|
| No reply from the bot | Your user ID is not allowed, or the bot is stopped. | Ask the administrator. |
| Only Markdown files (.md) are accepted | The file has another extension. | Send `presentation.md` and `speech.md`. |
| Unexpected file name | The name is not `presentation.md` or `speech.md`. | Rename the file. |
| There is no active lesson | No lesson waits for files. | Send `/new`. |
| The Markdown cannot be turned into a PDF | The file has no slide or no text. | Fix the file and send it again. |
| The archive did not answer | The archive service is down. | Tap **Try again** later. |
| Uploading the PDF files failed | The storage is down. | Tap **Try again** later. |

## FAQ

**Can I send the files in separate messages?**
Yes. The bot keeps the first file until the second file arrives, also after a restart.

**Do the links last?**
No. A link works for 15 minutes. Tap **Download PDFs** for a new link.

**Who do I contact for help?**
Contact the administrator.

## Topics owned by other documents

- Installation, configuration and operation: see the [deployment and administration guide](deployment-administration-guide.md).
- Changing the code: see the [contribution guide](contribution-guide.md).
- Terms: see the [glossary](glossary.md).
