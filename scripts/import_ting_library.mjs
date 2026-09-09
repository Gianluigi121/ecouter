#!/usr/bin/env node

/**
 * Import the locally downloaded 循序渐进 lessons into Écouter!.
 *
 * The 每日法语听力 download contains the original audio plus an encrypted
 * subtitle package with sentence and word timestamps. Its bundled native
 * helper can read both without opening or automating the app UI.
 */

import { createRequire } from 'node:module';
import {
  copyFileSync,
  existsSync,
  linkSync,
  mkdirSync,
  readFileSync,
  writeFileSync,
} from 'node:fs';
import { basename, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);

const projectRoot = fileURLToPath(new URL('..', import.meta.url)).replace(/\/$/, '');
const appSupport = join(
  process.env.HOME ?? '',
  'Library/Application Support/ting_fr',
);
const mediaRoot = join(appSupport, 'ting');
const articlesRoot = join(mediaRoot, 'articles');
const audioRoot = join(mediaRoot, 'articles_mp3');
const publicDataRoot = join(projectRoot, 'public/data/dictation/generated');
const publicAudioRoot = join(projectRoot, 'public/audio/dictation');
const cachePath = join(projectRoot, 'data/dictation/english-cache.json');
const catalogPath = join(projectRoot, 'data/dictation-catalog-source.json');
const nativeAddonPath =
  '/Applications/每日法语听力.app/Contents/Resources/app.asar.unpacked/dist/electron/addon.node';

const collections = {
  'dab7ede0-a7f7-4e1c-9c91-cecdcadc4468': 'beginner',
  '0e1df686-881e-4a61-9b39-18b9d1a65a0f': 'advanced',
};

const translate = process.argv.includes('--translate');
const requestedLevel = process.argv.find((argument) => argument.startsWith('--level='))?.split('=')[1];
const limit = Number(
  process.argv.find((argument) => argument.startsWith('--limit='))?.split('=')[1] ?? 0,
);

if (!existsSync(nativeAddonPath)) {
  throw new Error(`每日法语听力 helper not found at ${nativeAddonPath}`);
}
if (!existsSync(join(appSupport, 'store.json'))) {
  throw new Error(`每日法语听力 downloads not found at ${appSupport}`);
}

const addon = require(nativeAddonPath);
// The helper expects the host application to register this callback before
// decrypting subtitle packages.
addon.i(() => '123');

const store = JSON.parse(readFileSync(join(appSupport, 'store.json'), 'utf8'));
const downloaded = store.download.downloaded.filter((item) => collections[item.parent_uuid]);
const translationCache = existsSync(cachePath)
  ? JSON.parse(readFileSync(cachePath, 'utf8'))
  : {};

function seconds(value) {
  if (typeof value === 'number') return value / 1000;
  const match = String(value ?? '').match(/\[?(\d+):(\d+(?:\.\d+)?)\]?/);
  return match ? Number(match[1]) * 60 + Number(match[2]) : 0;
}

function cleanTitle(item, number) {
  const withoutNumber = item.title.replace(/^\s*\d{1,3}\s*/, '').trim();
  return withoutNumber || `Lesson ${number}`;
}

function joinText(parts) {
  return parts.reduce((result, part) => {
    const value = String(part ?? '').trim();
    if (!value) return result;
    if (!result) return value;
    if (/^[,.;:!?…’')\]-]/.test(value) || /[’'-]$/.test(result)) return result + value;
    return `${result} ${value}`;
  }, '');
}

function wordCues(subtitle) {
  const text = subtitle.origintext ?? '';
  const words = [...(subtitle.words ?? [])].sort((a, b) => a.offset - b.offset);
  if (!words.length) {
    const pieces = text.match(/\S+\s*/g) ?? [];
    const start = seconds(subtitle.timestamps?.[0]);
    const end = Math.max(start + 0.1, seconds(subtitle.timestamps?.[1]));
    const weight = pieces.reduce((sum, piece) => sum + Math.max(1, piece.trim().length), 0);
    let elapsed = 0;
    return pieces.map((piece) => {
      const cueStart = start + (elapsed / weight) * (end - start);
      elapsed += Math.max(1, piece.trim().length);
      return {
        word: piece,
        start: cueStart,
        end: start + (elapsed / weight) * (end - start),
        timingSource: 'interpolated',
      };
    });
  }

  return words.map((word, index) => {
    const nextOffset = words[index + 1]?.offset ?? text.length;
    const labelStart = index === 0 ? 0 : word.offset;
    const label = text.slice(labelStart, nextOffset);
    const start = Number(word.start ?? 0) / 1000;
    const boundary = Number(word.next_start ?? 0) / 1000;
    const nextWordStart = Number(words[index + 1]?.start ?? 0) / 1000;
    const sentenceEnd = seconds(subtitle.timestamps?.[1]);
    const naturalDuration = Math.max(0.24, Math.min(1.45, String(label).trim().length / 11));
    const candidates = [start + naturalDuration, boundary, nextWordStart, sentenceEnd]
      .filter((value) => Number.isFinite(value) && value > start);
    const end = candidates.length ? Math.min(...candidates) : start + naturalDuration;
    return {
      word: label || text.slice(word.offset, word.offset + word.length),
      start,
      end,
      timingSource: 'source-word',
    };
  });
}

