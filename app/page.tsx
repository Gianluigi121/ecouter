/* eslint-disable next/no-img-element, jsx-a11y/media-has-caption */
'use client';

import {
  ArrowLeft,
  ArrowRight,
  BookOpenText,
  Check,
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
  Settings2,
  Video,
  Volume2,
} from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Slider } from '@/components/ui/slider';
import { Switch } from '@/components/ui/switch';
import dictationCatalog from '@/data/dictation-catalog-source.json';
import catalog from '@/data/episode-catalog-source.json';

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
  sourceStart?: number;
  sourceEnd?: number;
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

type YouTubePrototype = {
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

type Episode = {
  id: string;
  source: 'innerfrench' | 'dictation';
  dictationLevel?: DictationLevel;
  number: number;
  title: string;
  subtitle: string;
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
  pageUrl: string;
};

const coverColors = ['#dbeafe', '#bfdbfe', '#93c5fd', '#c7d2fe', '#a5b4fc'];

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
    subtitle: 'Original transcript · synchronized listening',
    duration: `${Math.round(episode.durationSeconds / 60)} min`,
    date: displayDate(episode.date),
    level: 'Intermediate French',
    topic: themes[0],
    themes,
    color: coverColors[index % coverColors.length],
    accent: '#172554',
    cover: episode.localCover || episode.coverUrl,
    audio: episode.number === 18 ? '/audio/episode-18.mp3' : episode.audioUrl,
    pageUrl: episode.pageUrl,
  };
});

const featuredEpisode = episodes.find((episode) => episode.number === 199) ?? episodes[0];

const dictationEpisodes: Episode[] = dictationCatalog.lessons.map((lesson, index) => ({
  id: lesson.id,
  source: 'dictation',
  dictationLevel: lesson.level as DictationLevel,
  number: lesson.number,
  title: lesson.title,
  subtitle: 'Original lesson · word-perfect timeline',
  duration: `${Math.max(1, Math.round(lesson.durationSeconds / 60))} min`,
  date: displayDate(lesson.date.slice(0, 10)),
  level: lesson.level === 'beginner' ? 'Beginner French' : 'Advanced French',
  topic: 'Dictée',
  themes: ['Dictée'],
  color: coverColors[index % coverColors.length],
  accent: '#172554',
  audio: lesson.audio,
  dataPath: lesson.dataPath,
  pageUrl: '',
}));

const dictationFeatured: Record<DictationLevel, Episode> = {
  beginner: dictationEpisodes.find((episode) => episode.dictationLevel === 'beginner')!,
  advanced: {
    ...dictationEpisodes.find((episode) => episode.dictationLevel === 'advanced')!,
    color: '#ffd8d2',
    accent: '#9f2d27',
  },
};
const YOUTUBE_PROTOTYPE_VIDEO_ID = 'CmXH93oiesQ';
const YOUTUBE_PROTOTYPE_THUMBNAIL = `https://i.ytimg.com/vi/${YOUTUBE_PROTOTYPE_VIDEO_ID}/hqdefault.jpg`;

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

function Cover({ episode, large = false }: { episode: Episode; large?: boolean }) {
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
}

