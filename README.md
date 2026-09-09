# Écouter!

Écouter! is a private, local-first French listening workspace for multiple
study collections. It pairs original French transcripts with English meaning
and keeps both sides synchronized with the audio timeline.

## What it does

- Filter Podcast, Dictation, and YouTube collections from the home screen.
- Choose between InnerFrench, 126 beginner dictations, and 102 advanced dictations.
- Browse the complete 199-episode InnerFrench library with original cover artwork.
- Browse all 228 locally downloaded `循序渐进法语听写` lessons by level.
- Browse captioned lessons from Leo French Teacher, Adeline Talks, and Gaspard
  Français without downloading or rehosting video files. Adeline's catalog is
  intentionally limited to videos longer than 10 minutes.
- Search by title or episode number and filter by InnerFrench-style themes.
- Read French and English side by side in aligned paragraphs.
- Click a French word or English phrase to continue playback from that point.
- Follow synchronized highlighting in both languages while the audio plays.
- Control playback, seeking, speed, and adjacent episodes or videos from the player.
- Let the transcript follow playback, or scroll away freely and return to the
  current line when wanted; the YouTube player moves into a compact lower-right
  window while its full-size position is above the viewport.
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
- `public/data/youtube/` — browser-ready YouTube caption timing and translations
- `public/audio/` — local study audio used by the alignment tools
- `data/` — catalog and transcript source data used by the build scripts
- `scripts/` — catalog generation, translation, timing repair, and publishing tools

## How the main flow fits together

1. A source importer writes a small catalog plus one transcript JSON file per
   episode, lesson, or video.
2. Audio-alignment scripts attach real start/end times to every displayed French
   word. Reviewed exception files repair only passages confirmed against audio.
3. `scripts/align_bilingual_library.py` maps every displayed English word to the
   most appropriate French source word without rewriting either language.
4. `app/page.tsx` loads the catalog immediately, fetches only the selected
   transcript, and resolves both columns against the current player time.
5. The audit script checks every published file for missing, backward,
   out-of-range, duplicated, or stale mappings before a release is accepted.

The comments in `app/page.tsx` mark the same stages: catalog normalization,
transcript loading/cache, player communication, active-word selection, and
scroll-follow behavior.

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

Then rebuild speech timing and bilingual word mapping in this order:

```bash
.venv/bin/python scripts/align_dictation_library.py
.venv/bin/python scripts/force_align_dictation_words.py --force
.venv/bin/python scripts/normalize_dictation_timeline.py
.venv/bin/python scripts/force_align_audio_library.py --force
.venv/bin/python scripts/apply_reviewed_dictation_fixes.py
.venv/bin/python scripts/align_bilingual_library.py --scope dictation
.venv/bin/python scripts/audit_alignment_library.py
```

The bulk importer uses the app's downloaded French text and word anchors. The
alignment pass treats those timestamps only as search windows, tightens them
to detected speech in the audio, replaces missing word timings with locally
recognized speech anchors, globally reconciles the displayed transcript with
the audio, and finally rebuilds the English-to-French word map. Keep this order:
the waveform pass intentionally refreshes part of the alignment metadata, and
the global audio and bilingual passes restore the finished publishing state.

## Refreshing the YouTube channel libraries

The library embeds each creator-hosted YouTube video and downloads only public
French caption data. It never stores the video binary. Each channel uses the
same importer and player schema; its public metadata and duration policy live
in the `CHANNELS` configuration near the top of
`scripts/import_youtube_channel.py`. Refresh inventories, caption caches,
translations, and mappings with:

```bash
.venv/bin/python scripts/import_youtube_channel.py --channel leo --refresh --retry-unavailable
.venv/bin/python scripts/import_youtube_channel.py --channel adeline --refresh --retry-unavailable
.venv/bin/python scripts/import_youtube_channel.py --channel gaspard --refresh --retry-unavailable
.venv/bin/python scripts/audit_alignment_library.py
```

The importer is resumable, records videos without usable French captions as
unavailable, publishes the catalog only after processing completes, and
automatically reapplies the durable reviewed corrections in
`scripts/apply_reviewed_youtube_fixes.py`. For an offline integrity rebuild from
the checked-in inventory and cached/generated files, run:

```bash
.venv/bin/python scripts/import_youtube_channel.py \
  --channel leo \
  --offline-catalog data/youtube-catalog-source.json
```

Restart the local development server after an import so its static-file index
includes any newly created transcript files.

`scripts/import_youtube_prototype.py` is the lower-level converter used by the
channel importer and remains useful for inspecting a single caption track.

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

The verified full-library alignment pipeline is:

```bash
.venv/bin/python scripts/clean_transcript_markup.py --apply
.venv/bin/python scripts/repair_translation_anomalies.py --apply --sync-published
.venv/bin/python scripts/force_align_innerfrench_audio.py --force
.venv/bin/python scripts/repair_reviewed_alignment_faults.py
.venv/bin/python scripts/apply_reviewed_innerfrench_timing.py
.venv/bin/python scripts/apply_reviewed_translation_fixes.py
.venv/bin/python scripts/align_bilingual_library.py --scope innerfrench
.venv/bin/python scripts/normalize_empty_segment_boundaries.py
.venv/bin/python scripts/audit_alignment_library.py
```

This removes non-spoken CMS timestamps, repairs clearly corrupted translation
output, applies durable reviewed exceptions, aligns displayed French words
against the original audio, and maps each English word monotonically to the
finished French timeline. The final audit rejects missing cues, changed display
text, backward mappings, out-of-range indices, corrupted tokenizer characters,
and catalog/file drift; its quality warnings identify passages requiring human
audio review rather than silently guessing.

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
any featured YouTube creator.
