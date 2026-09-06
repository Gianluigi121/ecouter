# Écouter!

Écouter! is a private, local-first French listening workspace built around the
InnerFrench podcast. It pairs the original French transcript with an English
translation and keeps both sides synchronized with the audio timeline.

## What it does

- Browse the complete 199-episode library with original cover artwork.
- Search by title or episode number and filter by InnerFrench-style themes.
- Read French and English side by side in aligned paragraphs.
- Click a French word or English phrase to continue playback from that point.
- Follow synchronized highlighting in both languages while the audio plays.
- Control playback, seeking, and speed from the persistent player.
- Keep listening progress and display preferences locally in the browser.

## Run locally

Requirements:

- Node.js 22.13 or newer
- npm

Install dependencies and start the development server:

```bash
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

Create a production build with:

```bash
npm run build
```

## Project structure

- `app/` — the library, listening studio, player, and visual styling
- `components/ui/` — reusable interface primitives
- `public/covers/` — locally stored original episode artwork
- `public/data/episodes/` — browser-ready transcript and timing data
- `public/audio/` — the locally stored episode 18 audio used for exact alignment
- `data/` — catalog and transcript source data used by the build scripts
- `scripts/` — catalog generation, translation, timing repair, and publishing tools

## Rebuilding translations and alignment

The checked-in app is ready to run without Python or local ML models. The
optional scripts require a Python environment and additional dependencies such
as CTranslate2, Transformers, and faster-whisper.

The local translation model is intentionally excluded from Git because its
binary is larger than GitHub's normal file limit. Translation uses the
`michaelfeil/ct2fast-opus-mt-fr-en` CTranslate2 model, a quantized version of
`Helsinki-NLP/opus-mt-fr-en`. Place it at:

```text
models/opus-mt-fr-en-ct2/
```

The main data tools are:

```bash
python scripts/translate_episodes.py
python scripts/repair_timelines.py
python scripts/publish_episodes.py
```

`scripts/align_episode.py` additionally uses faster-whisper to create
word-level timing cues from audio.

## Content and usage

This repository is intended for personal language study and is kept private.
Podcast audio, transcripts, titles, and cover artwork remain the property of
their respective rights holders, including InnerFrench. Do not publish,
redistribute, or commercially reuse those materials without permission.

This project is an independent learning interface and is not affiliated with
or endorsed by InnerFrench.
