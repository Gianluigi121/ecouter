/* eslint-disable next/no-img-element, jsx-a11y/media-has-caption */
'use client';

import {
  ArrowLeft,
  BookOpenText,
  ChevronDown,
  ChevronsLeft,
  ChevronsRight,
  Gauge,
  Languages,
  Pause,
  Play,
  Podcast,
  RotateCcw,
  RotateCw,
  Search,
  Video,
  X,
} from 'lucide-react';
import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Slider } from '@/components/ui/slider';
import { Switch } from '@/components/ui/switch';
import dictationCatalog from '@/data/dictation-catalog-source.json';
import catalog from '@/data/episode-catalog-source.json';
import youtubeCatalog from '@/data/youtube-catalog-source.json';

type View =
  | 'sources'
  | 'library'
  | 'dictation-beginner'
  | 'dictation-advanced'
  | 'youtube-channel'
  | 'youtube'
  | 'studio';

type DictationLevel = 'beginner' | 'advanced';
type SourceFilter = 'all' | 'podcast' | 'dictation' | 'youtube';

type WordCue = {
  word: string;
  start: number;
  end: number;
};

type EnglishPhraseCue = {
  phrase: string;
  start: number;
  end: number;
  sourceTime?: number;
  sourceWordStart?: number;
  sourceWordEnd?: number;
};

type SentencePair = {
  french: string;
  english: string;
};

type Segment = {
  id: string;
  start: number;
  end: number;
  french: string;
  english: string;
  words?: WordCue[];
  englishPhrases?: EnglishPhraseCue[];
  sentencePairs?: SentencePair[];
  speaker?: string;
};

type TranscriptRowModel = {
  segment: Segment;
  words: WordCue[];
  englishPhrases: EnglishPhraseCue[];
};

type YouTubeLesson = {
  video: {
    id: string;
    title: string;
    channel: string;
    durationSeconds: number;
    url: string;
    captionSource: string;
  };
  segments: Segment[];
};

type YouTubeVideo = {
  id: string;
  channelId: string;
  title: string;
  uploadDate: string;
  durationSeconds: number;
  thumbnailUrl: string;
  url: string;
  dataPath: string;
  status: string;
  captionKind: string;
};

type YouTubeChannel = {
  id: string;
  slug: string;
  name: string;
  handle: string;
  url: string;
  description: string;
  category: string;
  coverUrl: string;
  minDurationSeconds: number;
  videos: YouTubeVideo[];
};

type AppHistoryState = {
  ecouter?: boolean;
  view?: View;
  index?: number;
  youtubeVideoId?: string;
  youtubeChannelId?: string;
};

type Episode = {
  id: string;
  source: 'innerfrench' | 'dictation';
  dictationLevel?: DictationLevel;
  number: number;
  title: string;
  duration: string;
  date: string;
  level: string;
  topic: string;
  themes: string[];
  color: string;
  accent: string;
  cover?: string;
  audio?: string;
  dataPath?: string;
  segments?: Segment[];
};

// The JSON catalogs are the source of truth. This file turns their raw records
// into one shared Episode shape so the same library/player UI can handle both
// InnerFrench podcasts and progressive dictations.
const coverColors = ['#dbeafe', '#bfdbfe', '#93c5fd', '#c7d2fe', '#a5b4fc'];

// InnerFrench does not publish our UI categories. These rules derive useful
// filters from episode titles; they do not affect transcript or audio content.
const themeRules: Array<[string, RegExp]> = [
  ['Actualité', /election|president|gilets|covid|confinement|vaccin|retraite|municipal|2020|2024|2025|2026|rentree|actualite/],
  ['Apprentissage', /apprendre|francais|langue|progress|expression|polyglotte|prononciation|erreur|fossilis|grammaire|comprendre/],
  ['Coulisses', /innerfrench|podcast|anniversaire|questions|projets|equipe|coulisses|termine|mes vacances|metal dans la jambe/],
  ['Culture', /cinema|film|musique|rockeur|humour|cuisine|serie|gastronomie|mode|beaute|tatouage|radio|polanski|art de vivre/],
  ['Ecologie', /ecolog|climat|plastique|vegan|avion|decroissance|nucleaire|planete|incend|canicule|energie|train/],
  ['Economie', /revenu|travail|teletravail|bitcoin|heritage|riche|entreprise|uber|restaurant|argent|taxe|retraite|loto/],
  ['France', /france|francais|paris|toulouse|marseille|14 juillet|notre-dame|bac|lycee|ecole/],
  ['Francophonie', /quebec|belge|francophone|haiti|algerie|afrique/],
  ['Féminisme', /femini|femme|genre|sexiste|grossophob|pma|gisele halimi|egalite/],
  ['Histoire', /histoire|napoleon|commune|louise michel|dumas|socrate|revolution|independance|stoicien|notre-dame/],
  ['Littérature', /livre|litterature|dumas|camus|maupassant|horla|petit prince|etranger|sherlock|auteur|dicker/],
  ['Politique', /president|politique|election|gilets|immigration|europeen|republique|vote|woke|retraite|taxe|nucleaire|cannabis|revenu universel/],
  ['Psychologie', /psycholog|cerveau|heureux|bonheur|amour|peur|temps|gouts|attention|dormir|sommeil|inattention|habitude|ennuyer|sante|milgram|complot/],
  ['Sciences & technologies', /robot|transhuman|mars|autonome|science|intelligence artificielle|cerveau|pma|nucleaire|technolog|vaccin/],
  ['Société', /racis|religion|islam|homosex|grossophob|woke|egalite|immigration|societe|amitie|couple|enfant|sante|restaurant|travail|genre/],
  ['Sport', /football|footix|coupe du monde|tour de france|sport/],
  ['Voyage', /voyage|vacances|thailande|perou|etranger|avion|train|expatrie|toulouse|marseille/],
];

function themesForEpisode(title: string) {
  const normalized = title
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
  const matches = themeRules
    .filter(([, pattern]) => pattern.test(normalized))
    .map(([theme]) => theme);
  return matches.length ? matches : ['Société'];
}

function displayDate(value: string) {
  return new Intl.DateTimeFormat('en', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }).format(new Date(`${value}T12:00:00`));
}

const episodes: Episode[] = catalog.episodes.map((episode, index) => {
  const themes = themesForEpisode(episode.title);
  return {
    id: `innerfrench-${episode.number}`,
    source: 'innerfrench',
    number: episode.number,
    title: episode.title,
    duration: `${Math.round(episode.durationSeconds / 60)} min`,
    date: displayDate(episode.date),
    level: 'Intermediate French',
    topic: themes[0],
    themes,
    color: coverColors[index % coverColors.length],
    accent: '#172554',
    cover: episode.localCover || episode.coverUrl,
    audio: episode.number === 18 ? '/audio/episode-18.mp3' : episode.audioUrl,
  };
});

const featuredEpisode = episodes.find((episode) => episode.number === 199) ?? episodes[0];

const dictationEpisodes: Episode[] = dictationCatalog.lessons.map((lesson, index) => ({
  id: lesson.id,
  source: 'dictation',
  dictationLevel: lesson.level as DictationLevel,
  number: lesson.number,
  title: lesson.title,
  duration: `${Math.max(1, Math.round(lesson.durationSeconds / 60))} min`,
  date: displayDate(lesson.date.slice(0, 10)),
  level: lesson.level === 'beginner' ? 'Beginner French' : 'Advanced French',
  topic: 'Dictée',
  themes: ['Dictée'],
  color: coverColors[index % coverColors.length],
  accent: '#172554',
  audio: lesson.audio,
  dataPath: lesson.dataPath,
}));

const dictationFeatured: Record<DictationLevel, Episode> = {
  beginner: dictationEpisodes.find((episode) => episode.dictationLevel === 'beginner')!,
  advanced: {
    ...dictationEpisodes.find((episode) => episode.dictationLevel === 'advanced')!,
    color: '#ffd8d2',
    accent: '#9f2d27',
  },
};
// During development, hot reload can briefly retain the original one-channel
// JSON module while this page has already reloaded. Normalize both catalog
// schemas so a background catalog refresh never takes down the interface.
const rawYouTubeCatalog = youtubeCatalog as unknown as {
  channels?: YouTubeChannel[];
  channel?: Omit<YouTubeChannel, 'slug' | 'category' | 'coverUrl' | 'minDurationSeconds' | 'videos'>;
  videos?: YouTubeVideo[];
};
const youtubeChannels: YouTubeChannel[] = rawYouTubeCatalog.channels ?? (
  rawYouTubeCatalog.channel
    ? [{
        ...rawYouTubeCatalog.channel,
        slug: 'leo',
        category: 'Comprehensible French',
        coverUrl: 'https://i.ytimg.com/vi/iDLP6Hs3FMw/hqdefault.jpg',
        minDurationSeconds: 0,
        videos: rawYouTubeCatalog.videos ?? [],
      }]
    : []
);
const youtubeVideos = youtubeChannels.flatMap((channel) =>
  channel.videos.map((video) => ({ ...video, channelId: channel.id })),
);
const defaultYouTubeChannel = youtubeChannels[0];
const playableYouTubeVideos = youtubeVideos.filter((video) => video.status === 'ready');
const defaultYouTubeVideo = playableYouTubeVideos[0] ?? youtubeVideos[0];

function episodeDisplayTitle(episode: Pick<Episode, 'source' | 'number' | 'title'>) {
  return episode.source === 'dictation'
    ? `${episode.number.toString().padStart(3, '0')} ${episode.title}`
    : `#${episode.number} ${episode.title}`;
}

function formatTime(seconds: number) {
  if (!Number.isFinite(seconds)) return '0:00';
  const minutes = Math.floor(seconds / 60);
  const remainder = Math.floor(seconds % 60)
    .toString()
    .padStart(2, '0');
  return `${minutes}:${remainder}`;
}

function wordTimeline(segment: Segment) {
  if (segment.words?.length) return segment.words;

  // Imported lessons normally contain real word timings. This proportional
  // fallback keeps an older/incomplete lesson usable without inventing a new
  // transcript; longer words simply receive a little more of the paragraph.
  const words = segment.french.split(/\s+/);
  const available = segment.end - segment.start;
  const weights = words.map((word) =>
    Math.max(1.2, word.replace(/[^\p{L}\p{N}]/gu, '').length),
  );
  const totalWeight = weights.reduce((sum, weight) => sum + weight, 0);
  let elapsed = 0;

  return words.map((word, index) => {
    const start = segment.start + (elapsed / totalWeight) * available;
    elapsed += weights[index];
    const end = segment.start + (elapsed / totalWeight) * available;
    return { word, start, end };
  });
}