function subtitleEnglish(subtitle) {
  const unitHeading = String(subtitle.origintext ?? '').match(
    /^Unité\s+(\d+)\s*[-·:]?\s*Dictée\s+(\d+)\s*$/i,
  );
  if (unitHeading) return `Unit ${unitHeading[1]} · Dictation ${unitHeading[2]}`;
  const unitOnly = String(subtitle.origintext ?? '').match(/^Unité\s+(\d+)\s*$/i);
  if (unitOnly) return `Unit ${unitOnly[1]}`;
  const dictationOnly = String(subtitle.origintext ?? '').match(/^Dictée\s+(\d+)\s*$/i);
  if (dictationOnly) return `Dictation ${dictationOnly[1]}`;
  return translationCache[subtitle.origintext] || subtitle.translation || '';
}

function makeSegments(id, subtitles) {
  const paragraphs = new Map();
  for (const subtitle of subtitles) {
    const paragraph = Number(subtitle.paragraph || 1);
    if (!paragraphs.has(paragraph)) paragraphs.set(paragraph, []);
    paragraphs.get(paragraph).push(subtitle);
  }

  return [...paragraphs.entries()].map(([paragraph, lines]) => {
    const frenchLines = lines.map((line) => line.origintext ?? '');
    const englishLines = lines.map(subtitleEnglish);
    const lineWords = lines.map((line, phraseIndex) =>
      wordCues(line).map((word) => ({ ...word, phraseIndex })),
    );
    const phrases = lines.map((line, index) => {
      const start = seconds(line.timestamps?.[0]);
      const finalWordEnd = lineWords[index].at(-1)?.end ?? start;
      return {
        phrase: subtitleEnglish(line),
        start,
        end: Math.max(start + 0.1, seconds(line.timestamps?.[1]), finalWordEnd),
        sourceStart: start,
        sourceEnd: seconds(line.timestamps?.[1]),
      };
    });
    const words = lineWords.flat();
    const start = phrases[0]?.start ?? words[0]?.start ?? 0;
    const end = phrases.at(-1)?.end ?? words.at(-1)?.end ?? start;
    return {
      id: `${id}-p${paragraph}`,
      start,
      end,
      french: joinText(frenchLines),
      english: joinText(englishLines),
      words,
      englishPhrases: phrases,
      sentencePairs: lines.map((line) => ({
        french: line.origintext ?? '',
        english: subtitleEnglish(line),
      })),
      nativeTranslation: joinText(lines.map((line) => line.translation ?? '')),
    };
  }).sort((left, right) => left.start - right.start);
}

function parseTranslation(buffer) {
  const decoded = addon.d(buffer);
  return JSON.parse(String(decoded));
}

function audioFilename(uuid) {
  return String(addon.h(uuid)).replace(/[\\/]/g, '');
}

async function translateBatch(texts) {
  const marked = texts.map((value, index) => `[[[${String(index).padStart(4, '0')}]]]\n${value}`).join('\n');
  const url = new URL('https://translate.googleapis.com/translate_a/single');
  url.searchParams.set('client', 'gtx');
  url.searchParams.set('sl', 'fr');
  url.searchParams.set('tl', 'en');
  url.searchParams.set('dt', 't');
  url.searchParams.set('q', marked);
  const response = await fetch(url, { headers: { 'User-Agent': 'Mozilla/5.0' } });
  if (!response.ok) throw new Error(`Translation request returned ${response.status}`);
  const payload = await response.json();
  const combined = payload[0].map((piece) => piece[0]).join('');
  const markerPattern = /\[\[\[(\d{4})\]\]\]\s*/g;
  const matches = [...combined.matchAll(markerPattern)];
  if (matches.length !== texts.length) {
    throw new Error(`Expected ${texts.length} translated lines, received ${matches.length}`);
  }
  return matches.map((match, index) => {
    const start = match.index + match[0].length;
    const end = matches[index + 1]?.index ?? combined.length;
    return combined.slice(start, end).trim();
  });
}