export default function Home() {
  const audioRef = useRef<HTMLAudioElement>(null);
  const activeRef = useRef<HTMLElement>(null);
  const youtubeMountRef = useRef<HTMLIFrameElement>(null);
  const youtubeActiveRef = useRef<HTMLElement>(null);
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
  const [youtubeData, setYoutubeData] = useState<YouTubePrototype | null>(null);
  const [youtubeLoadStatus, setYoutubeLoadStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [youtubeRequestKey, setYoutubeRequestKey] = useState(0);
  const [youtubeTime, setYoutubeTime] = useState(0);
  const [youtubeReady, setYoutubeReady] = useState(false);
  const [youtubePlaying, setYoutubePlaying] = useState(false);
  const [showYoutubeVideo, setShowYoutubeVideo] = useState(true);
  const [sourceFilter, setSourceFilter] = useState<SourceFilter>('all');

  const navigateToView = useCallback((nextView: View) => {
    const nextIndex = historyIndexRef.current + 1;
    window.history.pushState(
      { ecouter: true, view: nextView, index: nextIndex },
      '',
      window.location.href,
    );
    historyIndexRef.current = nextIndex;
    setView(nextView);
  }, []);

  const backToView = useCallback((fallbackView: View) => {
    const state = window.history.state as { ecouter?: boolean; index?: number } | null;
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
    const initial = window.history.state as
      | { ecouter?: boolean; view?: View; index?: number }
      | null;
    if (initial?.ecouter && initial.view && validViews.includes(initial.view)) {
      historyIndexRef.current = Number(initial.index) || 0;
      const restoredView = initial.view === 'studio' ? 'sources' : initial.view;
      if (restoredView !== initial.view) {
        window.history.replaceState(
          { ecouter: true, view: restoredView, index: historyIndexRef.current },
          '',
          window.location.href,
        );
      }
      queueMicrotask(() => setView(restoredView));
    } else {
      window.history.replaceState(
        { ecouter: true, view: 'sources', index: 0 },
        '',
        window.location.href,
      );
    }

    const handlePopState = (event: PopStateEvent) => {
      const state = event.state as { ecouter?: boolean; view?: View; index?: number } | null;
      if (!state?.ecouter || !state.view || !validViews.includes(state.view)) return;
      historyIndexRef.current = Number(state.index) || 0;
      setView(state.view);
      window.scrollTo({ top: 0 });
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  useEffect(() => {
    if (view !== 'studio') audioRef.current?.pause();
  }, [view]);

  useEffect(() => {
    if (youtubeData) return;
    const controller = new AbortController();
    let cancelled = false;
    void fetch('/data/youtube/leo-posture.json', { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(`Video data returned ${response.status}`);
        return response.json() as Promise<YouTubePrototype>;
      })
      .then((data) => {
        if (!cancelled) {
          setYoutubeData(data);
          setYoutubeLoadStatus('ready');
        }
      })
      .catch((error: unknown) => {
        if (!cancelled && !(error instanceof DOMException && error.name === 'AbortError')) {
          setYoutubeLoadStatus('error');
          setNotice('The YouTube transcript could not be opened.');
        }
      });
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [youtubeData, youtubeRequestKey]);

  const sendYouTubeMessage = useCallback((message: Record<string, unknown>) => {
    youtubeMountRef.current?.contentWindow?.postMessage(
      JSON.stringify({ ...message, id: 'ecouter-youtube-player' }),
      'https://www.youtube.com',
    );
  }, []);

  const connectYouTubePlayer = useCallback(() => {
    sendYouTubeMessage({ event: 'listening', channel: 'ecouter' });
  }, [sendYouTubeMessage]);

  useEffect(() => {
    if (view !== 'youtube' || !youtubeData) return;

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
      if (typeof info.currentTime === 'number' && Number.isFinite(info.currentTime)) {
        const nextTime = info.currentTime;
        setYoutubeReady(true);
        setYoutubeTime((previous) =>
          Math.abs(previous - nextTime) < 0.03 ? previous : nextTime,
        );
      }
      if (typeof info.playerState === 'number') {
        setYoutubePlaying(info.playerState === 1);
      }
    };

    window.addEventListener('message', handlePlayerMessage);
    connectYouTubePlayer();
    const clock = window.setInterval(connectYouTubePlayer, 250);

    return () => {
      window.clearInterval(clock);
      window.removeEventListener('message', handlePlayerMessage);
      setYoutubeReady(false);
    };
  }, [connectYouTubePlayer, view, youtubeData]);

  const youtubeActiveSegment = useMemo(() => {
    const segments = youtubeData?.segments ?? [];
    return segments.find(
      (segment) => youtubeTime >= segment.start && youtubeTime < segment.end,
    ) ?? (youtubeTime < (segments[0]?.start ?? 0) ? segments[0] : undefined);
  }, [youtubeData, youtubeTime]);

  useEffect(() => {
    if (
      view === 'youtube' &&
      youtubeActiveSegment &&
      youtubeActiveRef.current
    ) {
      youtubeActiveRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }, [view, youtubeActiveSegment]);

  const seekYouTube = useCallback((time: number) => {
    sendYouTubeMessage({ event: 'command', func: 'seekTo', args: [time, true] });
    sendYouTubeMessage({ event: 'command', func: 'playVideo', args: [] });
    setYoutubePlaying(true);
    setYoutubeTime(time);
  }, [sendYouTubeMessage]);

  const toggleYouTubePlayback = useCallback(() => {
    sendYouTubeMessage({
      event: 'command',
      func: youtubePlaying ? 'pauseVideo' : 'playVideo',
      args: [],
    });
    setYoutubePlaying((playingNow) => !playingNow);
  }, [sendYouTubeMessage, youtubePlaying]);

  useEffect(() => {
    if (view !== 'youtube') return;

    const handlePlaybackShortcut = (event: KeyboardEvent) => {
      if (event.code !== 'Space' || event.repeat) return;
      const target = event.target as HTMLElement | null;
      if (
        target?.isContentEditable ||
        ['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON', 'A'].includes(target?.tagName ?? '')
      ) return;
      event.preventDefault();
      toggleYouTubePlayback();
    };

    window.addEventListener('keydown', handlePlaybackShortcut);
    return () => window.removeEventListener('keydown', handlePlaybackShortcut);
  }, [toggleYouTubePlayback, view]);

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

  const activeSegment = useMemo(() => {
    const segments = selectedEpisode.segments ?? [];
    const matched = segments.find(
      (segment) => currentTime >= segment.start && currentTime < segment.end,
    );
    if (matched || segments.length === 0) return matched;
    return currentTime < segments[0].start ? segments[0] : undefined;
  }, [currentTime, selectedEpisode]);

  const activeWord = useMemo(() => {
    if (!activeSegment) return undefined;
    return wordTimeline(activeSegment).find(
      (word) => currentTime >= word.start && currentTime < word.end,
    );
  }, [activeSegment, currentTime]);

  const seek = useCallback((time: number, autoplay = false) => {
    const audio = audioRef.current;
    if (!audio) return;
    const next = Math.max(0, Math.min(time, audio.duration || time));
    audio.currentTime = next;
    setCurrentTime(next);
    if (autoplay) void audio.play();
  }, []);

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
    const handleKeys = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (target.tagName === 'INPUT' || target.tagName === 'SELECT') return;
      if (event.code === 'Space') {
        event.preventDefault();
        void togglePlayback();
      }
      if (event.code === 'ArrowLeft') seek(currentTime - 5);
      if (event.code === 'ArrowRight') seek(currentTime + 5);
    };
    window.addEventListener('keydown', handleKeys);
    return () => window.removeEventListener('keydown', handleKeys);
  }, [currentTime, seek, togglePlayback]);

  const openEpisode = async (episode: Episode) => {
    const episodeKey = episode.id;
    setLoadingEpisode(episodeKey);
    setNotice('');
    try {
      const response = await fetch(
        episode.dataPath ?? `/data/episodes/episode-${episode.number}.json`,
      );
      if (!response.ok) throw new Error(`Episode data returned ${response.status}`);
      const data = (await response.json()) as { segments: Segment[] };
      setSelectedEpisode({ ...episode, segments: data.segments });
      if (view !== 'studio') navigateToView('studio');
      setCurrentTime(0);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch {
      setNotice(`${episodeDisplayTitle(episode)} is still being prepared. Please try again shortly.`);
    } finally {
      setLoadingEpisode(null);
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
                  <i>Explore episodes <ArrowRight /></i>
                </span>
              </button>
            )}
            {(sourceFilter === 'all' || sourceFilter === 'dictation') && (
              <button className="source-card source-card--beginner" onClick={() => { setQuery(''); setOrder('oldest'); navigateToView('dictation-beginner'); }}>
                <Cover episode={dictationFeatured.beginner} />
                <span className="source-card__copy">
                  <small>Dictation · Beginner</small>
                  <strong lang="zh-Hans">循序渐进 · Beginner</strong>
                  <i>Start practising <ArrowRight /></i>
                </span>
              </button>
            )}
            {(sourceFilter === 'all' || sourceFilter === 'dictation') && (
              <button className="source-card source-card--advanced" onClick={() => { setQuery(''); setOrder('oldest'); navigateToView('dictation-advanced'); }}>
                <Cover episode={dictationFeatured.advanced} />
                <span className="source-card__copy">
                  <small>Dictation · Advanced</small>
                  <strong lang="zh-Hans">循序渐进 · Advanced</strong>
                  <i>Challenge yourself <ArrowRight /></i>
                </span>
              </button>
            )}
          </div>

          {(sourceFilter === 'all' || sourceFilter === 'youtube') && (
            <section aria-labelledby="source-youtube-title">
              <h2 className="sr-only" id="source-youtube-title">YouTube channels</h2>
              <div className="source-channel-grid">
                <button
                  type="button"
                  className="source-channel-card"
                  aria-label="Browse videos from Leo French Teacher"
                  onClick={() => navigateToView('youtube-channel')}
                >
                  <img src={YOUTUBE_PROTOTYPE_THUMBNAIL} alt="" loading="eager" />
                  <span className="source-channel-card__copy">
                    <small>Comprehensible French</small>
                    <strong>Leo French Teacher</strong>
                    <i>Browse videos <ArrowRight /></i>
                  </span>
                </button>
                <button
                  type="button"
                  className="source-channel-card is-coming"
                  aria-label="Easy French videos, coming soon"
                  disabled
                >
                  <img src="/images/easy-french-banner.webp" alt="" loading="eager" />
                  <span className="source-channel-card__copy">
                    <small>Street French</small>
                    <strong>Easy French</strong>
                    <i>Coming soon</i>
                  </span>
                </button>
                <button
                  type="button"
                  className="source-channel-card is-coming"
                  aria-label="Piece of French videos, coming soon"
                  disabled
                >
                  <img src="/images/piece-of-french-banner.webp" alt="" loading="eager" />
                  <span className="source-channel-card__copy">
                    <small>French immersion</small>
                    <strong>Piece of French</strong>
                    <i>Coming soon</i>
                  </span>
                </button>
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
        <header className="youtube-channel-header">
          <button className="brand" onClick={() => backToView('sources')} aria-label="Back to channels">
            <span className="brand-wordmark">Écouter<em aria-hidden="true">!</em></span>
          </button>
          <button className="source-back" onClick={() => backToView('sources')}>
            <ArrowLeft /> All channels
          </button>
        </header>

        <section className="youtube-channel-profile" aria-labelledby="channel-title">
          <div className="youtube-channel-profile__art">
            <span className="youtube-channel-wave" aria-hidden="true" />
            <img src={YOUTUBE_PROTOTYPE_THUMBNAIL} alt="" loading="eager" />
            <span className="youtube-channel-wave youtube-channel-wave--right" aria-hidden="true" />
          </div>
          <div className="youtube-channel-profile__copy">
            <span className="section-label">YOUTUBE CHANNEL</span>
            <h1 id="channel-title">Leo French Teacher</h1>
            <p>Comprehensible French for real-life listening.</p>
            <div className="youtube-channel-profile__meta">
              <span>Comprehensible input</span>
              <span>Intermediate</span>
              <small>
                {youtubeLoadStatus === 'ready'
                  ? '1 video ready'
                  : youtubeLoadStatus === 'error'
                    ? 'Video unavailable'
                    : 'Preparing video…'}
              </small>
              <a href="https://www.youtube.com/@LeoFrenchTeacher" target="_blank" rel="noreferrer">
                <Video aria-hidden="true" /> Visit YouTube <ArrowRight aria-hidden="true" />
              </a>
            </div>
          </div>
        </section>

        <section className="youtube-channel-videos" aria-labelledby="videos-title">
          <div className="youtube-channel-videos__heading">
            <h2 id="videos-title">Videos</h2>
            <span>1 video</span>
          </div>
          <article className="youtube-channel-video" aria-labelledby="leo-posture-title">
            <button
              type="button"
              className="youtube-channel-video__thumb"
              aria-label="Watch and practise the posture video"
              aria-describedby="leo-posture-status"
              disabled={youtubeLoadStatus !== 'ready'}
              onClick={() => navigateToView('youtube')}
            >
              <img
                src={YOUTUBE_PROTOTYPE_THUMBNAIL}
                alt=""
                loading="eager"
              />
              <span className="youtube-channel-video__play" aria-hidden="true"><Play /></span>
              <time dateTime={`PT${youtubeData?.video.durationSeconds ?? 485}S`}>
                {formatTime(youtubeData?.video.durationSeconds ?? 485)}
              </time>
            </button>
            <div className="youtube-channel-video__copy">
              <span className="youtube-channel-video__tag">Comprehensible input</span>
              <h3
                className="youtube-channel-video__title"
                id="leo-posture-title"
              >
                {youtubeData?.video.title ?? 'Je parle de posture en français naturel (Comprehensible Input)'}
              </h3>
              <span className="youtube-channel-video__meta">Leo French Teacher · French captions</span>
              <span className="ready-badge" id="leo-posture-status">
                {youtubeLoadStatus === 'ready'
                  ? <><Check size={12} /> Ready</>
                  : youtubeLoadStatus === 'error'
                    ? 'Transcript unavailable'
                    : 'Preparing transcript…'}
              </span>
              {youtubeLoadStatus === 'error' ? (
                <button
                  type="button"
                  className="youtube-channel-video__action"
                  onClick={() => {
                    setNotice('');
                    setYoutubeLoadStatus('loading');
                    setYoutubeRequestKey((value) => value + 1);
                  }}
                >
                  Try again <ArrowRight aria-hidden="true" />
                </button>
              ) : (
                <button
                  type="button"
                  className="youtube-channel-video__action"
                  aria-describedby="leo-posture-status"
                  disabled={youtubeLoadStatus !== 'ready'}
                  onClick={() => navigateToView('youtube')}
                >
                  {youtubeLoadStatus === 'ready' ? 'Watch & practise' : 'Preparing transcript…'}
                  {youtubeLoadStatus === 'ready' && <ArrowRight aria-hidden="true" />}
                </button>
              )}
            </div>
          </article>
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
                <h1 id="youtube-title">{youtubeData?.video.title ?? 'Opening the video…'}</h1>
                <p>{youtubeData ? `${youtubeData.video.channel} · ${formatTime(youtubeData.video.durationSeconds)}` : 'Loading synchronized captions'}</p>
              </div>
              <div className="youtube-options">
                <div className="youtube-option">
                  <Video /> Video
                  <Switch aria-label="Show video" checked={showYoutubeVideo} onCheckedChange={setShowYoutubeVideo} />
                </div>
              </div>
            </div>

            <div className={`youtube-player-shell ${showYoutubeVideo ? '' : 'is-audio-only'}`}>
              <div className="youtube-player" aria-label="YouTube video player">
                <iframe
                  ref={youtubeMountRef}
                  id="ecouter-youtube-player"
                  title={youtubeData?.video.title ?? 'Leo French Teacher video'}
                  src={`https://www.youtube.com/embed/${YOUTUBE_PROTOTYPE_VIDEO_ID}?enablejsapi=1&playsinline=1&rel=0&modestbranding=1&cc_load_policy=0`}
                  loading="eager"
                  allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                  allowFullScreen
                  onLoad={() => {
                    setYoutubeReady(true);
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
                    <strong>{youtubeActiveSegment?.french ?? youtubeData?.video.title ?? 'Leo French Teacher'}</strong>
                    <progress
                      aria-label="Video progress"
                      max={youtubeData?.video.durationSeconds ?? 1}
                      value={youtubeTime}
                    />
                  </div>
                  <time>{formatTime(youtubeTime)} / {formatTime(youtubeData?.video.durationSeconds ?? 0)}</time>
                </div>
              )}
            </div>

            <div className="youtube-columns-heading">
              <span><BookOpenText /> Français</span>
              <span><Languages /> English translation</span>
            </div>

            <div className="youtube-transcript">
              {youtubeData?.segments.map((segment) => {
                const active = segment.id === youtubeActiveSegment?.id;
                const englishPhrases = youtubeEnglishPhraseTimeline(segment);
                const activeEnglishIndex = active
                  ? englishPhrases.findIndex(
                      (phrase) => youtubeTime >= phrase.start && youtubeTime < phrase.end,
                    )
                  : -1;
                return (
                  <article
                    key={segment.id}
                    className={`youtube-row ${active ? 'is-active' : ''}`}
                    ref={active ? youtubeActiveRef : undefined}
                  >
                    <button
                      className="youtube-time"
                      onClick={() => active ? toggleYouTubePlayback() : seekYouTube(segment.start)}
                      aria-label={active && youtubePlaying ? 'Pause playback' : `Play from ${formatTime(segment.start)}`}
                    >
                      {active && youtubePlaying ? <Pause /> : <Play />} {formatTime(segment.start)}
                    </button>
                    <p className="youtube-french" lang="fr">
                      {segment.words?.map((word, index) => (
                        <button
                          key={`${segment.id}-fr-${index}`}
                          className={youtubeTime >= word.start && youtubeTime < word.end ? 'is-current' : undefined}
                          onClick={() => seekYouTube(word.start)}
                        >
                          {word.word}
                        </button>
                      ))}
                    </p>
                    <p className="youtube-english" lang="en">
                      {englishPhrases.map((phrase, index) => (
                        <button
                          key={`${segment.id}-en-${index}`}
                          className={index === activeEnglishIndex ? 'is-current' : undefined}
                          onClick={() => seekYouTube(phrase.sourceTime ?? phrase.start)}
                        >
                          {phrase.phrase}{' '}
                        </button>
                      ))}
                    </p>
                  </article>
                );
              })}
              {!youtubeData && <div className="youtube-empty">Loading the bilingual transcript…</div>}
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
                      className="episode-card episode-card--ready"
                      onClick={() => void openEpisode(episode)}
                    >
                      <Cover episode={episode} />
                      <div className="episode-copy">
                        <div className="episode-duration">{episode.duration}</div>
                        <h3><span>{episode.number.toString().padStart(3, '0')}</span> {episode.title}</h3>
                        <div className="episode-footer">
                          <span>{levelLabel}</span>
                          <span className="ready-badge">
                            {loadingEpisode === episode.id ? 'Opening…' : <><Check size={12} /> Ready</>}
                          </span>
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
                className="episode-card episode-card--ready"
                onClick={() => void openEpisode(episode)}
              >
                <Cover episode={episode} />
                <div className="episode-copy">
                  <div className="episode-duration">{episode.duration}</div>
                  <h3><span>#{episode.number}</span> {episode.title}</h3>
                  <div className="episode-footer">
                    <span>{episode.topic}</span>
                    <span className="ready-badge">
                      {loadingEpisode === episode.id ? 'Opening…' : <><Check size={12} /> Ready</>}
                    </span>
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

  const segments = selectedEpisode.segments ?? [];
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
          <Button variant="outline" size="icon" aria-label="Listening settings"><Settings2 /></Button>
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

          <div className="lyrics-flow">
            {segments.map((segment, index) => {
              const isActive = activeSegment?.id === segment.id;
              const isComplete = currentTime >= segment.end;
              const state = isActive ? 'active' : isComplete ? 'complete' : 'upcoming';
              const words = wordTimeline(segment);
              const englishPhrases = englishPhraseTimeline(segment);
              const activeEnglishIndex = isActive
                ? englishPhrases.findIndex(
                    (phrase) => currentTime >= phrase.start && currentTime < phrase.end,
                  )
                : -1;

              return (
                <section
                  key={segment.id}
                  ref={isActive ? activeRef : undefined}
                  className={`lyrics-paragraph lyrics-paragraph--${state}`}
                >
                  <div className="lyrics-meta">
                    <button
                      onClick={() => {
                        if (isActive && playing) {
                          audioRef.current?.pause();
                        } else {
                          seek(segment.start, true);
                        }
                      }}
                      aria-label={isActive && playing ? 'Pause playback' : `Play paragraph ${index + 1}`}
                    >
                      {isActive && playing ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
                    </button>
                    <time>{formatTime(segment.start)}</time>
                  </div>

                  <div className="lyrics-french">
                    {segment.speaker && <span className="lyrics-speaker">{segment.speaker}</span>}
                    <p lang="fr">
                      {words.map((word, wordIndex) => {
                        const isCurrentWord = isActive && activeWord?.start === word.start;
                        return (
                          <button
                            key={`${segment.id}-word-${wordIndex}`}
                            className={`word ${isCurrentWord ? 'word--active' : ''}`}
                            onClick={() => seek(word.start, true)}
                            title={`Play from ${formatTime(word.start)}`}
                          >
                            {word.word}
                          </button>
                        );
                      })}
                    </p>
                  </div>

                  {showEnglish && (
                    <div className="lyrics-english" lang="en">
                      {englishPhrases.map((phrase, phraseIndex) => {
                        const isCurrentPhrase = phraseIndex === activeEnglishIndex;
                        return (
                          <button
                            key={`${segment.id}-english-${phraseIndex}`}
                            className={`english-phrase ${isCurrentPhrase ? 'english-phrase--active' : ''}`}
                            onClick={() => seek(phrase.sourceTime ?? phrase.start, true)}
                            title={`Play the matching French from ${formatTime(phrase.sourceTime ?? phrase.start)}`}
                          >
                            {phrase.phrase}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </section>
              );
            })}
          </div>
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
          <Volume2 />
          <div className="volume"><span /></div>
        </div>
      </footer>
    </main>
  );
}
