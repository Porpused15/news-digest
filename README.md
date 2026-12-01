# news-digest

Every morning: pulls Canadian news RSS feeds, has Gemini pick GTA / Ontario / Canadian
politics and public-interest stories and summarize each in 2-3 sentences, then emails
the digest grouped by outlet.

## Setup

Add these repo secrets (Settings → Secrets and variables → Actions):

| Secret | Value |
|---|---|
| `SMTP_USER` | Sending Gmail address (dedicated account) |
| `SMTP_PASS` | Gmail App Password for that account (needs 2-step verification) |
| `MAIL_TO` | Recipient address(es), comma-separated |

Test with Actions → Daily news digest → Run workflow.

## Gemini backend

- **Gemini Enterprise Agent Platform** (formerly Vertex AI), location `global`. GitHub logs in
  keylessly via Workload Identity Federation (pool `github`, provider `news-digest`, restricted
  to this repo) as service account `news-digest@...` with role `roles/aiplatform.user`.
- The script can also use the Gemini API (AI Studio) with `GEMINI_API_KEY` when
  `GOOGLE_GENAI_USE_ENTERPRISE` isn't `true` (not used by the workflow).
- Models can be overridden with repository **variables** `GEMINI_MODEL` and
  `GEMINI_FALLBACK_MODEL` (defaults on Agent Platform: `gemini-3.8-flash`, fallback `gemini-3.5-flash`).
  The run log says which model answered.

## Settings

All settings live in `config.json` in the separate public repo
[news-digest-config](https://github.com/Porpused15/news-digest-config), which the workflow
checks out at the start of each run. The companion app's token only has access to that repo,
so it can change settings but not this code (which runs with the email and Google secrets).

- `send_hour`: hour of day, Toronto time (0-23). The workflow checks hourly and sends once a day
  at the first run at or after this hour.
- `summary_language`, `lookback_hours`, `email_enabled`, `email_group_by` (`level` (default), `newspaper` or `topic`)
- `feeds`: outlet name -> list of RSS URLs. Feeds that fail are listed in the email footer.

Each run also saves `digests/<date>.json` (kept 90 days) and `digests/index.json`.
A manual run (Actions -> Run workflow, or "Send digest now" in the app) always sends, and counts
as that day's digest.

## Android app

Native Kotlin/Jetpack Compose app in `android/` (Material 3; replaces the DroidScript app in
`app/`, which stays until the new one has proven itself).

- **Reading:** one tab per level (International, Canada, Ontario, GTA), stories in order of
  significance; a filter at the top of each tab narrows it to one topic or one outlet. The date
  under the masthead picks earlier digests; pull down to refresh. Articles open in the phone's
  browser inside the app (Custom Tabs).
- **Morning notification:** WorkManager checks for today's digest from 6:40, then every 30 min
  until noon if it's late; once a day; nothing if the app already showed today's digest. It
  survives reboots. Turn it off per phone in Settings.
- **Settings** (gear on the masthead): delivery options, sources, "Run digest now", and the
  GitHub token. Reading needs no token. To change settings or run the digest, create a
  fine-grained token (GitHub -> Settings -> Developer settings -> Fine-grained tokens) with
  access to **only `news-digest-config`** and permissions **Contents: Read and write** and
  **Actions: Read and write**, and paste it in. Don't give it access to this repo. "Run digest
  now" runs a relay workflow in `news-digest-config`, which starts this repo's digest workflow
  with its own Actions-only token (see that repo's README). The token stays on the phone
  (excluded from backup and device transfer).

Build: `cd android && ./gradlew assembleDebug` (JDK 17+, Android SDK with platform 37.2), or open
`android/` in Android Studio. The APK is `android/app/build/outputs/apk/debug/app-debug.apk`.
Tests: `./gradlew testDebugUnitTest` (logic against real digests and config);
`./gradlew recordRoborazziDebug` renders the screens to `app/build/outputs/roborazzi/`.
