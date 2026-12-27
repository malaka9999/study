import {useEffect, useId, useRef, useState, type FormEvent} from 'react';
import {
  ExternalLink,
  Maximize2,
  Minimize2,
  Pause,
  Play,
  RotateCcw,
  RotateCw,
  ShieldCheck,
  Smartphone,
  Tv,
  X,
} from 'lucide-react';

declare global {
  interface Window {
    YT?: {
      Player: new (
        el: HTMLElement | string,
        opts: {
          host?: string;
          videoId: string;
          playerVars?: Record<string, string | number>;
          events?: {
            onReady?: (e: {target: YTPlayer}) => void;
            onStateChange?: (e: {data: number; target: YTPlayer}) => void;
          };
        },
      ) => YTPlayer;
      PlayerState?: {
        ENDED: number;
        PLAYING: number;
        PAUSED: number;
      };
    };
    onYouTubeIframeAPIReady?: () => void;
  }
}

interface YTPlayer {
  playVideo: () => void;
  pauseVideo: () => void;
  seekTo: (seconds: number, allowSeekAhead: boolean) => void;
  setPlaybackRate: (rate: number) => void;
  setPlaybackQuality?: (suggestedQuality: string) => void;
  getCurrentTime: () => number;
  getDuration: () => number;
  destroy: () => void;
}

export function extractYouTubeVideoId(rawUrl: string): string | null {
  const url = rawUrl.trim();
  if (!url) return null;
  if (/^[A-Za-z0-9_-]{11}$/.test(url)) return url;

  const patterns = [
    /[?&]v=([A-Za-z0-9_-]{11})/,
    /youtu\.be\/([A-Za-z0-9_-]{11})/,
    /youtube\.com\/embed\/([A-Za-z0-9_-]{11})/,
    /youtube\.com\/live\/([A-Za-z0-9_-]{11})/,
    /youtube\.com\/shorts\/([A-Za-z0-9_-]{11})/,
    /youtube\.com\/v\/([A-Za-z0-9_-]{11})/,
  ];
  for (const pat of patterns) {
    const m = url.match(pat);
    if (m?.[1]) return m[1];
  }
  return null;
}

function formatTime(sec: number): string {
  const s = Math.max(0, Math.floor(sec || 0));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
  return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
}

const SPEED_OPTIONS = [0.75, 1, 1.25, 1.5, 1.75, 2] as const;
const QUALITY_OPTIONS = [
  {value: 'default', label: 'Auto'},
  {value: 'small', label: '240p (Save Data)'},
  {value: 'medium', label: '360p (Save Data)'},
  {value: 'large', label: '480p'},
  {value: 'hd720', label: '720p HD'},
] as const;

let ytApiPromise: Promise<void> | null = null;
function loadYouTubeApi(): Promise<void> {
  if (typeof window === 'undefined') return Promise.resolve();
  if (window.YT?.Player) return Promise.resolve();
  if (ytApiPromise) return ytApiPromise;

  ytApiPromise = new Promise<void>((resolve) => {
    const prev = window.onYouTubeIframeAPIReady;
    window.onYouTubeIframeAPIReady = () => {
      prev?.();
      resolve();
    };
    const existing = document.querySelector('script[src="https://www.youtube.com/iframe_api"]');
    if (!existing) {
      const tag = document.createElement('script');
      tag.src = 'https://www.youtube.com/iframe_api';
      tag.async = true;
      document.head.appendChild(tag);
    }
  });
  return ytApiPromise;
}

interface YouTubeFocusPlayerProps {
  externalUrl?: string;
  externalTitle?: string;
  externalTrigger?: number;
}

