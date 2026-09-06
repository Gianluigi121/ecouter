/* eslint-disable next/no-img-element, jsx-a11y/media-has-caption */
'use client';

import {
  ArrowLeft,
  ArrowRight,
  BookOpenText,
  ChevronDown,
  Gauge,
  Languages,
  Pause,
  Play,
  RotateCcw,
  RotateCw,
  Search,
  Settings2,
  Sparkles,
  Volume2,
} from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Pagination,
  PaginationContent,
  PaginationEllipsis,
  PaginationItem,
} from '@/components/ui/pagination';
import { Slider } from '@/components/ui/slider';
import { Switch } from '@/components/ui/switch';
import catalog from '@/data/episode-catalog-source.json';

type WordCue = {
  word: string;
  start: number;
  end: number;
};

type EnglishPhraseCue = {
  phrase: string;
  start: number;
  end: number;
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
  sentencePairs?: SentencePair[];
  speaker?: string;
};

type Episode = {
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
const episodesPerPage = 9;

function episodeDisplayTitle(episode: Pick<Episode, 'number' | 'title'>) {
  return `#${episode.number} ${episode.title}`;
}

function paginationPages(currentPage: number, totalPages: number) {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, index) => index + 1);
  }

  if (currentPage <= 4) return [1, 2, 3, 4, 5, 'ellipsis', totalPages] as const;
  if (currentPage >= totalPages - 3) {
    return [
      1,
      'ellipsis',
      totalPages - 4,
      totalPages - 3,
      totalPages - 2,
      totalPages - 1,
      totalPages,
    ] as const;
  }

  return [
    1,
    'ellipsis',
    currentPage - 1,
    currentPage,
    currentPage + 1,
    'ellipsis',
    totalPages,
  ] as const;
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

function englishPhraseTimeline(segment: Segment): EnglishPhraseCue[] {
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
      <span className="cover-kicker">UNE HISTOIRE EN FRANÇAIS</span>
      <strong>{episode.number.toString().padStart(2, '0')}</strong>
      <span className="cover-wave">⌁⌁⌁</span>
    </div>
  );
}

