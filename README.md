# Écouter!

Écouter! is a private, local-first French listening workspace for multiple
study collections. It pairs original French transcripts with English meaning
and keeps both sides synchronized with the audio timeline.

## What it does

- Switch between the Podcast and YouTube workspaces from the home screen.
- Choose between InnerFrench, 126 beginner dictations, and 102 advanced dictations.
- Browse the complete 199-episode InnerFrench library with original cover artwork.
- Browse all 228 locally downloaded `循序渐进法语听写` lessons by level.
- Study a Léo French Teacher prototype with the original YouTube player above
  synchronized French and English transcript columns.
- Search by title or episode number and filter by InnerFrench-style themes.
- Read French and English side by side in aligned paragraphs.
- Click a French word or English phrase to continue playback from that point.
- Follow synchronized highlighting in both languages while the audio plays.
- Control playback, seeking, and speed from the persistent player.
- Use real browser history, including the Mac two-finger back gesture, to move
  from player to collection to the home screen.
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
- `public/data/episodes/` — browser-ready InnerFrench transcript and timing data
- `public/data/dictation/` — browser-ready progressive dictation timing data
- `public/data/youtube/` — browser-ready caption timing for the YouTube prototype
- `public/audio/` — locally stored audio used for exact alignment
- `data/` — catalog and transcript source data used by the build scripts
- `scripts/` — catalog generation, translation, timing repair, and publishing tools

## Importing the local dictation library

The downloaded dictation media remains on this Mac and is excluded from Git.
To rebuild the local catalog, hard-linked audio files, and timestamp data from
每日法语听力, run:

```bash
node scripts/import_ting_library.mjs
```

Generate the English column entirely offline with the local CTranslate2 model:

```bash
.venv/bin/python scripts/translate_dictation_offline.py
node scripts/import_ting_library.mjs
```

Then re-measure every source timestamp against the real audio waveform:

```bash
.venv/bin/python scripts/align_dictation_library.py
.venv/bin/python scripts/force_align_dictation_words.py
.venv/bin/python scripts/normalize_dictation_timeline.py
```

The bulk importer uses the app's downloaded French text and word anchors. The
alignment pass treats those timestamps only as search windows, tightens them
to detected speech in the audio, replaces missing word timings with locally
recognized speech anchors, and gives the matching English phrase the same
corrected interval.

## Rebuilding the YouTube prototype

The prototype embeds the creator's original hosted video; it does not copy or
download the video file. To refresh its public French caption timing and then
generate the bilingual browser data locally:

```bash
.venv/bin/yt-dlp --skip-download --write-auto-subs --sub-langs fr \
  --sub-format json3 --paths /tmp/leo-youtube \
  --output 'leo-posture.%(ext)s' \
  'https://www.youtube.com/watch?v=CmXH93oiesQ'
.venv/bin/python scripts/import_youtube_prototype.py \
  --captions /tmp/leo-youtube/leo-posture.fr.json3
```

To preserve the existing translation while rebuilding only its monotonic
English-to-French word map, run:

```bash
.venv/bin/python scripts/import_youtube_prototype.py --realign-existing
```

## Rebuilding InnerFrench translations and alignment

The checked-in app is ready to run without Python or local ML models. The
optional scripts require a Python environment and additional dependencies such
as CTranslate2, Transformers, and faster-whisper.

The local translation model is intentionally excluded from Git because its
binary is larger than GitHub's normal file limit. Translation uses the
`michaelfeil/ct2fast-opus-mt-fr-en` CTranslate2 model, a quantized version of
`Helsinki-NLP/opus-mt-fr-en`. Place it at:

```text
models/opus-mt-fr-en/
```

The main data tools are:

```bash
python scripts/translate_episodes.py
python scripts/repair_timelines.py
python scripts/publish_episodes.py
```

The verified full-library alignment pipeline is:

```bash
.venv/bin/python scripts/clean_transcript_markup.py --apply
.venv/bin/python scripts/repair_translation_anomalies.py --apply --sync-published
.venv/bin/python scripts/force_align_innerfrench_audio.py --force
.venv/bin/python scripts/align_bilingual_library.py --scope all
.venv/bin/python scripts/normalize_empty_segment_boundaries.py
.venv/bin/python scripts/import_youtube_prototype.py --realign-existing
.venv/bin/python scripts/audit_alignment_library.py
```

This removes non-spoken CMS timestamps, repairs clearly corrupted translation
output, aligns every French word against the original audio, and finally maps
each published English word monotonically to the finished French timeline. The
last command rejects missing cues, changed display text, backward mappings,
out-of-range indices, and corrupted tokenizer characters.

Semantic word mappings remain stored even when English naturally reorders a
French sentence. For the small number of strongly reordered sentence pairs,
the player uses sentence-proportional display timing so highlighting stays
readable without pretending that an inaccurate one-to-one word match exists.

`scripts/align_episode.py` additionally uses faster-whisper to create
word-level timing cues from audio.

`scripts/import_ting_lesson.py` remains available for one-off lessons exported
as HTML. The complete local library uses `scripts/import_ting_library.mjs`
instead because the downloaded subtitle packages contain finer word anchors.

## Content and usage

This repository is intended for personal language study and is kept private.
Audio, transcripts, titles, and cover artwork remain the property of their
respective rights holders, including InnerFrench, the providers of the
downloaded dictation collection, and the original YouTube creators. Do not
publish, redistribute, or commercially reuse those materials without permission.

This project is an independent learning interface and is not affiliated with
or endorsed by InnerFrench, 每日法语听力, the dictation publisher, YouTube, or
Léo French Teacher.