export function YouTubeFocusPlayer({
  externalUrl = '',
  externalTitle = '',
  externalTrigger = 0,
}: YouTubeFocusPlayerProps) {
  const playerMountId = useId().replace(/:/g, '_');
  const stageRef = useRef<HTMLDivElement | null>(null);
  const playerRef = useRef<YTPlayer | null>(null);

  const [urlInput, setUrlInput] = useState(externalUrl);
  const [videoId, setVideoId] = useState<string | null>(() => extractYouTubeVideoId(externalUrl));
  const [videoTitle, setVideoTitle] = useState(externalTitle || 'Class Recording Focus Player');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [speed, setSpeed] = useState<number>(1);
  const [quality, setQuality] = useState<string>('medium');
  const [isPlaying, setIsPlaying] = useState(false);
  const [ended, setEnded] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [isFullscreen, setIsFullscreen] = useState(false);

  useEffect(() => {
    if (!externalUrl) return;
    setUrlInput(externalUrl);
    const id = extractYouTubeVideoId(externalUrl);
    if (id) {
      setVideoId(id);
      setVideoTitle(externalTitle || 'Class Recording');
      setErrorMsg(null);
      setEnded(false);
    } else {
      setErrorMsg('Please enter a valid YouTube link (watch, youtu.be, live, or shorts).');
    }
  }, [externalUrl, externalTitle, externalTrigger]);

  useEffect(() => {
    if (!videoId) return;
    let active = true;

    const setup = async () => {
      await loadYouTubeApi();
      if (!active || !window.YT?.Player) return;
      const host = document.getElementById(playerMountId);
      if (!host) return;
      host.innerHTML = '';
      const targetEl = document.createElement('div');
      host.appendChild(targetEl);

      playerRef.current?.destroy();
      // Always use standard www.youtube.com host (not youtube-nocookie.com) so mobile ISP YouTube data packs zero-rate traffic cleanly.
      playerRef.current = new window.YT.Player(targetEl, {
        host: 'https://www.youtube.com',
        videoId,
        playerVars: {
          autoplay: 1,
          rel: 0,
          modestbranding: 1,
          iv_load_policy: 3,
          playsinline: 1,
          controls: 0,
          fs: 0,
        },
        events: {
          onReady: (ev) => {
            if (!active) return;
            ev.target.setPlaybackRate(speed);
            if (quality !== 'default') {
              ev.target.setPlaybackQuality?.(quality);
            }
            setDuration(ev.target.getDuration() || 0);
            setEnded(false);
          },
          onStateChange: (ev) => {
            if (!active) return;
            const PS = window.YT?.PlayerState;
            if (ev.data === (PS?.PLAYING ?? 1)) {
              setIsPlaying(true);
              setEnded(false);
              setDuration(ev.target.getDuration() || 0);
            } else if (ev.data === (PS?.PAUSED ?? 2)) {
              setIsPlaying(false);
            } else if (ev.data === (PS?.ENDED ?? 0)) {
              setIsPlaying(false);
              setEnded(true);
            }
          },
        },
      });
    };

    void setup();

    return () => {
      active = false;
      playerRef.current?.destroy();
      playerRef.current = null;
    };
    // Intentionally re-init only when videoId changes; speed & quality updates use player API methods directly
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [videoId, playerMountId]);

  useEffect(() => {
    if (!videoId) return;
    const timer = window.setInterval(() => {
      const p = playerRef.current;
      if (!p) return;
      try {
        const cur = p.getCurrentTime?.() || 0;
        const dur = p.getDuration?.() || 0;
        setCurrentTime(cur);
        if (dur > 0) setDuration(dur);
      } catch {
        // Ignore transient player state
      }
    }, 350);
    return () => window.clearInterval(timer);
  }, [videoId]);

  useEffect(() => {
    const onFs = () => setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener('fullscreenchange', onFs);
    return () => document.removeEventListener('fullscreenchange', onFs);
  }, []);

  const handleLoadUrl = (e: FormEvent) => {
    e.preventDefault();
    const id = extractYouTubeVideoId(urlInput);
    if (!id) {
      setErrorMsg('Invalid YouTube URL. Paste a valid youtube.com or youtu.be link.');
      return;
    }
    setErrorMsg(null);
    setEnded(false);
    setVideoTitle('Class Recording');
    setVideoId(id);
  };

  const handleTogglePlay = () => {
    const p = playerRef.current;
    if (!p) return;
    if (ended) {
      p.seekTo(0, true);
      p.playVideo();
      setEnded(false);
      return;
    }
    if (isPlaying) {
      p.pauseVideo();
    } else {
      p.playVideo();
    }
  };

  const handleSkip = (deltaSeconds: number) => {
    const p = playerRef.current;
    if (!p) return;
    const cur = p.getCurrentTime?.() || 0;
    const dur = p.getDuration?.() || duration || 0;
    const next = dur > 0 ? Math.min(dur, Math.max(0, cur + deltaSeconds)) : Math.max(0, cur + deltaSeconds);
    p.seekTo(next, true);
    setCurrentTime(next);
    setEnded(false);
  };

  const handleSpeed = (rate: number) => {
    setSpeed(rate);
    playerRef.current?.setPlaybackRate?.(rate);
  };

  const handleQuality = (q: string) => {
    setQuality(q);
    playerRef.current?.setPlaybackQuality?.(q);
  };

  const handleSeek = (val: number) => {
    const p = playerRef.current;
    if (!p) return;
    p.seekTo(val, true);
    setCurrentTime(val);
    setEnded(false);
  };

  const handleFullscreen = () => {
    const el = stageRef.current;
    if (!el) return;
    if (document.fullscreenElement) {
      void document.exitFullscreen();
    } else {
      void el.requestFullscreen();
    }
  };

  return (
    <section
      ref={stageRef}
      className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-4 sm:p-5 card-shadow space-y-3.5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#EFF6FF] text-[#2563EB]">
            <Tv className="h-4 w-4" />
          </span>
          <div>
            <h2 className="text-sm font-bold text-[#1E293B]">
              Distraction-Free Class Recording Player
            </h2>
            <p className="text-[11px] text-[#64748B]">
              Streams via official <code className="font-mono">youtube.com</code> (YouTube Data Pack compatible, zero suggested videos).
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-lg border border-[#DBEAFE] bg-[#EFF6FF] px-2.5 py-1 text-[11px] font-bold text-[#2563EB]">
            <Smartphone className="h-3.5 w-3.5" />
            YouTube Data Pack Ready
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-lg border border-[#DBEAFE] bg-[#EFF6FF] px-2.5 py-1 text-[11px] font-bold text-[#2563EB]">
            <ShieldCheck className="h-3.5 w-3.5" />
            Focus Lock · Up to 2x
          </span>
        </div>
      </div>

      <form onSubmit={handleLoadUrl} className="flex flex-wrap items-center gap-2">
        <input
          type="text"
          value={urlInput}
          onChange={(e) => setUrlInput(e.target.value)}
          placeholder="Paste YouTube recording link (https://www.youtube.com/watch?v=... or https://youtu.be/...)"
          className="min-w-[240px] flex-1 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3.5 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
        />
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded-xl bg-[#2563EB] px-4 py-2 text-xs font-bold text-[#FFFFFF] hover:bg-[#1D4ED8]"
        >
          <Play className="h-3.5 w-3.5" />
          Play Recording
        </button>
        {videoId && (
          <>
            <a
              href={`https://m.youtube.com/watch?v=${videoId}`}
              target="_blank"
              rel="noreferrer"
              title="Open directly on m.youtube.com if your teacher disabled embedding or ISP pack requires direct YouTube domain"
              className="inline-flex items-center gap-1 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-xs font-semibold text-[#2563EB] hover:bg-[#EFF6FF]"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Direct m.youtube.com
            </a>
            <button
              type="button"
              onClick={() => {
                playerRef.current?.destroy();
                playerRef.current = null;
                setVideoId(null);
                setIsPlaying(false);
                setEnded(false);
                setCurrentTime(0);
                setDuration(0);
              }}
              className="inline-flex items-center gap-1 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-xs font-semibold text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
            >
              <X className="h-3.5 w-3.5" />
              Close Player
            </button>
          </>
        )}
      </form>

      {errorMsg && (
        <div className="rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-xs font-semibold text-[#EF4444]">
          {errorMsg}
        </div>
      )}

      {videoId && (
        <div className="space-y-3">
          <div className="relative aspect-video w-full overflow-hidden rounded-2xl border border-[#DBEAFE] bg-[#000000]">
            <div id={playerMountId} className="h-full w-full [&>iframe]:h-full [&>iframe]:w-full" />

            {/* Shield overlay when video ends so YouTube related-video cards cannot distract the student */}
            {ended && (
              <div className="absolute inset-0 z-20 flex flex-col items-center justify-center gap-3 bg-[#000000]/92 p-4 text-center">
                <p className="text-base font-bold text-[#FFFFFF]">Recording Finished — Great Focus!</p>
                <p className="text-xs text-[#A1A1AA]">
                  Suggested videos are hidden to keep your A/L study flow uninterrupted.
                </p>
                <button
                  type="button"
                  onClick={handleTogglePlay}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#2563EB] px-4 py-2 text-xs font-bold text-[#FFFFFF] hover:bg-[#1D4ED8]"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Watch Recording Again
                </button>
              </div>
            )}
          </div>

          {/* Custom Distraction-Free Transport, Skip (-30/-10/+10/+30), Speed (0.75x–2x) & Data Saver Bar */}
          <div className="rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] p-3 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-bold text-[#1E293B] truncate">{videoTitle}</span>
              <span className="font-mono font-semibold text-[#64748B] tabular-nums">
                {formatTime(currentTime)} / {formatTime(duration)}
              </span>
            </div>

            <input
              type="range"
              min={0}
              max={Math.max(1, Math.floor(duration))}
              value={Math.min(Math.floor(currentTime), Math.max(1, Math.floor(duration)))}
              onChange={(e) => handleSeek(Number(e.target.value))}
              className="h-1.5 w-full cursor-pointer accent-[#2563EB]"
              aria-label="Seek recording timeline"
            />

            <div className="flex flex-wrap items-center justify-between gap-2">
              {/* Play/Pause & Skip Controls */}
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  onClick={handleTogglePlay}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#2563EB] px-3 py-1.5 text-xs font-bold text-[#FFFFFF] hover:bg-[#1D4ED8]"
                >
                  {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                  {isPlaying ? 'Pause' : 'Play'}
                </button>
                {([-30, -10, 10, 30] as const).map((delta) => (
                  <button
                    key={delta}
                    type="button"
                    onClick={() => handleSkip(delta)}
                    className="inline-flex items-center gap-1 rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-2.5 py-1.5 text-xs font-bold text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                  >
                    {delta < 0 ? <RotateCcw className="h-3 w-3" /> : <RotateCw className="h-3 w-3" />}
                    {delta > 0 ? `+${delta}s` : `${delta}s`}
                  </button>
                ))}
              </div>

              {/* Speed Controls (including 2x), Data Saver Quality + Fullscreen */}
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] font-bold text-[#64748B] mr-0.5">Speed:</span>
                {SPEED_OPTIONS.map((rate) => {
                  const active = speed === rate;
                  return (
                    <button
                      key={rate}
                      type="button"
                      onClick={() => handleSpeed(rate)}
                      className={`rounded-lg px-2 py-1 text-xs font-bold tabular-nums transition-colors ${
                        active
                          ? 'bg-[#2563EB] text-[#FFFFFF]'
                          : 'border border-[#DBEAFE] bg-[#FFFFFF] text-[#1E293B] hover:bg-[#EFF6FF]'
                      }`}
                    >
                      {rate}x
                    </button>
                  );
                })}
                <select
                  value={quality}
                  onChange={(e) => handleQuality(e.target.value)}
                  className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-2 py-1 text-xs font-bold text-[#1E293B]"
                  title="Mobile Data Saver Quality"
                >
                  {QUALITY_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={handleFullscreen}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-2.5 py-1.5 text-xs font-bold text-[#1E293B] hover:bg-[#EFF6FF]"
                  title={isFullscreen ? 'Exit Fullscreen' : 'Fullscreen'}
                >
                  {isFullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
                  {isFullscreen ? 'Exit' : 'Fullscreen'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
