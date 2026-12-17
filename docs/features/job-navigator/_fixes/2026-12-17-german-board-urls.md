# Fix Record: 2026-12-17-german-board-urls

## Symptom

Most German job boards returned 0 jobs or HTTP errors. Only 5 of 21
boards worked (32 jobs total). The root causes were wrong URLs,
missing search-term injection, a deprecated API version, and missing
CSS selectors for card extraction.

## Root Cause (gap — no AC covers board URL correctness)

Multiple defects in `backend/scraper/sources/german_boards.py`:

1. **`_playwright_list` did not inject the search term into the URL.**
   The function received `board_url` but never replaced `{term}` or
   `{slug}` placeholders. Every Playwright board used the raw template
   URL.

2. **Arbeitsagentur API v4 was deprecated.** The v6 endpoint uses
   different field names (`ergebnisliste`, `stellenangebotsTitel`,
   `firma`, `stellenlokationen`, `referenznummer`). The empty `wo=""`
   parameter caused a 400 Bad Request.

3. **Card selectors did not match several boards.** JobStairs uses
   `a.js-job-ad-link`, JobsInTown uses `a.job-card-link`. These
   patterns were absent from `_CARD_SELECTORS`.

4. **`<a>` cards lost their own href.** When the card element itself
   is an `<a>` tag, `card.find("a", href=True)` only searches
   descendants and misses the self href.

5. **Kimeta is a Next.js SPA.** Standard card extraction fails. A
   custom handler with slug-based URL and heading extraction was
   necessary.

6. **Karrieresprung uses Tailwind CSS cards.** A custom handler with
   `section.jobs-list a[href*='/jobs/']` selector was necessary.

7. **FinestJobs uses `/stellenanzeige/` links in main content.** A
   custom handler was necessary.

8. **Wrong or missing search URLs for most boards.** Updated all board
   URLs to use correct search endpoints with `{term}` or `{slug}`
   placeholders.

## Pinning Test

No automated unit test pins this fix. The boards depend on live
external websites. Verification was done through the application test
endpoint (`POST /api/searches/{id}/test`) which runs real scrapes.

**Before fix:** 32 jobs from 5 boards.
**After fix:** 110 jobs from 13 boards, 0 errors.

## Spec Patch

No spec patch. This is a **gap** — no acceptance criterion covers the
correctness of board URLs or the number of working boards. Recommend
adding an AC for board health monitoring.

## Working Boards (13)

| Board | Jobs |
|-------|------|
| Arbeitsagentur | 10 |
| StepStone | 10 |
| Xing | 10 |
| Kimeta | 10 |
| Karrieresprung | 10 |
| JobStairs | 10 |
| AktuelleJobs | 10 |
| FinestJobs | 10 |
| Ingenieurcenter | 10 |
| Jobs.de | 10 |
| JobsInTown | 8 |
| Stellenanzeigen | 1 |
| Yourfirm | 1 |

## Non-working Boards (kept in registry, removed from defaults)

- **Kalaydo** — SPA, no job content in HTML
- **Indeed DE** — 403 bot protection
- **BackInJob** — 403 IP block
- **MetaJob, Jobware, Google Careers, 1A-Stellenmarkt, iBusiness** — SPA or no results
- **Hotelcareer** — 0 results for IT queries (niche board)

## Follow-ups

- Add a periodic board health check that flags boards with 0 results.
- Consider a Playwright-based SPA handler with JS wait and DOM
  mutation detection for Kalaydo, MetaJob, and Jobware.
- Run `/sdd:survey` to map the full repository architecture.
