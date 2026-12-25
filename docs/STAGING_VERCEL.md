# Staging on Vercel

A copy to try things on, open to anyone who has the address: demo businesses only, no real email, SMS, payments or AI, and every page tells
search engines to stay away. It is not production. (The alternative on your own server is `STAGING_SERVER.md`.)

| What | Where |
| --- | --- |
| Website, owner portal, staff console, API (`/api/...`) | https://gumanext.com (https://gumanext-staging.vercel.app also opens, but the website preview on a private claim link stays blank there) |
| Published owner sites | https://gumanext-staging-sites.vercel.app/sites/`<name>`/ |
| Vercel project | `gumanext-staging`, team `sgfintechllc-4947s-projects` |
| Database and file storage | Neon project `gumanext-staging` (Singapore), bucket `gumanext-sites` |
| Settings, including the staff sign-in | `.env.vercel-staging` in the main folder (Git ignores it) |

Owner sites have their own address on purpose: they are owners' content, and the portal keeps sign-ins in the
browser's storage, so the two must not share an origin.

## Deploy

Vercel is not connected to GitHub, so nothing deploys by itself. From the repository root:

    vercel link --project gumanext-staging --scope sgfintechllc-4947s-projects
    vercel deploy --prod --archive tgz

"prod" is only Vercel's word for the project's main address. `vercel.json` describes the two parts (Next.js, and the
API from `backend/Dockerfile`), and `.vercelignore` what is uploaded.

New database migrations are not run by a deploy. Run them first, from `backend/`, with the settings above loaded:
`python -m alembic upgrade head`.

## What differs from production

- **No worker.** The free plan has no room for a process that always runs. `RUN_JOBS_IN_REQUESTS=true` makes a
  request that changes something run the due jobs before it answers (for at most about 20 seconds). Timed work does
  not happen: reminders, weekly summaries, domain re-checks, unattended outreach.
- **No nginx.** `SERVE_STORED_SITES=true` makes the API serve published sites from storage. Custom domains don't work.
- **Emails and texts are only written to the log.** Open them (claim links, password resets) in Vercel: project
  `gumanext-staging`, Logs, search for `EMAIL to=` or `SMS to=`.
- **Rate limits count per running copy**, because there is no Redis.
- **The first request after a quiet spell is slow**, about 7 seconds, while the API starts. It starts one worker (`WEB_CONCURRENCY=1`);
  the image's default of four took about 16 seconds, longer than the claim page waits.
- Vercel's Hobby plan is for personal, non-commercial use. Move to a paid plan before real customers use it.