function sentenceGroups<T>(items: T[], textOf: (item: T) => string) {
  const sentences: T[][] = [];
  let sentence: T[] = [];

  items.forEach((item) => {
    sentence.push(item);
    if (/[.!?](?:["'’”»)\]]+)?$/.test(textOf(item))) {
      sentences.push(sentence);
      sentence = [];
    }
  });

  if (sentence.length) sentences.push(sentence);
  return sentences;
}

function contentWeight(items: string[]) {
  return items.reduce(
    (total, item) => total + item.replace(/[^\p{L}\p{N}]/gu, '').length,
    0,
  );
}

function alignedSentenceUnits(frenchSentences: WordCue[][], englishSentences: string[][]) {
  // Dynamic programming chooses small sentence groups (1–3 on each side) whose
  // relative lengths fit best. This fallback is only used when the data file
  // does not already contain reviewed sentence pairs.
  type AlignmentCell = {
    cost: number;
    previous?: {
      frenchIndex: number;
      englishIndex: number;
      frenchCount: number;
      englishCount: number;
    };
  };

  const frenchWeights = frenchSentences.map((sentence) =>
    contentWeight(sentence.map((cue) => cue.word)),
  );
  const englishWeights = englishSentences.map(contentWeight);
  const frenchTotal = frenchWeights.reduce((sum, weight) => sum + weight, 0);
  const englishTotal = englishWeights.reduce((sum, weight) => sum + weight, 0);
  const languageScale = englishTotal / Math.max(1, frenchTotal);
  const matrix: Array<Array<AlignmentCell | undefined>> = Array.from(
    { length: frenchSentences.length + 1 },
    () => Array(englishSentences.length + 1).fill(undefined),
  );
  matrix[0][0] = { cost: 0 };

  for (let frenchIndex = 0; frenchIndex <= frenchSentences.length; frenchIndex += 1) {
    for (
      let englishIndex = 0;
      englishIndex <= englishSentences.length;
      englishIndex += 1
    ) {
      const current = matrix[frenchIndex][englishIndex];
      if (!current) continue;

      for (
        let frenchCount = 1;
        frenchCount <= Math.min(3, frenchSentences.length - frenchIndex);
        frenchCount += 1
      ) {
        for (
          let englishCount = 1;
          englishCount <= Math.min(3, englishSentences.length - englishIndex);
          englishCount += 1
        ) {
          const frenchWeight = frenchWeights
            .slice(frenchIndex, frenchIndex + frenchCount)
            .reduce((sum, weight) => sum + weight, 0);
          const englishWeight = englishWeights
            .slice(englishIndex, englishIndex + englishCount)
            .reduce((sum, weight) => sum + weight, 0);
          const lengthCost = Math.abs(
            Math.log((englishWeight + 1) / (frenchWeight * languageScale + 1)),
          );
          const mergeCost =
            0.45 * (frenchCount + englishCount - 2) +
            (frenchCount > 1 && englishCount > 1 ? 0.25 : 0);
          const nextFrench = frenchIndex + frenchCount;
          const nextEnglish = englishIndex + englishCount;
          const nextCost = current.cost + lengthCost + mergeCost;

          if (!matrix[nextFrench][nextEnglish] || nextCost < matrix[nextFrench][nextEnglish]!.cost) {
            matrix[nextFrench][nextEnglish] = {
              cost: nextCost,
              previous: { frenchIndex, englishIndex, frenchCount, englishCount },
            };
          }
        }
      }
    }
  }

  const units: Array<{ french: WordCue[]; english: string[] }> = [];
  let frenchCursor = frenchSentences.length;
  let englishCursor = englishSentences.length;

  while (frenchCursor > 0 && englishCursor > 0) {
    const previous = matrix[frenchCursor][englishCursor]?.previous;
    if (!previous) break;
    units.unshift({
      french: frenchSentences
        .slice(previous.frenchIndex, previous.frenchIndex + previous.frenchCount)
        .flat(),
      english: englishSentences
        .slice(previous.englishIndex, previous.englishIndex + previous.englishCount)
        .flat(),
    });
    frenchCursor = previous.frenchIndex;
    englishCursor = previous.englishIndex;
  }

  return units.length
    ? units
    : [{ french: frenchSentences.flat(), english: englishSentences.flat() }];
}

function smoothSevereEnglishRuns(
  segment: Segment,
  phrases: EnglishPhraseCue[],
  sourceWords: WordCue[],
) {
  const pairs = segment.sentencePairs ?? [];
  if (!pairs.length) return phrases;

  const pairFrenchWords = pairs.flatMap((pair) => pair.french.trim().split(/\s+/).filter(Boolean));
  const pairEnglishWords = pairs.flatMap((pair) => pair.english.trim().split(/\s+/).filter(Boolean));
  if (
    pairFrenchWords.length !== sourceWords.length ||
    pairEnglishWords.length !== phrases.length
  ) {
    return phrases;
  }

  const adjusted = phrases.map((phrase) => ({ ...phrase }));
  let sourceOffset = 0;
  let targetOffset = 0;

  pairs.forEach((pair) => {
    const frenchWords = pair.french.trim().split(/\s+/).filter(Boolean);
    const englishWords = pair.english.trim().split(/\s+/).filter(Boolean);
    const pairPhrases = adjusted.slice(targetOffset, targetOffset + englishWords.length);
    let previousSource = -1;
    let currentRun = 0;
    let longestRun = 0;

    pairPhrases.forEach((phrase) => {
      const source = phrase.sourceWordStart ?? -1;
      currentRun = source === previousSource ? currentRun + 1 : 1;
      longestRun = Math.max(longestRun, currentRun);
      previousSource = source;
    });

    // Strongly reordered translations cannot be simultaneously semantic,
    // monotonic, and evenly timed at word level. Keep their semantic mapping
    // in the data, but use honest sentence-proportional timing in the player.
    if (longestRun > 6 && frenchWords.length && englishWords.length) {
      const pairStart = sourceWords[sourceOffset].start;
      const pairEnd = sourceWords[sourceOffset + frenchWords.length - 1].end;
      const weights = englishWords.map((word) =>
        Math.max(1, word.replace(/[^\p{L}\p{N}]/gu, '').length ** 0.72),
      );
      const totalWeight = weights.reduce((sum, weight) => sum + weight, 0);
      let consumed = 0;
      englishWords.forEach((_, index) => {
        const phrase = adjusted[targetOffset + index];
        phrase.start = pairStart + (consumed / totalWeight) * (pairEnd - pairStart);
        consumed += weights[index];
        phrase.end = pairStart + (consumed / totalWeight) * (pairEnd - pairStart);
      });
    }

    sourceOffset += frenchWords.length;
    targetOffset += englishWords.length;
  });

  return adjusted;
}

function englishPhraseTimeline(segment: Segment): EnglishPhraseCue[] {
  // Preferred path: use the semantic English→French word indices produced by
  // scripts/align_bilingual_library.py, then resolve them against the final
  // French audio cues. A French timing repair therefore improves both columns.
  if (segment.englishPhrases?.length) {
    const publishedWords = segment.english.trim().split(/\s+/).filter(Boolean);
    if (publishedWords.length === segment.englishPhrases.length) {
      const phrases = segment.englishPhrases.map((phrase, index) => ({
        ...phrase,
        // Always render the published translation. Some alignment tokenizers
        // represent curly apostrophes as an unknown glyph even though the
        // original English text is intact.
        phrase: publishedWords[index],
      }));
      const sourceWords = wordTimeline(segment);
      if (!sourceWords.length) return phrases;
      if (!phrases.every((phrase) => phrase.sourceWordStart !== undefined)) {
        return phrases;
      }
      const resolved = phrases.map((phrase) => {
        const sourceStart = Math.max(
          0,
          Math.min(sourceWords.length - 1, phrase.sourceWordStart ?? 0),
        );
        const sourceEnd = Math.max(
          sourceStart + 1,
          Math.min(sourceWords.length, phrase.sourceWordEnd ?? sourceStart + 1),
        );
        return {
          ...phrase,
          start: sourceWords[sourceStart].start,
          end: sourceWords[sourceEnd - 1].end,
          sourceTime: sourceWords[sourceStart].start,
        };
      });
      for (let groupStart = 0; groupStart < resolved.length;) {
        let groupEnd = groupStart + 1;
        while (
          groupEnd < resolved.length &&
          resolved[groupEnd].sourceWordStart === resolved[groupStart].sourceWordStart &&
          resolved[groupEnd].sourceWordEnd === resolved[groupStart].sourceWordEnd
        ) {
          groupEnd += 1;
        }
        if (groupEnd - groupStart > 1) {
          const start = resolved[groupStart].start;
          const end = resolved[groupStart].end;
          const weights = resolved.slice(groupStart, groupEnd).map((phrase) =>
            Math.max(1, phrase.phrase.replace(/[^\p{L}\p{N}]/gu, '').length ** 0.72),
          );
          const total = weights.reduce((sum, weight) => sum + weight, 0);
          let consumed = 0;
          for (let index = groupStart; index < groupEnd; index += 1) {
            resolved[index].start = start + (consumed / total) * (end - start);
            consumed += weights[index - groupStart];
            resolved[index].end = start + (consumed / total) * (end - start);
          }
        }
        groupStart = groupEnd;
      }
      return smoothSevereEnglishRuns(segment, resolved, sourceWords);
    }
    // Never render stale tokenizer output when it no longer has a one-to-one
    // relationship with the published translation. The clean proportional
    // fallback below uses the authoritative English words instead.
  }
  const frenchSentences = sentenceGroups(wordTimeline(segment), (cue) => cue.word);
  const englishSentences = sentenceGroups(segment.english.split(/\s+/).filter(Boolean), (word) => word);
  if (!frenchSentences.length || !englishSentences.length) return [];

  const exactPairs = segment.sentencePairs;
  const units = exactPairs?.length === frenchSentences.length
    ? frenchSentences.map((french, index) => ({
        french,
        english: exactPairs[index].english.split(/\s+/).filter(Boolean),
      }))
    : alignedSentenceUnits(frenchSentences, englishSentences);

  return units.flatMap((unit) => {
    const sentenceStart = unit.french[0].start;
    const sentenceEnd = unit.french.at(-1)?.end ?? segment.end;
    const phrases: string[] = [];

    for (let index = 0; index < unit.english.length; ) {
      const remaining = unit.english.length - index;
      const size = remaining <= 4 ? remaining : 3;
      phrases.push(unit.english.slice(index, index + size).join(' '));
      index += size;
    }

    const weights = phrases.map((phrase) =>
      Math.max(1, phrase.replace(/[^\p{L}\p{N}]/gu, '').length),
    );
    const totalWeight = weights.reduce((sum, weight) => sum + weight, 0);
    let elapsed = 0;

    return phrases.map((phrase, phraseIndex) => {
      const start =
        sentenceStart + (elapsed / totalWeight) * (sentenceEnd - sentenceStart);
      elapsed += weights[phraseIndex];
      const end =
        sentenceStart + (elapsed / totalWeight) * (sentenceEnd - sentenceStart);
      return { phrase, start, end };
    });
  });
}

function youtubeEnglishPhraseTimeline(segment: Segment): EnglishPhraseCue[] {
  // YouTube captions occasionally lack semantic source indices. In that case,
  // divide the French row monotonically so every English phrase still advances
  // with playback and never jumps backward.
  const phrases = englishPhraseTimeline(segment);
  const frenchWords = wordTimeline(segment);
  if (!phrases.length || !frenchWords.length) return phrases;

  if (phrases.every((phrase) => phrase.sourceWordStart !== undefined)) {
    return phrases;
  }

  const phraseWeights = phrases.map(
    (phrase) => phrase.phrase.trim().split(/\s+/).filter(Boolean).length || 1,
  );
  const totalWeight = phraseWeights.reduce((sum, weight) => sum + weight, 0);
  let consumedWeight = 0;
  let sourceCursor = 0;

  return phrases.map((phrase, index) => {
    consumedWeight += phraseWeights[index];
    const remainingPhrases = phrases.length - index - 1;
    const idealEnd = Math.round((consumedWeight / totalWeight) * frenchWords.length);
    const exclusiveEnd = index === phrases.length - 1
      ? frenchWords.length
      : Math.min(
          frenchWords.length - remainingPhrases,
          Math.max(sourceCursor + 1, idealEnd),
        );
    const aligned = {
      ...phrase,
      start: frenchWords[sourceCursor].start,
      end: frenchWords[Math.max(sourceCursor, exclusiveEnd - 1)].end,
    };
    sourceCursor = exclusiveEnd;
    return aligned;
  });
}

const YouTubeTranscriptRow = memo(function YouTubeTranscriptRow({
  model,
  active,
  activeFrenchIndex,
  activeEnglishIndex,
  activePlaying,
  activeRef,
  onSeek,
  onToggle,
}: {
  model: TranscriptRowModel;
  active: boolean;
  activeFrenchIndex: number;
  activeEnglishIndex: number;
  activePlaying: boolean;
  activeRef: React.RefObject<HTMLElement | null>;
  onSeek: (time: number) => void;
  onToggle: () => void;
}) {
  const { segment, words, englishPhrases } = model;
  return (
    <article
      className={`youtube-row ${active ? 'is-active' : ''}`}
      ref={active ? activeRef : undefined}
    >
      <button
        className="youtube-time"
        onClick={() => active ? onToggle() : onSeek(segment.start)}
        aria-label={active && activePlaying ? 'Pause playback' : `Play from ${formatTime(segment.start)}`}
      >
        {active && activePlaying ? <Pause /> : <Play />} {formatTime(segment.start)}
      </button>
      <p className="youtube-french" lang="fr">
        {words.map((word, index) => (
          <button
            key={`${segment.id}-fr-${index}`}
            className={active && index === activeFrenchIndex ? 'is-current' : undefined}
            onClick={() => onSeek(word.start)}
          >
            {word.word}
          </button>
        ))}
      </p>
      <p className="youtube-english" lang="en">
        {englishPhrases.map((phrase, index) => (
          <button
            key={`${segment.id}-en-${index}`}
            className={active && index === activeEnglishIndex ? 'is-current' : undefined}
            onClick={() => onSeek(phrase.sourceTime ?? phrase.start)}
          >
            {phrase.phrase}{' '}
          </button>
        ))}
      </p>
    </article>
  );
});

// Rows are memoized because playback time changes many times per second. Only
// the active/previous rows need to rerender instead of the full transcript.
const YouTubeTranscript = memo(function YouTubeTranscript({
  models,
  activeIndex,
  activeFrenchIndex,
  activeEnglishIndex,
  activePlaying,
  activeRef,
  loadStatus,
  onSeek,
  onToggle,
  onRetry,
}: {
  models: TranscriptRowModel[];
  activeIndex: number;
  activeFrenchIndex: number;
  activeEnglishIndex: number;
  activePlaying: boolean;
  activeRef: React.RefObject<HTMLElement | null>;
  loadStatus: 'idle' | 'loading' | 'ready' | 'error';
  onSeek: (time: number) => void;
  onToggle: () => void;
  onRetry: () => void;
}) {
  return (
    <section className="youtube-transcript" aria-label="Synchronized bilingual transcript">
      {models.map((model, index) => (
        <YouTubeTranscriptRow
          key={model.segment.id}
          model={model}
          active={index === activeIndex}
          activeFrenchIndex={index === activeIndex ? activeFrenchIndex : -1}
          activeEnglishIndex={index === activeIndex ? activeEnglishIndex : -1}
          activePlaying={index === activeIndex && activePlaying}
          activeRef={activeRef}
          onSeek={onSeek}
          onToggle={onToggle}
        />
      ))}
      {loadStatus === 'loading' && (
        <div className="youtube-empty">Loading the bilingual transcript…</div>
      )}
      {loadStatus === 'error' && (
        <div className="youtube-empty">
          <p>The synchronized transcript could not be loaded.</p>
          <button type="button" onClick={onRetry}>Try again</button>
        </div>
      )}
    </section>
  );
});

const StudioTranscriptRow = memo(function StudioTranscriptRow({
  model,
  index,
  state,
  activeFrenchIndex,
  activeEnglishIndex,
  activePlaying,
  showEnglish,
  activeRef,
  onSeek,
  onToggleSegment,
}: {
  model: TranscriptRowModel;
  index: number;
  state: 'active' | 'complete' | 'upcoming';
  activeFrenchIndex: number;
  activeEnglishIndex: number;
  activePlaying: boolean;
  showEnglish: boolean;
  activeRef: React.RefObject<HTMLElement | null>;
  onSeek: (time: number, autoplay?: boolean) => void;
  onToggleSegment: (time: number, active: boolean) => void;
}) {
  const { segment, words, englishPhrases } = model;
  const active = state === 'active';
  return (
    <section
      ref={active ? activeRef : undefined}
      className={`lyrics-paragraph lyrics-paragraph--${state}`}
    >
      <div className="lyrics-meta">
        <button
          onClick={() => onToggleSegment(segment.start, active)}
          aria-label={active && activePlaying ? 'Pause playback' : `Play paragraph ${index + 1}`}
        >
          {active && activePlaying ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
        </button>
        <time>{formatTime(segment.start)}</time>
      </div>

      <div className="lyrics-french">
        {segment.speaker && <span className="lyrics-speaker">{segment.speaker}</span>}
        <p lang="fr">
          {words.map((word, wordIndex) => (
            <button
              key={`${segment.id}-word-${wordIndex}`}
              className={`word ${active && wordIndex === activeFrenchIndex ? 'word--active' : ''}`}
              onClick={() => onSeek(word.start, true)}
              title={`Play from ${formatTime(word.start)}`}
            >
              {word.word}
            </button>
          ))}
        </p>
      </div>

      {showEnglish && (
        <div className="lyrics-english" lang="en">
          {englishPhrases.map((phrase, phraseIndex) => (
            <button
              key={`${segment.id}-english-${phraseIndex}`}
              className={`english-phrase ${active && phraseIndex === activeEnglishIndex ? 'english-phrase--active' : ''}`}
              onClick={() => onSeek(phrase.sourceTime ?? phrase.start, true)}
              title={`Play the matching French from ${formatTime(phrase.sourceTime ?? phrase.start)}`}
            >
              {phrase.phrase}
            </button>
          ))}
        </div>
      )}
    </section>
  );
});

const StudioTranscriptFlow = memo(function StudioTranscriptFlow({
  models,
  activeIndex,
  completedThroughIndex,
  activeFrenchIndex,
  activeEnglishIndex,
  activePlaying,
  showEnglish,
  activeRef,
  onSeek,
  onToggleSegment,
}: {
  models: TranscriptRowModel[];
  activeIndex: number;
  completedThroughIndex: number;
  activeFrenchIndex: number;
  activeEnglishIndex: number;
  activePlaying: boolean;
  showEnglish: boolean;
  activeRef: React.RefObject<HTMLElement | null>;
  onSeek: (time: number, autoplay?: boolean) => void;
  onToggleSegment: (time: number, active: boolean) => void;
}) {
  return (
    <div className="lyrics-flow">
      {models.map((model, index) => (
        <StudioTranscriptRow
          key={model.segment.id}
          model={model}
          index={index}
          state={index === activeIndex ? 'active' : index <= completedThroughIndex ? 'complete' : 'upcoming'}
          activeFrenchIndex={index === activeIndex ? activeFrenchIndex : -1}
          activeEnglishIndex={index === activeIndex ? activeEnglishIndex : -1}
          activePlaying={index === activeIndex && activePlaying}
          showEnglish={showEnglish}
          activeRef={activeRef}
          onSeek={onSeek}
          onToggleSegment={onToggleSegment}
        />
      ))}
    </div>
  );
});

const Cover = memo(function Cover({ episode, large = false }: { episode: Episode; large?: boolean }) {
  if (episode.cover) {
    return (
      <div className={`cover-art cover-art--photo ${large ? 'cover-art--large' : ''}`}>
        <img
          src={episode.cover}
          alt={`Original cover for episode ${episode.number}: ${episode.title}`}
          loading={large ? 'eager' : 'lazy'}
        />
      </div>
    );
  }

  return (
    <div
      className={`cover-art ${large ? 'cover-art--large' : ''}`}
      style={
        { '--cover': episode.color, '--cover-ink': episode.accent } as React.CSSProperties
      }
      aria-hidden="true"
    >
      <div className="cover-orbit cover-orbit--one" />
      <div className="cover-orbit cover-orbit--two" />
      <span className="cover-kicker">
        {episode.source === 'dictation' ? 'DICTÉE PROGRESSIVE' : 'UNE HISTOIRE EN FRANÇAIS'}
      </span>
      <strong>{episode.number.toString().padStart(2, '0')}</strong>
      <span className="cover-wave">⌁⌁⌁</span>
    </div>
  );
});

export default function Home() {
  // Media element refs are the bridge between React state and the two real
  // players: a native <audio> element for podcasts/dictations and YouTube's
  // embedded iframe for channel videos.
  const audioRef = useRef<HTMLAudioElement>(null);
  const activeRef = useRef<HTMLElement>(null);
  const youtubePlayerAnchorRef = useRef<HTMLDivElement>(null);
  const youtubeMountRef = useRef<HTMLIFrameElement>(null);
  const youtubeActiveRef = useRef<HTMLElement>(null);
  const youtubeDataCacheRef = useRef(new Map<string, YouTubeLesson>());
  const youtubeDataPromiseRef = useRef(new Map<string, Promise<YouTubeLesson>>());
  // A click may arrive before the YouTube iframe API is ready. Remember the
  // latest intent and replay it as soon as the iframe sends its first update.
  const youtubePendingCommandRef = useRef<{
    videoId: string;
    time?: number;
    playing: boolean;
  } | null>(null);
  const episodeRequestRef = useRef(0);
  const historyIndexRef = useRef(0);
  const [view, setView] = useState<View>('sources');
  const [selectedEpisode, setSelectedEpisode] = useState(featuredEpisode);
  const [query, setQuery] = useState('');
  const [theme, setTheme] = useState('all');
  const [order, setOrder] = useState<'newest' | 'oldest'>('newest');
  const [loadingEpisode, setLoadingEpisode] = useState<string | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [showEnglish, setShowEnglish] = useState(true);
  const [followAlong, setFollowAlong] = useState(true);
  const [notice, setNotice] = useState('');
  const [selectedYouTubeChannelId, setSelectedYouTubeChannelId] = useState(
    defaultYouTubeChannel.id,
  );
  const [selectedYouTubeVideoId, setSelectedYouTubeVideoId] = useState(
    defaultYouTubeVideo.id,
  );
  const [youtubeData, setYoutubeData] = useState<YouTubeLesson | null>(null);
  const [youtubeLoadStatus, setYoutubeLoadStatus] = useState<
    'idle' | 'loading' | 'ready' | 'error'
  >('idle');
  const [youtubeRequestKey, setYoutubeRequestKey] = useState(0);
  const [youtubeTime, setYoutubeTime] = useState(0);
  const [youtubeReady, setYoutubeReady] = useState(false);
  const [youtubePlaying, setYoutubePlaying] = useState(false);
  const [showYoutubeVideo, setShowYoutubeVideo] = useState(true);
  const [youtubeMiniPlayerEnabled, setYoutubeMiniPlayerEnabled] = useState(true);
  const [youtubePlayerPastViewport, setYoutubePlayerPastViewport] = useState(false);
  const [youtubeTranscriptBrowsing, setYoutubeTranscriptBrowsing] = useState(false);
  const [youtubeQuery, setYoutubeQuery] = useState('');
  const [youtubeOrder, setYoutubeOrder] = useState<'newest' | 'oldest'>('newest');
  const [sourceFilter, setSourceFilter] = useState<SourceFilter>('all');

  const selectedYouTubeChannel = useMemo(
    () =>
      youtubeChannels.find((channel) => channel.id === selectedYouTubeChannelId) ??
      defaultYouTubeChannel,
    [selectedYouTubeChannelId],
  );
  const selectedYouTubeChannelVideos = useMemo(
    () => playableYouTubeVideos.filter((video) => video.channelId === selectedYouTubeChannel.id),
    [selectedYouTubeChannel.id],
  );
  const selectedYouTubeVideo = useMemo(
    () =>
      youtubeVideos.find((video) => video.id === selectedYouTubeVideoId) ??
      defaultYouTubeVideo,
    [selectedYouTubeVideoId],
  );
  const selectedYouTubeData = useMemo(
    () => youtubeData?.video.id === selectedYouTubeVideo.id ? youtubeData : null,
    [selectedYouTubeVideo, youtubeData],
  );
  const youtubePlayerMinimized =
    view === 'youtube' &&
    showYoutubeVideo &&
    youtubeMiniPlayerEnabled &&
    youtubePlayerPastViewport;
  const youtubeTranscriptModels = useMemo<TranscriptRowModel[]>(
    () => (selectedYouTubeData?.segments ?? []).map((segment) => ({
      segment,
      words: wordTimeline(segment),
      englishPhrases: youtubeEnglishPhraseTimeline(segment),
    })),
    [selectedYouTubeData],
  );

  // Views stay inside one React page, but are mirrored into browser history so
  // Back, Forward, and the Mac trackpad back gesture behave like normal pages.
  const navigateToView = useCallback((
    nextView: View,
    options?: { youtubeVideoId?: string; youtubeChannelId?: string },
  ) => {
    const nextIndex = historyIndexRef.current + 1;
    const nextState: AppHistoryState = {
      ecouter: true,
      view: nextView,
      index: nextIndex,
    };
    if (nextView === 'youtube' && options?.youtubeVideoId) {
      nextState.youtubeVideoId = options.youtubeVideoId;
    }
    if (
      (nextView === 'youtube-channel' || nextView === 'youtube') &&
      options?.youtubeChannelId
    ) {
      nextState.youtubeChannelId = options.youtubeChannelId;
    }
    window.history.pushState(
      nextState,
      '',
      window.location.href,
    );
    historyIndexRef.current = nextIndex;
    setView(nextView);
  }, []);

  const backToView = useCallback((fallbackView: View) => {
    const state = window.history.state as AppHistoryState | null;
    if (state?.ecouter && Number(state.index) > 0) {
      window.history.back();
      return;
    }
    window.history.replaceState(
      { ecouter: true, view: fallbackView, index: 0 },
      '',
      window.location.href,
    );
    historyIndexRef.current = 0;
    setView(fallbackView);
  }, []);

  useEffect(() => {
    const validViews: View[] = [
      'sources',
      'library',
      'dictation-beginner',
      'dictation-advanced',
      'youtube-channel',
      'youtube',
      'studio',
    ];
    const initial = window.history.state as AppHistoryState | null;
    if (initial?.ecouter && initial.view && validViews.includes(initial.view)) {
      historyIndexRef.current = Number(initial.index) || 0;
      const restoredView = initial.view === 'studio' ? 'sources' : initial.view;
      const restoredVideo = restoredView === 'youtube'
        ? youtubeVideos.find((video) => video.id === initial.youtubeVideoId) ?? defaultYouTubeVideo
        : null;
      const restoredChannel = restoredVideo
        ? youtubeChannels.find((channel) => channel.id === restoredVideo.channelId) ?? defaultYouTubeChannel
        : restoredView === 'youtube-channel'
          ? youtubeChannels.find((channel) => channel.id === initial.youtubeChannelId) ?? defaultYouTubeChannel
          : null;
      if (
        restoredView !== initial.view ||
        (restoredVideo && restoredVideo.id !== initial.youtubeVideoId) ||
        (restoredChannel && restoredChannel.id !== initial.youtubeChannelId)
      ) {
        window.history.replaceState(
          {
            ecouter: true,
            view: restoredView,
            index: historyIndexRef.current,
            ...(restoredVideo ? { youtubeVideoId: restoredVideo.id } : {}),
            ...(restoredChannel ? { youtubeChannelId: restoredChannel.id } : {}),
          },
          '',
          window.location.href,
        );
      }
      queueMicrotask(() => {
        if (restoredChannel) setSelectedYouTubeChannelId(restoredChannel.id);
        if (restoredVideo) {
          const cached = youtubeDataCacheRef.current.get(restoredVideo.id);
          setSelectedYouTubeVideoId(restoredVideo.id);
          setYoutubeData(cached ?? null);
          setYoutubeLoadStatus(cached ? 'ready' : 'loading');
        }
        setView(restoredView);
      });
    } else {
      window.history.replaceState(
        { ecouter: true, view: 'sources', index: 0 },
        '',
        window.location.href,
      );
    }

    const handlePopState = (event: PopStateEvent) => {
      const state = event.state as AppHistoryState | null;
      if (!state?.ecouter || !state.view || !validViews.includes(state.view)) return;
      historyIndexRef.current = Number(state.index) || 0;
      youtubePendingCommandRef.current = null;
      if (state.view === 'youtube') {
        const restoredVideo = youtubeVideos.find(
          (video) => video.id === state.youtubeVideoId,
        ) ?? defaultYouTubeVideo;
        setSelectedYouTubeChannelId(restoredVideo.channelId);
        const cached = youtubeDataCacheRef.current.get(restoredVideo.id);
        setSelectedYouTubeVideoId(restoredVideo.id);
        setYoutubeData(cached ?? null);
        setYoutubeLoadStatus(cached ? 'ready' : 'loading');
        setYoutubeTime(0);
        setYoutubeReady(false);
        setYoutubePlaying(false);
        setYoutubeTranscriptBrowsing(false);
        if (state.youtubeVideoId !== restoredVideo.id) {
          window.history.replaceState(
            {
              ...state,
              youtubeVideoId: restoredVideo.id,
              youtubeChannelId: restoredVideo.channelId,
            },
            '',
            window.location.href,
          );
        }
      } else if (state.view === 'youtube-channel') {
        const restoredChannel = youtubeChannels.find(
          (channel) => channel.id === state.youtubeChannelId,
        ) ?? defaultYouTubeChannel;
        setSelectedYouTubeChannelId(restoredChannel.id);
        setYoutubeQuery('');
        if (state.youtubeChannelId !== restoredChannel.id) {
          window.history.replaceState(
            { ...state, youtubeChannelId: restoredChannel.id },
            '',
            window.location.href,
          );
        }
      }
      setView(state.view);
      window.scrollTo({ top: 0 });
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  useEffect(() => {
    if (view !== 'studio') audioRef.current?.pause();
  }, [view]);

  const loadYouTubeLesson = useCallback((video: YouTubeVideo) => {
    // Cache completed requests and share in-flight requests. Hover-prefetching
    // and opening a card can therefore never download the same transcript twice.
    const cached = youtubeDataCacheRef.current.get(video.id);
    if (cached) return Promise.resolve(cached);

    const pending = youtubeDataPromiseRef.current.get(video.id);
    if (pending) return pending;

    const request = fetch(video.dataPath)
      .then((response) => {
        if (!response.ok) throw new Error(`Video data returned ${response.status}`);
        return response.json() as Promise<YouTubeLesson>;
      })
      .then((data) => {
        if (data.video?.id !== video.id || !Array.isArray(data.segments)) {
          throw new Error('The video transcript does not match its catalog entry.');
        }
        youtubeDataCacheRef.current.set(video.id, data);
        return data;
      })
      .finally(() => {
        youtubeDataPromiseRef.current.delete(video.id);
      });

    youtubeDataPromiseRef.current.set(video.id, request);
    return request;
  }, []);

  useEffect(() => {
    if (view !== 'youtube') return;
    let cancelled = false;
    const cached = youtubeDataCacheRef.current.get(selectedYouTubeVideo.id);
    setYoutubeData(cached ?? null);
    setYoutubeLoadStatus(cached ? 'ready' : 'loading');
    setNotice('');

    void loadYouTubeLesson(selectedYouTubeVideo)
      .then((data) => {
        if (!cancelled) {
          setYoutubeData(data);
          setYoutubeLoadStatus('ready');
        }
      })
      .catch(() => {
        if (!cancelled) {
          setYoutubeLoadStatus('error');
          setNotice('The YouTube transcript could not be opened.');
        }
      });
    return () => {
      cancelled = true;
    };
  }, [loadYouTubeLesson, selectedYouTubeVideo, view, youtubeRequestKey]);

  const retryYouTubeTranscript = useCallback(() => {
    youtubeDataCacheRef.current.delete(selectedYouTubeVideo.id);
    youtubeDataPromiseRef.current.delete(selectedYouTubeVideo.id);
    setYoutubeRequestKey((value) => value + 1);
  }, [selectedYouTubeVideo.id]);

  const sendYouTubeMessage = useCallback((message: Record<string, unknown>) => {
    // YouTube's iframe is cross-origin, so playback is controlled through the
    // documented postMessage API rather than by touching the iframe's DOM.
    youtubeMountRef.current?.contentWindow?.postMessage(
      JSON.stringify({ ...message, id: 'ecouter-youtube-player' }),
      'https://www.youtube.com',
    );
  }, []);

  const connectYouTubePlayer = useCallback(() => {
    sendYouTubeMessage({ event: 'listening', channel: 'ecouter' });
  }, [sendYouTubeMessage]);

  useEffect(() => {
    if (view !== 'youtube') return;

    // The iframe reports currentTime and playerState. Those two values drive
    // the play/pause icon, French word underline, and English word underline.
    let clock: number | null = null;
    let connectionTimeout: number | null = null;
    const stopConnecting = () => {
      if (clock !== null) window.clearInterval(clock);
      if (connectionTimeout !== null) window.clearTimeout(connectionTimeout);
      clock = null;
      connectionTimeout = null;
    };

    const handlePlayerMessage = (event: MessageEvent) => {
      if (event.source !== youtubeMountRef.current?.contentWindow) return;
      if (!['https://www.youtube.com', 'https://www.youtube-nocookie.com'].includes(event.origin)) return;

      let payload: unknown = event.data;
      if (typeof payload === 'string') {
        try {
          payload = JSON.parse(payload);
        } catch {
          return;
        }
      }
      if (!payload || typeof payload !== 'object') return;

      const info = (payload as {
        info?: { currentTime?: unknown; playerState?: unknown };
      }).info;
      if (!info) return;
      const hasPlayerUpdate =
        (typeof info.currentTime === 'number' && Number.isFinite(info.currentTime)) ||
        typeof info.playerState === 'number';
      if (typeof info.currentTime === 'number' && Number.isFinite(info.currentTime)) {
        const nextTime = info.currentTime;
        setYoutubeTime((previous) =>
          Math.abs(previous - nextTime) < 0.03 ? previous : nextTime,
        );
      }
      if (typeof info.playerState === 'number') {
        setYoutubePlaying(info.playerState === 1);
      }
      if (hasPlayerUpdate) {
        stopConnecting();
        setYoutubeReady(true);
        const pending = youtubePendingCommandRef.current?.videoId === selectedYouTubeVideoId
          ? youtubePendingCommandRef.current
          : null;
        youtubePendingCommandRef.current = null;
        if (pending) {
          if (pending.time !== undefined) {
            sendYouTubeMessage({
              event: 'command',
              func: 'seekTo',
              args: [pending.time, true],
            });
          }
          sendYouTubeMessage({
            event: 'command',
            func: pending.playing ? 'playVideo' : 'pauseVideo',
            args: [],
          });
        }
      }
    };

    window.addEventListener('message', handlePlayerMessage);
    connectYouTubePlayer();
    clock = window.setInterval(connectYouTubePlayer, 250);
    connectionTimeout = window.setTimeout(stopConnecting, 15_000);

    return () => {
      stopConnecting();
      window.removeEventListener('message', handlePlayerMessage);
      youtubePendingCommandRef.current = null;
      setYoutubeReady(false);
    };
  }, [connectYouTubePlayer, selectedYouTubeVideoId, sendYouTubeMessage, view]);

  const youtubeActiveIndex = useMemo(() => {
    // First choose the active paragraph, then choose one word on each side.
    // Keeping these calculations separate avoids changing paragraph font weight
    // on every word and prevents the visually "jumping" transcript.
    const matched = youtubeTranscriptModels.findIndex(({ segment }) =>
      youtubeTime >= segment.start && youtubeTime < segment.end,
    );
    if (matched >= 0) return matched;
    return youtubeTime < (youtubeTranscriptModels[0]?.segment.start ?? 0) ? 0 : -1;
  }, [youtubeTime, youtubeTranscriptModels]);
  const youtubeActiveModel = youtubeActiveIndex >= 0
    ? youtubeTranscriptModels[youtubeActiveIndex]
    : undefined;
  const youtubeActiveSegment = youtubeActiveModel?.segment;
  const youtubeActiveFrenchIndex = useMemo(
    () => youtubeActiveModel?.words.findIndex(
      (word) => youtubeTime >= word.start && youtubeTime < word.end,
    ) ?? -1,
    [youtubeActiveModel, youtubeTime],
  );
  const youtubeActiveEnglishIndex = useMemo(
    () => youtubeActiveModel?.englishPhrases.findIndex(
      (phrase) => youtubeTime >= phrase.start && youtubeTime < phrase.end,
    ) ?? -1,
    [youtubeActiveModel, youtubeTime],
  );
  const youtubeHasStarted = youtubePlaying || youtubeTime > 0;

  useEffect(() => {
    const activeRow = youtubeActiveRef.current;
    if (
      view !== 'youtube' ||
      !youtubeActiveSegment ||
      !activeRow ||
      !youtubeHasStarted ||
      youtubeTranscriptBrowsing
    ) return;

    // Auto-follow is normal document scrolling, not a sticky/floating player.
    // The video naturally leaves the viewport when the learner reads ahead.
    const frame = window.requestAnimationFrame(() => {
      const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      activeRow.scrollIntoView({
        behavior: reduceMotion ? 'auto' : 'smooth',
        block: 'center',
      });
    });

    return () => window.cancelAnimationFrame(frame);
  }, [view, youtubeActiveSegment, youtubeHasStarted, youtubeTranscriptBrowsing]);

  useEffect(() => {
    if (view !== 'youtube') return;
    // Any deliberate scrolling means "I am reading ahead." Pause auto-follow
    // until the learner uses the Back to current line control.
    const pauseAutomaticFollowing = () => setYoutubeTranscriptBrowsing(true);
    const pauseForScrollKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (
        target?.isContentEditable ||
        ['INPUT', 'TEXTAREA', 'SELECT'].includes(target?.tagName ?? '')
      ) return;
      if (['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End'].includes(event.key)) {
        pauseAutomaticFollowing();
      }
    };
    window.addEventListener('wheel', pauseAutomaticFollowing, { passive: true });
    window.addEventListener('touchstart', pauseAutomaticFollowing, { passive: true });
    window.addEventListener('keydown', pauseForScrollKey);
    return () => {
      window.removeEventListener('wheel', pauseAutomaticFollowing);
      window.removeEventListener('touchstart', pauseAutomaticFollowing);
      window.removeEventListener('keydown', pauseForScrollKey);
    };
  }, [view]);

  useEffect(() => {
    const anchor = youtubePlayerAnchorRef.current;
    if (view !== 'youtube' || !showYoutubeVideo || !anchor) {
      setYoutubePlayerPastViewport(false);
      return;
    }

    // Keep the same iframe alive while its original slot scrolls away. This
    // preserves playback position and turns it into a small corner player only
    // after the learner has moved below the full-size video.
    const observer = new IntersectionObserver(([entry]) => {
      const hasScrolledBelowPlayer = entry.boundingClientRect.bottom < 0;
      setYoutubePlayerPastViewport(!entry.isIntersecting && hasScrolledBelowPlayer);
    }, { threshold: 0.01 });

    observer.observe(anchor);
    return () => observer.disconnect();
  }, [selectedYouTubeVideo.id, showYoutubeVideo, view]);

  const seekYouTube = useCallback((time: number) => {
    setYoutubeTranscriptBrowsing(false);
    setYoutubeTime(time);
    if (!youtubeReady) {
      youtubePendingCommandRef.current = {
        videoId: selectedYouTubeVideoId,
        time,
        playing: true,
      };
      setYoutubePlaying(true);
      return;
    }
    sendYouTubeMessage({ event: 'command', func: 'seekTo', args: [time, true] });
    sendYouTubeMessage({ event: 'command', func: 'playVideo', args: [] });
    setYoutubePlaying(true);
  }, [selectedYouTubeVideoId, sendYouTubeMessage, youtubeReady]);

  const toggleYouTubePlayback = useCallback(() => {
    if (!youtubeReady) {
      const pending = youtubePendingCommandRef.current?.videoId === selectedYouTubeVideoId
        ? youtubePendingCommandRef.current
        : null;
      const nextPlaying = !(pending?.playing ?? youtubePlaying);
      youtubePendingCommandRef.current = {
        videoId: selectedYouTubeVideoId,
        time: pending?.time,
        playing: nextPlaying,
      };
      setYoutubePlaying(nextPlaying);
      return;
    }
    const nextPlaying = !youtubePlaying;
    sendYouTubeMessage({
      event: 'command',
      func: nextPlaying ? 'playVideo' : 'pauseVideo',
      args: [],
    });
    setYoutubePlaying(nextPlaying);
  }, [selectedYouTubeVideoId, sendYouTubeMessage, youtubePlaying, youtubeReady]);

  useEffect(() => {
    if (view !== 'youtube') return;

    const handlePlaybackShortcut = (event: KeyboardEvent) => {
      if (event.code !== 'Space' || event.repeat) return;
      const target = event.target as HTMLElement | null;
      const playbackSurface = target?.closest(
        '.youtube-audio-player button, .youtube-transcript button',
      );
      if (
        target?.isContentEditable ||
        ['INPUT', 'TEXTAREA', 'SELECT', 'A'].includes(target?.tagName ?? '') ||
        (target?.tagName === 'BUTTON' && !playbackSurface)
      ) return;
      event.preventDefault();
      toggleYouTubePlayback();
    };

    window.addEventListener('keydown', handlePlaybackShortcut);
    return () => window.removeEventListener('keydown', handlePlaybackShortcut);
  }, [toggleYouTubePlayback, view]);

  const filteredYouTubeVideos = useMemo(() => {
    const normalized = youtubeQuery.trim().toLocaleLowerCase('fr');
    const matches = selectedYouTubeChannelVideos.filter((video) =>
      !normalized ||
      `${video.title} ${video.uploadDate}`.toLocaleLowerCase('fr').includes(normalized),
    );
    return youtubeOrder === 'newest' ? matches : [...matches].reverse();
  }, [selectedYouTubeChannelVideos, youtubeOrder, youtubeQuery]);

  const prepareYouTubeVideo = useCallback((video: YouTubeVideo) => {
    // All entry paths—thumbnail click, previous, and next—reset the same state
    // here, which prevents one video's time/readiness leaking into another.
    if (video.status !== 'ready') {
      setNotice('This video does not currently provide a usable French transcript.');
      return false;
    }
    setSelectedYouTubeChannelId(video.channelId);
    setSelectedYouTubeVideoId(video.id);
    const cached = youtubeDataCacheRef.current.get(video.id);
    setYoutubeData(cached ?? null);
    setYoutubeLoadStatus(cached ? 'ready' : 'loading');
    setYoutubeTime(0);
    setYoutubeReady(false);
    setYoutubePlaying(false);
    setYoutubeTranscriptBrowsing(false);
    youtubePendingCommandRef.current = null;
    setNotice('');
    return true;
  }, []);

  const openYouTubeVideo = useCallback((video: YouTubeVideo) => {
    if (!prepareYouTubeVideo(video)) return;
    navigateToView('youtube', {
      youtubeVideoId: video.id,
      youtubeChannelId: video.channelId,
    });
    window.scrollTo({ top: 0 });
  }, [navigateToView, prepareYouTubeVideo]);

  const switchYouTubeVideo = useCallback((video: YouTubeVideo) => {
    if (!prepareYouTubeVideo(video)) return;
    const currentState = window.history.state as AppHistoryState | null;
    window.history.replaceState(
      {
        ...currentState,
        ecouter: true,
        view: 'youtube',
        index: historyIndexRef.current,
        youtubeVideoId: video.id,
        youtubeChannelId: video.channelId,
      },
      '',
      window.location.href,
    );
    window.scrollTo({ top: 0 });
  }, [prepareYouTubeVideo]);

  const prefetchYouTubeVideo = useCallback((video: YouTubeVideo) => {
    if (video.status !== 'ready') return;
    void loadYouTubeLesson(video).catch(() => {
      // A foreground retry still runs when the learner opens the video.
    });
  }, [loadYouTubeLesson]);

  const playableSelectedYouTubeVideos = selectedYouTubeChannelVideos.filter(
    (video) => video.status === 'ready',
  );
  const selectedYouTubeVideoIndex = playableSelectedYouTubeVideos.findIndex(
    (video) => video.id === selectedYouTubeVideo.id,
  );
  const previousYouTubeVideo = selectedYouTubeVideoIndex >= 0
    ? playableSelectedYouTubeVideos[selectedYouTubeVideoIndex + 1]
    : undefined;
  const nextYouTubeVideo = selectedYouTubeVideoIndex > 0
    ? playableSelectedYouTubeVideos[selectedYouTubeVideoIndex - 1]
    : undefined;

  useEffect(() => {
    if (view !== 'youtube') return;
    if (previousYouTubeVideo) prefetchYouTubeVideo(previousYouTubeVideo);
    if (nextYouTubeVideo) prefetchYouTubeVideo(nextYouTubeVideo);
  }, [nextYouTubeVideo, prefetchYouTubeVideo, previousYouTubeVideo, view]);

  const filteredEpisodes = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    const matches = episodes.filter(
      (episode) =>
        (theme === 'all' || episode.themes.includes(theme)) &&
        (!normalized ||
          `${episode.number} ${episode.title}`.toLowerCase().includes(normalized)),
    );
    return order === 'newest' ? matches : [...matches].reverse();
  }, [query, order, theme]);

  const activeDictationLevel: DictationLevel =
    view === 'dictation-advanced' ? 'advanced' : 'beginner';
  const filteredDictationEpisodes = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    const matches = dictationEpisodes.filter(
      (episode) =>
        episode.dictationLevel === activeDictationLevel &&
        (!normalized ||
          `${episode.number} ${episode.title}`.toLowerCase().includes(normalized)),
    );
    return order === 'oldest' ? matches : [...matches].reverse();
  }, [activeDictationLevel, order, query]);

  const groupedDictationEpisodes = useMemo(() => {
    const groups = new Map<number, Episode[]>();
    filteredDictationEpisodes.forEach((episode) => {
      const unit = Number(episode.title.match(/Unité\s+(\d+)/i)?.[1] ?? 0);
      const existing = groups.get(unit) ?? [];
      existing.push(episode);
      groups.set(unit, existing);
    });

    return [...groups.entries()]
      .sort(([first], [second]) => order === 'oldest' ? first - second : second - first)
      .map(([unit, unitEpisodes]) => ({
        unit,
        episodes: [...unitEpisodes].sort((first, second) => {
          const firstDictation = Number(first.title.match(/Dictée\s+(\d+)/i)?.[1] ?? first.number);
          const secondDictation = Number(second.title.match(/Dictée\s+(\d+)/i)?.[1] ?? second.number);
          return order === 'oldest'
            ? firstDictation - secondDictation
            : secondDictation - firstDictation;
        }),
      }));
  }, [filteredDictationEpisodes, order]);

  const studioTranscriptModels = useMemo<TranscriptRowModel[]>(
    () => (selectedEpisode.segments ?? []).map((segment) => ({
      segment,
      words: wordTimeline(segment),
      englishPhrases: englishPhraseTimeline(segment),
    })),
    [selectedEpisode.segments],
  );
  const activeSegmentIndex = useMemo(() => {
    const matched = studioTranscriptModels.findIndex(({ segment }) =>
      currentTime >= segment.start && currentTime < segment.end,
    );
    if (matched >= 0) return matched;
    return currentTime < (studioTranscriptModels[0]?.segment.start ?? 0) ? 0 : -1;
  }, [currentTime, studioTranscriptModels]);
  const activeSegmentModel = activeSegmentIndex >= 0
    ? studioTranscriptModels[activeSegmentIndex]
    : undefined;
  const activeSegment = activeSegmentModel?.segment;
  const activeFrenchIndex = useMemo(
    () => activeSegmentModel?.words.findIndex(
      (word) => currentTime >= word.start && currentTime < word.end,
    ) ?? -1,
    [activeSegmentModel, currentTime],
  );
  const activeEnglishIndex = useMemo(
    () => activeSegmentModel?.englishPhrases.findIndex(
      (phrase) => currentTime >= phrase.start && currentTime < phrase.end,
    ) ?? -1,
    [activeSegmentModel, currentTime],
  );
  const completedThroughIndex = useMemo(() => {
    for (let index = studioTranscriptModels.length - 1; index >= 0; index -= 1) {
      if (currentTime >= studioTranscriptModels[index].segment.end) return index;
    }
    return -1;
  }, [currentTime, studioTranscriptModels]);

  const seek = useCallback((time: number, autoplay = false) => {
    const audio = audioRef.current;
    if (!audio) return;
    const next = Math.max(0, Math.min(time, audio.duration || time));
    audio.currentTime = next;
    setCurrentTime(next);
    if (autoplay) void audio.play();
  }, []);

  const toggleSegmentPlayback = useCallback((time: number, active: boolean) => {
    const audio = audioRef.current;
    if (active && audio && !audio.paused) {
      audio.pause();
      return;
    }
    seek(time, true);
  }, [seek]);

  const togglePlayback = useCallback(async () => {
    const audio = audioRef.current;
    if (!audio) return;
    if (audio.paused) {
      try {
        await audio.play();
      } catch {
        setNotice('The audio could not start. Please try once more.');
      }
    } else {
      audio.pause();
    }
  }, []);

  useEffect(() => {
    const savedEnglish = window.localStorage.getItem('clair-english');
    const savedFollow = window.localStorage.getItem('clair-follow');
    let cancelled = false;
    queueMicrotask(() => {
      if (cancelled) return;
      if (savedEnglish !== null) setShowEnglish(savedEnglish === 'true');
      if (savedFollow !== null) setFollowAlong(savedFollow === 'true');
    });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    window.localStorage.setItem('clair-english', String(showEnglish));
    window.localStorage.setItem('clair-follow', String(followAlong));
  }, [showEnglish, followAlong]);

  useEffect(() => {
    if (followAlong && activeSegment && activeRef.current) {
      activeRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }, [activeSegment, followAlong]);

  useEffect(() => {
    if (!playing) return;

    let frame = 0;
    let lastSample = 0;
    const syncClock = (timestamp: number) => {
      if (timestamp - lastSample >= 32) {
        const audio = audioRef.current;
        if (audio) {
          setCurrentTime((previous) =>
            Math.abs(previous - audio.currentTime) < 0.015
              ? previous
              : audio.currentTime,
          );
        }
        lastSample = timestamp;
      }
      frame = window.requestAnimationFrame(syncClock);
    };

    frame = window.requestAnimationFrame(syncClock);
    return () => window.cancelAnimationFrame(frame);
  }, [playing]);

  useEffect(() => {
    if (view !== 'studio') return;
    const handleKeys = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (
        target?.isContentEditable ||
        ['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON', 'A'].includes(target?.tagName ?? '')
      ) return;
      if (event.code === 'Space') {
        event.preventDefault();
        void togglePlayback();
      }
      const playbackTime = audioRef.current?.currentTime ?? 0;
      if (event.code === 'ArrowLeft') seek(playbackTime - 5);
      if (event.code === 'ArrowRight') seek(playbackTime + 5);
    };
    window.addEventListener('keydown', handleKeys);
    return () => window.removeEventListener('keydown', handleKeys);
  }, [seek, togglePlayback, view]);

  const openEpisode = async (episode: Episode) => {
    const requestId = ++episodeRequestRef.current;
    const episodeKey = episode.id;
    setLoadingEpisode(episodeKey);
    setNotice('');
    try {
      const response = await fetch(
        episode.dataPath ?? `/data/episodes/episode-${episode.number}.json`,
      );
      if (!response.ok) throw new Error(`Episode data returned ${response.status}`);
      const data = (await response.json()) as { segments: Segment[] };
      if (requestId !== episodeRequestRef.current) return;
      setSelectedEpisode({ ...episode, segments: data.segments });
      if (view !== 'studio') navigateToView('studio');
      setCurrentTime(0);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch {
      if (requestId !== episodeRequestRef.current) return;
      setNotice(`${episodeDisplayTitle(episode)} is still being prepared. Please try again shortly.`);
    } finally {
      if (requestId === episodeRequestRef.current) setLoadingEpisode(null);
    }
  };

  if (view === 'sources') {
    return (
      <main className="source-page">
        <section className="source-shell" aria-labelledby="source-title">
          <header className="source-masthead">
            <span className="brand-wordmark">Écouter<em aria-hidden="true">!</em></span>
          </header>
          <div className="source-intro">
            <h1 id="source-title">What would you like to practise?</h1>
            <p>Train your ear with a session that matches your level.</p>
          </div>
          <nav className="source-filters" aria-label="Filter learning material">
            {(['all', 'podcast', 'dictation', 'youtube'] as SourceFilter[]).map((filter) => (
              <button
                type="button"
                key={filter}
                className={sourceFilter === filter ? 'is-active' : ''}
                onClick={() => setSourceFilter(filter)}
                aria-pressed={sourceFilter === filter}
              >
                {filter === 'podcast' && <Podcast />}
                {filter === 'dictation' && <BookOpenText />}
                {filter === 'youtube' && <Video />}
                {filter === 'all'
                  ? 'All'
                  : filter === 'podcast'
                    ? 'Podcast'
                    : filter === 'dictation'
                      ? 'Dictation'
                      : 'YouTube videos'}
              </button>
            ))}
          </nav>

          <div className={`source-grid source-grid--${sourceFilter}`}>
            {(sourceFilter === 'all' || sourceFilter === 'podcast') && (
              <button className="source-card source-card--featured" onClick={() => { setQuery(''); navigateToView('library'); }}>
                <Cover episode={featuredEpisode} />
                <span className="source-card__copy">
                  <small>Podcast · Intermediate</small>
                  <strong>InnerFrench</strong>
                </span>
              </button>
            )}
            {(sourceFilter === 'all' || sourceFilter === 'dictation') && (
              <button className="source-card source-card--beginner" onClick={() => { setQuery(''); setOrder('oldest'); navigateToView('dictation-beginner'); }}>
                <Cover episode={dictationFeatured.beginner} />
                <span className="source-card__copy">
                  <small>Dictation · Beginner</small>
                  <strong lang="zh-Hans">循序渐进 · Beginner</strong>
                </span>
              </button>
            )}
            {(sourceFilter === 'all' || sourceFilter === 'dictation') && (
              <button className="source-card source-card--advanced" onClick={() => { setQuery(''); setOrder('oldest'); navigateToView('dictation-advanced'); }}>
                <Cover episode={dictationFeatured.advanced} />
                <span className="source-card__copy">
                  <small>Dictation · Advanced</small>
                  <strong lang="zh-Hans">循序渐进 · Advanced</strong>
                </span>
              </button>
            )}
          </div>

          {(sourceFilter === 'all' || sourceFilter === 'youtube') && (
            <section aria-labelledby="source-youtube-title">
              <h2 className="sr-only" id="source-youtube-title">YouTube channels</h2>
              <div className="source-channel-grid">
                {youtubeChannels.map((channel) => (
                  <button
                    type="button"
                    className="source-channel-card"
                    key={channel.id}
                    aria-label={`Browse videos from ${channel.name}`}
                    onClick={() => {
                      setSelectedYouTubeChannelId(channel.id);
                      setYoutubeQuery('');
                      setYoutubeOrder('newest');
                      navigateToView('youtube-channel', { youtubeChannelId: channel.id });
                    }}
                  >
                    <img src={channel.coverUrl} alt="" loading="eager" />
                    <span className="source-channel-card__copy">
                      <small>{channel.category}</small>
                      <strong>{channel.name}</strong>
                    </span>
                  </button>
                ))}
              </div>
            </section>
          )}
        </section>
      </main>
    );
  }

  if (view === 'youtube-channel') {
    return (
      <main className="youtube-channel-page">
        <div className="youtube-channel-shell">
        <header className="youtube-channel-masthead">
          <button className="brand" onClick={() => backToView('sources')} aria-label="Back to all sources">
            <span className="brand-wordmark">Écouter<em aria-hidden="true">!</em></span>
          </button>
          <button className="source-back" onClick={() => backToView('sources')}>
            <ArrowLeft /> All channels
          </button>
        </header>
        <section className="youtube-channel-videos" aria-labelledby="videos-title">
          <div className="youtube-channel-videos__heading">
            <div>
              <span className="section-label">{selectedYouTubeChannel.name.toUpperCase()}</span>
              <h1 id="videos-title">Videos</h1>
            </div>
            <span aria-live="polite">
              {filteredYouTubeVideos.length} {filteredYouTubeVideos.length === 1 ? 'video' : 'videos'}
            </span>
          </div>

          <search className="filters youtube-channel-filters">
            <label className="search-field" htmlFor="youtube-search">
              <Search size={18} aria-hidden="true" />
              <Input
                id="youtube-search"
                value={youtubeQuery}
                onChange={(event) => setYoutubeQuery(event.target.value)}
                placeholder="Search videos"
                aria-label={`Search ${selectedYouTubeChannel.name} videos`}
              />
            </label>
            <label className="select-field">
              <span className="sr-only">Video order</span>
              <select
                value={youtubeOrder}
                onChange={(event) => setYoutubeOrder(event.target.value as 'newest' | 'oldest')}
              >
                <option value="newest">Newest first</option>
                <option value="oldest">Oldest first</option>
              </select>
              <ChevronDown size={17} />
            </label>
          </search>

          <div className="youtube-channel-video-grid">
            {filteredYouTubeVideos.map((video, index) => (
                <article
                  className="youtube-channel-video"
                  key={video.id}
                >
                  <button
                    type="button"
                    className="youtube-channel-video__thumb"
                    onClick={() => openYouTubeVideo(video)}
                    onMouseEnter={() => prefetchYouTubeVideo(video)}
                    onFocus={() => prefetchYouTubeVideo(video)}
                    aria-label={`Watch and practise ${video.title}`}
                  >
                    <img
                      src={video.thumbnailUrl}
                      alt=""
                      loading={index < 6 ? 'eager' : 'lazy'}
                    />
                    <time dateTime={`PT${video.durationSeconds}S`}>
                      {formatTime(video.durationSeconds)}
                    </time>
                  </button>
                  <div className="youtube-channel-video__copy">
                    <h2 className="youtube-channel-video__title">{video.title}</h2>
                    <span className="youtube-channel-video__meta">
                      <time className="youtube-channel-video__date" dateTime={video.uploadDate}>
                        {displayDate(video.uploadDate)}
                      </time>
                    </span>
                  </div>
                </article>
              ))}
          </div>

          {filteredYouTubeVideos.length === 0 && (
            <output className="empty-state">
              <Search />
              <h3>No videos match that search.</h3>
              <button type="button" onClick={() => setYoutubeQuery('')}>Clear search</button>
            </output>
          )}
        </section>
        {notice && <button className="toast" onClick={() => setNotice('')}>{notice}<span>×</span></button>}
        </div>
      </main>
    );
  }

  if (view === 'youtube') {
    return (
      <main className="youtube-page">
        <header className="site-header">
          <button className="brand" onClick={() => backToView('youtube-channel')} aria-label="Back to channel videos">
            <span className="brand-wordmark">Écouter<em aria-hidden="true">!</em></span>
          </button>
          <button className="source-back" onClick={() => backToView('youtube-channel')}>
            <ArrowLeft /> Channel videos
          </button>
        </header>

        <section className="youtube-shell" aria-labelledby="youtube-title">
          <div className="youtube-content">
            <div className="youtube-heading">
              <div>
                <span className="section-label">VIDEO LESSON</span>
                <h1 id="youtube-title">{selectedYouTubeVideo.title}</h1>
                <p>
                  {selectedYouTubeChannel.name} · {formatTime(selectedYouTubeVideo.durationSeconds)} ·{' '}
                  {displayDate(selectedYouTubeVideo.uploadDate)}
                </p>
              </div>
              <div className="youtube-options">
                <div className="youtube-video-nav" aria-label="Video navigation">
                  <button
                    type="button"
                    disabled={!previousYouTubeVideo}
                    onClick={() => previousYouTubeVideo && switchYouTubeVideo(previousYouTubeVideo)}
                    onMouseEnter={() => previousYouTubeVideo && prefetchYouTubeVideo(previousYouTubeVideo)}
                    onFocus={() => previousYouTubeVideo && prefetchYouTubeVideo(previousYouTubeVideo)}
                    aria-label="Previous video"
                  >
                    <ChevronsLeft />
                  </button>
                  <button
                    type="button"
                    disabled={!nextYouTubeVideo}
                    onClick={() => nextYouTubeVideo && switchYouTubeVideo(nextYouTubeVideo)}
                    onMouseEnter={() => nextYouTubeVideo && prefetchYouTubeVideo(nextYouTubeVideo)}
                    onFocus={() => nextYouTubeVideo && prefetchYouTubeVideo(nextYouTubeVideo)}
                    aria-label="Next video"
                  >
                    <ChevronsRight />
                  </button>
                </div>
                <div className="youtube-option">
                  <Video /> Video
                  <Switch aria-label="Show video" checked={showYoutubeVideo} onCheckedChange={setShowYoutubeVideo} />
                </div>
                <div className="youtube-option">
                  Mini player
                  <Switch
                    aria-label="Use mini video player while reading"
                    checked={youtubeMiniPlayerEnabled}
                    disabled={!showYoutubeVideo}
                    onCheckedChange={setYoutubeMiniPlayerEnabled}
                  />
                </div>
              </div>
            </div>

            <div
              ref={youtubePlayerAnchorRef}
              className={`youtube-player-anchor ${showYoutubeVideo ? '' : 'is-audio-only'}`}
            >
              <div className={`youtube-player-shell ${showYoutubeVideo ? '' : 'is-audio-only'} ${youtubePlayerMinimized ? 'is-minimized' : ''}`}>
                {youtubePlayerMinimized && (
                  <button
                    type="button"
                    className="youtube-mini-player-close"
                    onClick={() => setYoutubeMiniPlayerEnabled(false)}
                    aria-label="Close mini video player"
                  >
                    <X />
                  </button>
                )}
                <div className="youtube-player" aria-label="YouTube video player">
                  <iframe
                    key={selectedYouTubeVideo.id}
                    ref={youtubeMountRef}
                    id="ecouter-youtube-player"
                    title={selectedYouTubeVideo.title}
                    src={`https://www.youtube.com/embed/${selectedYouTubeVideo.id}?enablejsapi=1&playsinline=1&rel=0&modestbranding=1&cc_load_policy=0`}
                    loading="eager"
                    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                    allowFullScreen
                    onLoad={() => {
                      connectYouTubePlayer();
                    }}
                  />
                </div>
                {!showYoutubeVideo && (
                  <div className="youtube-audio-player">
                    <button
                      type="button"
                      onClick={toggleYouTubePlayback}
                      disabled={!youtubeReady}
                      aria-label={youtubePlaying ? 'Pause video audio' : 'Play video audio'}
                    >
                      {youtubePlaying ? <Pause /> : <Play />}
                    </button>
                    <div>
                      <span>AUDIO ONLY</span>
                      <strong>{youtubeActiveSegment?.french ?? selectedYouTubeVideo.title}</strong>
                      <progress
                        aria-label="Video progress"
                        max={selectedYouTubeVideo.durationSeconds || 1}
                        value={youtubeTime}
                      />
                    </div>
                    <time>{formatTime(youtubeTime)} / {formatTime(selectedYouTubeVideo.durationSeconds)}</time>
                  </div>
                )}
              </div>
            </div>
            {youtubePlayerPastViewport && showYoutubeVideo && !youtubeMiniPlayerEnabled && (
              <button
                type="button"
                className="youtube-mini-player-restore"
                onClick={() => setYoutubeMiniPlayerEnabled(true)}
              >
                <Video /> Show mini video
              </button>
            )}

            <div className="youtube-transcript-frame">
              <div className="youtube-columns-heading">
                <span><BookOpenText /> Français</span>
                <span><Languages /> English translation</span>
              </div>

              <YouTubeTranscript
                models={youtubeTranscriptModels}
                activeIndex={youtubeActiveIndex}
                activeFrenchIndex={youtubeActiveFrenchIndex}
                activeEnglishIndex={youtubeActiveEnglishIndex}
                activePlaying={youtubePlaying}
                activeRef={youtubeActiveRef}
                loadStatus={youtubeLoadStatus}
                onSeek={seekYouTube}
                onToggle={toggleYouTubePlayback}
                onRetry={retryYouTubeTranscript}
              />
              {youtubeTranscriptBrowsing && youtubeActiveSegment && (
                <button
                  type="button"
                  className={`youtube-return-current ${
                    youtubePlayerMinimized
                      ? 'with-mini-player'
                      : youtubePlayerPastViewport && !youtubeMiniPlayerEnabled
                        ? 'with-mini-restore'
                        : ''
                  }`}
                  onClick={() => setYoutubeTranscriptBrowsing(false)}
                >
                  Back to current line
                </button>
              )}
            </div>
          </div>
        </section>

        {notice && <button className="toast" onClick={() => setNotice('')}>{notice}<span>×</span></button>}
      </main>
    );
  }

  if (view === 'dictation-beginner' || view === 'dictation-advanced') {
    const levelLabel = activeDictationLevel === 'beginner' ? 'Beginner' : 'Advanced';
    return (
      <main className="library-page">
        <header className="site-header">
          <button className="brand" onClick={() => backToView('sources')} aria-label="Back to sources">
            <span className="brand-wordmark">Écouter<em aria-hidden="true">!</em></span>
          </button>
          <button className="source-back" onClick={() => backToView('sources')}>
            <ArrowLeft /> All sources
          </button>
        </header>

        <section className="dictation-library" id="library" aria-labelledby="dictation-title">
          <div className="dictation-intro">
            <span className="section-label">{levelLabel.toUpperCase()} DICTATION</span>
            <h1 id="dictation-title" lang="zh-Hans">循序渐进 · {levelLabel}</h1>
            <p>{filteredDictationEpisodes.length} downloaded lessons with the original audio and exact word-level timing from the source app.</p>
          </div>

          <div className="filters dictation-filters">
            <label className="search-field" htmlFor="dictation-search">
              <Search size={18} />
              <Input
                id="dictation-search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search by unit, dictation, or lesson number"
                aria-label="Search dictation lessons"
              />
            </label>
            <label className="select-field">
              <span className="sr-only">Lesson order</span>
              <select
                value={order}
                onChange={(event) => setOrder(event.target.value as 'newest' | 'oldest')}
              >
                <option value="oldest">Lesson 1 first</option>
                <option value="newest">Last lesson first</option>
              </select>
              <ChevronDown size={17} />
            </label>
          </div>

          <div className="dictation-units">
            {groupedDictationEpisodes.map(({ unit, episodes: unitEpisodes }) => (
              <section className="dictation-unit" key={unit} aria-labelledby={`dictation-unit-${unit}`}>
                <div className="dictation-unit__heading">
                  <h2 id={`dictation-unit-${unit}`}>Unité {unit}</h2>
                  <span>{unitEpisodes.length} dictées</span>
                </div>
                <div className="episode-grid dictation-grid">
                  {unitEpisodes.map((episode) => (
                    <button
                      type="button"
                      key={episode.id}
                      className="episode-card"
                      onClick={() => void openEpisode(episode)}
                    >
                      <Cover episode={episode} />
                      <div className="episode-copy">
                        <div className="episode-duration">{episode.duration}</div>
                        <h3><span>{episode.number.toString().padStart(3, '0')}</span> {episode.title}</h3>
                        <div className="episode-footer">
                          <span>{levelLabel}</span>
                          {loadingEpisode === episode.id && <span aria-live="polite">Opening…</span>}
                        </div>
                      </div>
                    </button>
                  ))}
                </div>
              </section>
            ))}
          </div>

          {filteredDictationEpisodes.length === 0 && (
            <div className="empty-state"><Search /><h3>No lessons match that search.</h3><button onClick={() => setQuery('')}>Clear search</button></div>
          )}
        </section>

        {notice && <button className="toast" onClick={() => setNotice('')}>{notice}<span>×</span></button>}
      </main>
    );
  }

  if (view === 'library') {
    return (
      <main className="library-page">
        <header className="site-header">
          <button className="brand" onClick={() => backToView('sources')} aria-label="Back to sources">
            <span className="brand-wordmark">Écouter<em aria-hidden="true">!</em></span>
          </button>
        </header>

        <section className="library-hero" aria-labelledby="featured-episode-title">
          <div className="hero-copy">
            <span className="hero-label">Latest episode</span>
            <h1 id="featured-episode-title">{episodeDisplayTitle(featuredEpisode)}</h1>
            <p>{featuredEpisode.date} · {featuredEpisode.duration}</p>
            <Button className="hero-button" onClick={() => void openEpisode(featuredEpisode)}>
              <Play fill="currentColor" /> Écouter
            </Button>
          </div>
          <div className="hero-cover">
            <Cover episode={featuredEpisode} large />
          </div>
        </section>

        <section className="library-shell" id="library">
          <div className="library-heading">
            <h2>Choose an episode</h2>
          </div>
          <div className="filters">
            <label className="search-field" htmlFor="episode-search">
              <Search size={18} />
              <Input
                id="episode-search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search by title or episode number"
                aria-label="Search episodes"
              />
            </label>
            <label className="select-field">
              <span className="sr-only">Episode theme</span>
              <select
                value={theme}
                onChange={(event) => setTheme(event.target.value)}
                aria-label="Filter by theme"
              >
                <option value="all">All themes</option>
                {themeRules.map(([themeName]) => (
                  <option key={themeName} value={themeName}>{themeName}</option>
                ))}
              </select>
              <ChevronDown size={17} />
            </label>
            <label className="select-field">
              <span className="sr-only">Episode order</span>
              <select
                value={order}
                onChange={(event) => setOrder(event.target.value as 'newest' | 'oldest')}
              >
                <option value="newest">Newest first</option>
                <option value="oldest">Oldest first</option>
              </select>
              <ChevronDown size={17} />
            </label>
          </div>

          <div className="episode-grid">
            {filteredEpisodes.map((episode) => (
              <button
                type="button"
                key={episode.number}
                className="episode-card"
                onClick={() => void openEpisode(episode)}
              >
                <Cover episode={episode} />
                <div className="episode-copy">
                  <div className="episode-duration">{episode.duration}</div>
                  <h3><span>#{episode.number}</span> {episode.title}</h3>
                  <div className="episode-footer">
                    <span>{episode.topic}</span>
                    {loadingEpisode === episode.id && <span aria-live="polite">Opening…</span>}
                  </div>
                </div>
              </button>
            ))}
          </div>
          {filteredEpisodes.length === 0 && (
            <div className="empty-state"><Search /><h3>No episodes match that search.</h3><button onClick={() => setQuery('')}>Clear search</button></div>
          )}
        </section>


        {notice && <button className="toast" onClick={() => setNotice('')}>{notice}<span>×</span></button>}
      </main>
    );
  }

  const sourceLibrary: View = selectedEpisode.source === 'dictation'
    ? selectedEpisode.dictationLevel === 'advanced'
      ? 'dictation-advanced'
      : 'dictation-beginner'
    : 'library';
  const progressKey = `ecouter-progress-${selectedEpisode.id}`;
  const previousEpisode = selectedEpisode.source === 'dictation'
    ? dictationEpisodes.find(
        (episode) =>
          episode.dictationLevel === selectedEpisode.dictationLevel &&
          episode.number === selectedEpisode.number - 1,
      )
    : episodes.find((episode) => episode.number === selectedEpisode.number - 1);
  const nextEpisode = selectedEpisode.source === 'dictation'
    ? dictationEpisodes.find(
        (episode) =>
          episode.dictationLevel === selectedEpisode.dictationLevel &&
          episode.number === selectedEpisode.number + 1,
      )
    : episodes.find((episode) => episode.number === selectedEpisode.number + 1);

  return (
    <main className="studio-page">
      <audio
        ref={audioRef}
        src={selectedEpisode.audio}
        preload="metadata"
        onTimeUpdate={(event) => {
          const time = event.currentTarget.currentTime;
          setCurrentTime(time);
          window.localStorage.setItem(progressKey, String(time));
        }}
        onLoadedMetadata={(event) => {
          setDuration(event.currentTarget.duration);
          const saved = Number(window.localStorage.getItem(progressKey) || 0);
          if (saved > 0 && saved < event.currentTarget.duration - 3) seek(saved);
        }}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
      />

      <header className="studio-header">
        <button className="brand" onClick={() => backToView(sourceLibrary)} aria-label="Back to library">
          <span className="brand-wordmark">Écouter<em aria-hidden="true">!</em></span>
        </button>
        <button className="back-library" onClick={() => backToView(sourceLibrary)}>
          <ArrowLeft /> {selectedEpisode.source === 'dictation' ? 'All lessons' : 'All episodes'}
        </button>
        <div className="studio-title"><strong>{episodeDisplayTitle(selectedEpisode)}</strong></div>
        <div className="header-controls">
          <label htmlFor="english-toggle"><Languages /> English <Switch id="english-toggle" checked={showEnglish} onCheckedChange={setShowEnglish} /></label>
        </div>
      </header>

      <div className={`studio-body ${showEnglish ? '' : 'studio-body--mono'}`}>
        <aside className="episode-rail">
          <Cover episode={selectedEpisode} />
          <div className="rail-meta">
            <span>{selectedEpisode.level}</span>
            <h2>{episodeDisplayTitle(selectedEpisode)}</h2>
            <p>{selectedEpisode.date}</p>
          </div>
          <div className="rail-progress">
            <div><span>Listening progress</span><strong>{duration ? Math.round((currentTime / duration) * 100) : 0}%</strong></div>
            <div className="thin-progress"><span style={{ width: `${duration ? (currentTime / duration) * 100 : 0}%` }} /></div>
          </div>
        </aside>

        <section className="transcript-workspace">
          <div className="transcript-intro">
            <div><span className="section-label">INTERACTIVE TRANSCRIPT</span><h1>{selectedEpisode.source === 'dictation' ? 'Dictation transcript' : 'Episode transcript'}</h1></div>
            <div className="follow-control"><span><span className="pulse-dot" /> Follow audio</span><Switch checked={followAlong} onCheckedChange={setFollowAlong} /></div>
          </div>

          <div className="lyrics-headings">
            <span><BookOpenText /> Français</span>
            {showEnglish && <span><Languages /> English translation</span>}
          </div>

          <StudioTranscriptFlow
            models={studioTranscriptModels}
            activeIndex={activeSegmentIndex}
            completedThroughIndex={completedThroughIndex}
            activeFrenchIndex={activeFrenchIndex}
            activeEnglishIndex={activeEnglishIndex}
            activePlaying={playing}
            showEnglish={showEnglish}
            activeRef={activeRef}
            onSeek={seek}
            onToggleSegment={toggleSegmentPlayback}
          />
        </section>
      </div>

      <footer className="player-bar">
        <div className="player-episode">
          <Cover episode={selectedEpisode} />
          <div><strong>{episodeDisplayTitle(selectedEpisode)}</strong></div>
        </div>
        <div className="player-main">
          <div className="transport">
            <button
              className="track-skip"
              disabled={!previousEpisode}
              onClick={() => previousEpisode && void openEpisode(previousEpisode)}
              aria-label="Previous episode"
            >
              <ChevronsLeft />
            </button>
            <button onClick={() => seek(currentTime - 15)} aria-label="Back 15 seconds"><RotateCcw /><span>15</span></button>
            <button className="play-main" onClick={() => void togglePlayback()} aria-label={playing ? 'Pause' : 'Play'}>
              {playing ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
            </button>
            <button onClick={() => seek(currentTime + 30)} aria-label="Forward 30 seconds"><RotateCw /><span>30</span></button>
            <button
              className="track-skip"
              disabled={!nextEpisode}
              onClick={() => nextEpisode && void openEpisode(nextEpisode)}
              aria-label="Next episode"
            >
              <ChevronsRight />
            </button>
          </div>
          <div className="scrubber">
            <span>{formatTime(currentTime)}</span>
            <Slider
              value={[currentTime]}
              max={duration || 1}
              step={0.1}
              onValueChange={(value) => seek(Array.isArray(value) ? value[0] : Number(value))}
              aria-label="Audio position"
            />
            <span>-{formatTime(Math.max(0, duration - currentTime))}</span>
          </div>
        </div>
        <div className="player-tools">
          <label><Gauge />
            <select
              value={speed}
              onChange={(event) => {
                const next = Number(event.target.value);
                setSpeed(next);
                if (audioRef.current) audioRef.current.playbackRate = next;
              }}
              aria-label="Playback speed"
            >
              {[0.75, 0.9, 1, 1.1, 1.25].map((value) => <option key={value} value={value}>{value}×</option>)}
            </select>
          </label>
        </div>
      </footer>
    </main>
  );
}
