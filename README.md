# Entity Themes content

Public data for the Entity Themes app, served by GitHub Pages at `data/index.json`. Data only: images, videos, icon zips and JSON. No code is downloaded or run by the app.

Live at https://tabishalimughal.github.io/Entity-Themes_content/data/index.json.

## Publishing
Publishing needs a fine-grained token limited to this repository (Contents: read and write, with an expiry) in the environment variable `THEMES_CONTENT_TOKEN`. Never store it in a file.

## Use
Needs Python 3.12, Pillow and ffmpeg.

```
python -m unittest discover -s tools    # script tests
python tools/refresh.py run             # dry run on a copy of data/
```

`/refresh-content` in Claude Code walks through a full refresh. It is never scheduled.

## Layout
`data/index.json` is the catalog. `data/launchers/*.json`, `data/sets/*.json` and `data/3d/<slug>/scene.json` are merged into it by the scripts. `data/provenance.json` records how each item was made.

## Rights
The images, videos and icon packs are procedural art made for Entity Themes. (c) Entity Corporation, all rights reserved.