export default function Home() {
  const audioRef = useRef<HTMLAudioElement>(null);
  const activeRef = useRef<HTMLElement>(null);
  const [view, setView] = useState<'library' | 'studio'>('library');
  const [selectedEpisode, setSelectedEpisode] = useState(featuredEpisode);
  const [query, setQuery] = useState('');
  const [theme, setTheme] = useState('all');
  const [order, setOrder] = useState<'newest' | 'oldest'>('newest');
  const [currentPage, setCurrentPage] = useState(1);
  const [loadingEpisode, setLoadingEpisode] = useState<number | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [showEnglish, setShowEnglish] = useState(true);
  const [followAlong, setFollowAlong] = useState(true);
  const [notice, setNotice] = useState('');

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
  const totalPages = Math.max(1, Math.ceil(filteredEpisodes.length / episodesPerPage));
  const activePage = Math.min(currentPage, totalPages);
  const pageStart = (activePage - 1) * episodesPerPage;
  const paginatedEpisodes = filteredEpisodes.slice(
    pageStart,
    pageStart + episodesPerPage,
  );

  const goToPage = (page: number) => {
    setCurrentPage(Math.max(1, Math.min(page, totalPages)));
    window.requestAnimationFrame(() => {
      document.getElementById('library')?.scrollIntoView({
        behavior: 'smooth',
        block: 'start',
      });
    });
  };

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
    setLoadingEpisode(episode.number);
    setNotice('');
    try {
      const response = await fetch(`/data/episodes/episode-${episode.number}.json`);
      if (!response.ok) throw new Error(`Episode data returned ${response.status}`);
      const data = (await response.json()) as { segments: Segment[] };
      setSelectedEpisode({ ...episode, segments: data.segments });
      setView('studio');
      setCurrentTime(0);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch {
      setNotice(`Episode ${episode.number} is still being prepared. Please try again shortly.`);
    } finally {
      setLoadingEpisode(null);
    }
  };

  if (view === 'library') {
    return (
      <main className="library-page">
        <header className="site-header">
          <div className="site-header__inner">
            <button className="brand" aria-label="Écouter! home">
              <span className="brand-wordmark">Écouter<em aria-hidden="true">!</em></span>
            </button>
            <div className="privacy-pill"><span /> Private on this Mac</div>
          </div>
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
          <div className="library-catalog">
            <aside className="filter-rail" aria-label="Episode filters">
              <p className="learner-note">
                Episodes become progressively more challenging. New learners can start
                with the oldest and work their way forward.
              </p>
              <label className="search-field" htmlFor="episode-search">
                <Input
                  id="episode-search"
                  value={query}
                  onChange={(event) => {
                    setQuery(event.target.value);
                    setCurrentPage(1);
                  }}
                  placeholder="Search"
                  aria-label="Search episodes"
                />
                <Search size={17} />
              </label>
              <div className="filter-group">
                <strong>Thématique</strong>
                <label className="select-field">
                  <span className="sr-only">Episode theme</span>
                  <select
                    value={theme}
                    onChange={(event) => {
                      setTheme(event.target.value);
                      setCurrentPage(1);
                    }}
                    aria-label="Filter by theme"
                  >
                    <option value="all">Toutes les thématiques</option>
                    {themeRules.map(([themeName]) => (
                      <option key={themeName} value={themeName}>{themeName}</option>
                    ))}
                  </select>
                  <ChevronDown size={17} />
                </label>
              </div>
            </aside>

            <div className="episodes-area">
              <div className="catalog-toolbar">
                <label className="select-field order-field">
                  <span className="sr-only">Episode order</span>
                  <select
                    value={order}
                    onChange={(event) => {
                      setOrder(event.target.value as 'newest' | 'oldest');
                      setCurrentPage(1);
                    }}
                  >
                    <option value="newest">Newest first</option>
                    <option value="oldest">Oldest first</option>
                  </select>
                  <ChevronDown size={17} />
                </label>
              </div>

              <div className="episode-grid">
                {paginatedEpisodes.map((episode) => (
                  <button
                    type="button"
                    key={episode.number}
                    className="episode-card episode-card--ready"
                    onClick={() => void openEpisode(episode)}
                  >
                    <Cover episode={episode} />
                    <div className="episode-copy">
                      <h3><span>#{episode.number}</span> {episode.title}</h3>
                      <div className="episode-footer">
                        <span className="episode-topic">{episode.topic}</span>
                        <span>{loadingEpisode === episode.number ? 'Opening…' : episode.duration}</span>
                      </div>
                    </div>
                  </button>
                ))}
              </div>
              {filteredEpisodes.length > 0 && (
                <div className="pagination-shell">
                  <p className="pagination-meta">
                    Page <strong>{activePage}</strong> of {totalPages}
                    <span>·</span>
                    Episodes {pageStart + 1}–{Math.min(pageStart + episodesPerPage, filteredEpisodes.length)} of {filteredEpisodes.length}
                  </p>
                  <Pagination className="episode-pagination">
                    <PaginationContent>
                      <PaginationItem>
                        <Button
                          variant="ghost"
                          size="icon"
                          onClick={() => goToPage(activePage - 1)}
                          disabled={activePage === 1}
                          aria-label="Go to previous page"
                        >
                          <ArrowLeft />
                        </Button>
                      </PaginationItem>
                      {paginationPages(activePage, totalPages).map((page, index) => (
                        page === 'ellipsis' ? (
                          <PaginationItem key={`ellipsis-${index}`}>
                            <PaginationEllipsis />
                          </PaginationItem>
                        ) : (
                          <PaginationItem key={page}>
                            <Button
                              variant={page === activePage ? 'default' : 'ghost'}
                              size="icon"
                              className={page === activePage ? 'pagination-current' : undefined}
                              onClick={() => goToPage(page)}
                              aria-label={`Go to page ${page}`}
                              aria-current={page === activePage ? 'page' : undefined}
                            >
                              {page}
                            </Button>
                          </PaginationItem>
                        )
                      ))}
                      <PaginationItem>
                        <Button
                          variant="ghost"
                          size="icon"
                          onClick={() => goToPage(activePage + 1)}
                          disabled={activePage === totalPages}
                          aria-label="Go to next page"
                        >
                          <ArrowRight />
                        </Button>
                      </PaginationItem>
                    </PaginationContent>
                  </Pagination>
                </div>
              )}
              {filteredEpisodes.length === 0 && (
                <div className="empty-state"><Search /><h3>No episodes match that search.</h3><button onClick={() => { setQuery(''); setCurrentPage(1); }}>Clear search</button></div>
              )}
            </div>
          </div>
        </section>


        {notice && <button className="toast" onClick={() => setNotice('')}>{notice}<span>×</span></button>}
      </main>
    );
  }

  const segments = selectedEpisode.segments ?? [];

  return (
    <main className="studio-page">
      <audio
        ref={audioRef}
        src={selectedEpisode.audio}
        preload="metadata"
        onTimeUpdate={(event) => {
          const time = event.currentTarget.currentTime;
          setCurrentTime(time);
          window.localStorage.setItem(`clair-progress-${selectedEpisode.number}`, String(time));
        }}
        onLoadedMetadata={(event) => {
          setDuration(event.currentTarget.duration);
          const saved = Number(window.localStorage.getItem(`clair-progress-${selectedEpisode.number}`) || 0);
          if (saved > 0 && saved < event.currentTarget.duration - 3) seek(saved);
        }}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
      />

      <header className="studio-header">
        <button className="brand" onClick={() => setView('library')} aria-label="Back to library">
          <span className="brand-wordmark">Écouter<em aria-hidden="true">!</em></span>
        </button>
        <button className="back-library" onClick={() => setView('library')}><ArrowLeft /> All episodes</button>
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
          <div className="rail-tip"><Sparkles /><div><strong>A small habit</strong><p>Listen once without English, then switch it on only where you need it.</p></div></div>
        </aside>

        <section className="transcript-workspace">
          <div className="transcript-intro">
            <div><span className="section-label">INTERACTIVE TRANSCRIPT</span><h1>Episode transcript</h1></div>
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
                      {words.map((word) => {
                        const isCurrentWord = isActive && activeWord?.start === word.start;
                        return (
                          <button
                            key={`${segment.id}-${word.start}`}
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
                      {englishPhrases.map((phrase) => {
                        const isCurrentPhrase =
                          isActive &&
                          currentTime >= phrase.start &&
                          currentTime < phrase.end;
                        return (
                          <button
                            key={`${segment.id}-english-${phrase.start}`}
                            className={`english-phrase ${isCurrentPhrase ? 'english-phrase--active' : ''}`}
                            onClick={() => seek(phrase.start, true)}
                            title={`Play the matching French from ${formatTime(phrase.start)}`}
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
            <button onClick={() => seek(currentTime - 15)} aria-label="Back 15 seconds"><RotateCcw /><span>15</span></button>
            <button className="play-main" onClick={() => void togglePlayback()} aria-label={playing ? 'Pause' : 'Play'}>
              {playing ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
            </button>
            <button onClick={() => seek(currentTime + 30)} aria-label="Forward 30 seconds"><RotateCw /><span>30</span></button>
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
          <button
            aria-label="Next episode"
            disabled={selectedEpisode.number >= 199}
            onClick={() => {
              const next = episodes.find(
                (episode) => episode.number === selectedEpisode.number + 1,
              );
              if (next) void openEpisode(next);
            }}
          >
            <ArrowRight />
          </button>
        </div>
      </footer>
    </main>
  );
}
