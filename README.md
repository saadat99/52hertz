# 52Hertz — recovered science and philosophy archive

A Persian, right-to-left static restoration of **52hertzz.com**, prepared for
`saadat99/52hertz` on GitHub Pages. It has full-text Persian search, a publication
year filter, a complete article list, and individual pages with Wayback source links.

## Preview

```powershell
python -m http.server 8000 --directory site
```

Open `http://localhost:8000/`. Use an HTTP server: full-text search cannot reliably
load its JSON index when opening `index.html` directly as a local file.

## Publish

The deployable output is **`site/`**. The workflow in `.github/workflows/pages.yml`
uploads only that directory. Recovery downloads and tools are not published.

1. Review the local site and `recovery/report.json`.
2. Add the prepared files to the existing `saadat99/52hertz` repository, preserving
   any unrelated remote work.
3. In the repository's **Settings → Pages**, select **GitHub Actions** as the source.
4. Push the approved changes to `main`, or run **Publish recovered blog** manually.

The expected address is `https://saadat99.github.io/52hertz/`.
The 404 page uses `/52hertz/` as its base path; change that in `tools/build.py` if
the repository name or hosting path changes.

## Recovery and rebuilding

Dependencies: Python 3.11+ and `requirements.txt`. The website itself requires no
server, WordPress installation, JavaScript framework, or remote font service.

```powershell
python -m pip install -r requirements.txt
python -X utf8 tools/recover.py --workers 3
python -X utf8 tools/assets.py --workers 3
python -m pip install --target .tools imageio-ffmpeg==0.6.0
python -X utf8 tools/prepare_audio.py --apply
python -X utf8 tools/dedupe_assets.py
python -X utf8 tools/build.py
python -X utf8 tools/validate.py
node -e "const {normalize}=require('./web/search.js'); if(normalize('كیهان ي') !== 'کیهان ی') process.exit(1)"
```

If direct Wayback access is unavailable, pass `--proxy http://HOST:PORT` to the two
download scripts, using your own configured proxy. No proxy is hardcoded into the tools.
Recovery is resumable: successful raw captures and records are reused. Wait for the
media downloader to finish before applying audio derivatives or deduplicating;
the tools share a manifest. Audio derivatives are 48 kbit/s mono MP3 for a compact
GitHub Pages deployment; full-quality recovered originals remain in
`recovery/original-audio/`, outside the published site. `prepare_audio.py` without
`--apply` can prepare derivatives while downloads continue.

- `recovery/html-captures.json`: saved successful HTML capture index.
- `recovery/queue.json`: candidate pages, capture choices, and stable IDs.
- `recovery/records/`: recovered text, original URL, capture timestamp, errors,
  and source information for each candidate.
- `recovery/raw/`: unmodified downloaded HTML, kept locally and excluded from Git.
- `recovery/media-captures.json`: independent archived-media index used for fallbacks.
- `recovery/image-manifest.json`: media successes, failures, and provenance; despite
  its historical filename it also records audio references.
- `recovery/report.json`: current coverage counts.
- `recovery/validation.json`: generated-link and markup validation results.
- `web/`: source stylesheet and search code.

The first successful capture of identical content may be selected because the CDX
index collapses repeated digests. The recovery cutoff is **March 1, 2026, inclusive**.
Each article's publication date is separate from its archive date.

## Known limits

This is a recovery of available captures, not proof that every original post survives.
The March homepage alone is incomplete. The July 17, 2026 homepage contains unrelated
casino content, so later captures are deliberately excluded from this restoration.

Three recent homepage articles (Oman negotiations, border actors, artificial rain)
and the Studies, Contact, and About pages have no successful capture in the inspected
index. `/enlghmnt` currently fails with a Wayback redirect loop. Missing media are
marked explicitly. Existing post links are rewritten to local pages; unrecovered
internal targets link to Wayback. Comments and interactive WordPress features are
not restored. Dates in the article index are Gregorian.

Texts are attributed to their original authors; this archive does not imply the
author's endorsement or grant a new license to the recovered material.
