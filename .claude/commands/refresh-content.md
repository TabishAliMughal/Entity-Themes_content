---
description: Refresh the Entity Themes content library. Dry run unless the user says "publish".
argument-hint: "[publish]"
---

Refresh the content library. Argument: `$ARGUMENTS`. The mode is **dry run** unless the argument is exactly `publish`.

Run only when a person asks. Never create a cron job, scheduled task or CI schedule for this. Nothing paid: no paid API, plan, trial or card. If something would cost money, stop and report. Temp files go to `F:\TrashCache` only.

1. **Preflight.** `git status` is clean. `ffmpeg -version` and `python -c "import PIL"` work. For publish, `THEMES_CONTENT_TOKEN` is set (check that it exists, never print it). The ClaudeTester daemon is reachable for step 2. Stop and report otherwise.
2. **Trend research** (optional). With ClaudeTester, open a few public pages of Pinterest Trends and design sites, slowly. Write a short text brief: palettes, motifs, moods. Never download, save, trace or feed a found image into a generator; never copy an artist's or brand's style by name. No login. On a captcha or block, skip that source.
3. **Generate.** `python tools/refresh.py generate`. To follow the brief, edit `PALETTES` in `tools/generate.py` first. No image service is configured. Other candidates may only be CC0 files (record `source: cc0`, `license: CC0-1.0` and the source URL under `provenance`), in a folder shaped like the generated ones.
4. **Check.** Open and look at every `preview.webp` (and play each video). Delete the folder of anything with a logo, trademark, character, real person, readable text, visible artifact, adult or violent content, or that is close to a known work.
5. **Dry run.** `python tools/refresh.py run --candidates <folder>`. It packages, rotates (10 added, 10 oldest removed, at least 5 per type, sets repaired) and validates on a copy.
6. **Publish** (only in publish mode, and only after the dry run has no errors): `python tools/refresh.py run --candidates <folder> --publish`.
7. **Report** added, removed and rejected items, the catalog version, and the mode. To roll back, revert the publish commit and push.