async function fillEnglishCache(sourceTexts) {
  const missing = [...new Set(sourceTexts)].filter((text) => text && !translationCache[text]);
  if (!translate || !missing.length) return missing.length;

  const batches = [];
  let batch = [];
  let size = 0;
  for (const text of missing) {
    if (batch.length && (batch.length >= 24 || size + text.length > 2600)) {
      batches.push(batch);
      batch = [];
      size = 0;
    }
    batch.push(text);
    size += text.length;
  }
  if (batch.length) batches.push(batch);

  for (let index = 0; index < batches.length; index += 1) {
    const values = await translateBatch(batches[index]);
    batches[index].forEach((text, itemIndex) => {
      translationCache[text] = values[itemIndex];
    });
    mkdirSync(join(projectRoot, 'data/dictation'), { recursive: true });
    writeFileSync(cachePath, `${JSON.stringify(translationCache, null, 2)}\n`);
    process.stderr.write(`Translated batch ${index + 1}/${batches.length}\n`);
    if (index + 1 < batches.length) await new Promise((resolve) => setTimeout(resolve, 160));
  }
  return 0;
}

function hardLinkOrCopy(source, target) {
  if (existsSync(target)) return;
  try {
    linkSync(source, target);
  } catch {
    copyFileSync(source, target);
  }
}

const itemsByLevel = { beginner: [], advanced: [] };
for (const item of downloaded) itemsByLevel[collections[item.parent_uuid]].push(item);

let chosen = ['beginner', 'advanced'].flatMap((level) =>
  itemsByLevel[level].map((item, index) => ({ item, level, number: index + 1 })),
);
if (requestedLevel) chosen = chosen.filter(({ level }) => level === requestedLevel);
if (limit > 0) chosen = chosen.slice(0, limit);

const decodedLessons = [];
for (const record of chosen) {
  const { item } = record;
  const translationPath = join(articlesRoot, `${item.uuid}_.bin`);
  const sourceAudioPath = join(audioRoot, audioFilename(item.uuid));
  if (!existsSync(translationPath)) throw new Error(`Missing subtitles for ${item.title}`);
  if (!existsSync(sourceAudioPath)) throw new Error(`Missing audio for ${item.title}`);
  decodedLessons.push({
    ...record,
    decoded: parseTranslation(readFileSync(translationPath)),
    sourceAudioPath,
  });
}

const sourceTexts = decodedLessons.flatMap(({ decoded }) =>
  (decoded.subtitles ?? []).map((subtitle) => subtitle.origintext ?? '').filter(Boolean),
);
const stillMissing = await fillEnglishCache(sourceTexts);

mkdirSync(publicDataRoot, { recursive: true });
mkdirSync(publicAudioRoot, { recursive: true });

const catalog = [];
for (const { item, level, number, decoded, sourceAudioPath } of decodedLessons) {
  const id = item.uuid;
  const audioName = `${id}${basename(sourceAudioPath).includes('.') ? '' : '.m4a'}`;
  const outputAudioPath = join(publicAudioRoot, audioName);
  hardLinkOrCopy(sourceAudioPath, outputAudioPath);

  const lesson = {
    id,
    number,
    title: cleanTitle(item, number),
    level,
    durationSeconds: Number(item.duration ?? 0) / 1000,
    source: '每日法语听力',
    alignment: {
      method: 'source sentence and word timestamps',
      originalTranslationLanguage: 'zh-Hans',
      englishTranslation: stillMissing === 0
        ? 'translated locally from French'
        : 'fallback to source translation',
    },
    segments: makeSegments(id, decoded.subtitles ?? []),
  };
  const dataPath = join(publicDataRoot, `${id}.json`);
  writeFileSync(dataPath, `${JSON.stringify(lesson)}\n`);
  catalog.push({
    id,
    number,
    title: lesson.title,
    level,
    durationSeconds: lesson.durationSeconds,
    date: item.create_time,
    coverUrl: item.image_url_thumbnail || item.image_url_origin || '',
    audio: `/audio/dictation/${audioName}`,
    dataPath: `/data/dictation/generated/${id}.json`,
  });
}

writeFileSync(
  catalogPath,
  `${JSON.stringify({ generatedAt: new Date().toISOString(), lessons: catalog }, null, 2)}\n`,
);

process.stderr.write(
  `Imported ${catalog.length} lessons (${sourceTexts.length} timed lines, ${stillMissing} English lines missing).\n`,
);
