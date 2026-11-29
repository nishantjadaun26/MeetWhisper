import React, { useEffect, useRef, useState, forwardRef, useImperativeHandle } from 'react';
import {
  Play,
  Pause,
  Volume2,
  VolumeX,
  RotateCcw,
  RotateCw,
  Maximize2
} from 'lucide-react';
import { formatTime } from '../utils/format';
import { getStoredToken } from '../services/api';

interface VideoPlayerProps {
  videoUrl: string;
  duration?: number;
  onTimeUpdate?: (currentTime: number) => void;
}

export interface VideoPlayerHandle {
  seekTo: (timeInSeconds: number) => void;
  play: () => void;
  pause: () => void;
}

export const VideoPlayer = forwardRef<VideoPlayerHandle, VideoPlayerProps>(
  ({ videoUrl, duration: initialDuration = 0, onTimeUpdate }, ref) => {
    const videoRef = useRef<HTMLVideoElement>(null);
    const containerRef = useRef<HTMLDivElement>(null);

    const [isPlaying, setIsPlaying] = useState(false);
    const [currentTime, setCurrentTime] = useState(0);
    const [duration, setDuration] = useState(initialDuration);
    const [playbackRate, setPlaybackRate] = useState(1);
    const [volume, setVolume] = useState(1);
    const [isMuted, setIsMuted] = useState(false);
    const [resolvedVideoUrl, setResolvedVideoUrl] = useState<string>(videoUrl);
    const [videoError, setVideoError] = useState<string | null>(null);

    useImperativeHandle(ref, () => ({
      seekTo: (timeInSeconds: number) => {
        if (videoRef.current) {
          videoRef.current.currentTime = timeInSeconds;
          videoRef.current.play().catch(() => {});
        }
      },
      play: () => videoRef.current?.play(),
      pause: () => videoRef.current?.pause(),
    }));

    useEffect(() => {
      let active = true;
      let objectUrl: string | null = null;
      setVideoError(null);
      setIsPlaying(false);
      if (videoRef.current) {
        videoRef.current.currentTime = 0;
      }

      const token = getStoredToken();
      if (!token) {
        setResolvedVideoUrl(videoUrl);
        return;
      }

      // Cross-origin <video> tags cannot send Authorization headers directly,
      // so fetch the media stream with Bearer auth into a Blob URL.
      (async () => {
        try {
          const res = await fetch(videoUrl, {
            credentials: 'include',
            headers: { Authorization: `Bearer ${token}` },
          });
          if (!res.ok) {
            throw new Error(`Failed to load video (${res.status})`);
          }
          const blob = await res.blob();
          objectUrl = URL.createObjectURL(blob);
          if (active) {
            setResolvedVideoUrl(objectUrl);
          } else {
            URL.revokeObjectURL(objectUrl);
          }
        } catch (err: any) {
          if (active) {
            setVideoError(err?.message || 'Unable to load video stream');
            setResolvedVideoUrl(videoUrl);
          }
        }
      })();

      return () => {
        active = false;
        if (objectUrl) {
          URL.revokeObjectURL(objectUrl);
        }
      };
    }, [videoUrl]);

    const handleLoadedMetadata = () => {
      if (videoRef.current) {
        const d = videoRef.current.duration;
        if (!isNaN(d) && d > 0) {
          setDuration(d);
        }
      }
    };

    const handleTimeUpdate = () => {
      if (videoRef.current) {
        const time = videoRef.current.currentTime;
        setCurrentTime(time);
        if (onTimeUpdate) {
          onTimeUpdate(time);
        }
      }
    };

    const togglePlayPause = () => {
      if (!videoRef.current) return;
      if (videoRef.current.paused) {
        videoRef.current.play().catch(() => {});
      } else {
        videoRef.current.pause();
      }
    };

    const handleSeek = (e: React.ChangeEvent<HTMLInputElement>) => {
      const nextTime = parseFloat(e.target.value);
      if (videoRef.current) {
        videoRef.current.currentTime = nextTime;
        setCurrentTime(nextTime);
        if (onTimeUpdate) {
          onTimeUpdate(nextTime);
        }
      }
    };

    const handleSkip = (seconds: number) => {
      if (videoRef.current) {
        const nextTime = Math.min(duration, Math.max(0, currentTime + seconds));
        videoRef.current.currentTime = nextTime;
        setCurrentTime(nextTime);
        if (onTimeUpdate) {
          onTimeUpdate(nextTime);
        }
      }
    };

    const handleSpeedChange = () => {
      const speeds = [1, 1.25, 1.5, 2];
      const nextIdx = (speeds.indexOf(playbackRate) + 1) % speeds.length;
      const nextSpeed = speeds[nextIdx];
      setPlaybackRate(nextSpeed);
      if (videoRef.current) {
        videoRef.current.playbackRate = nextSpeed;
      }
    };

    const toggleMute = () => {
      if (videoRef.current) {
        videoRef.current.muted = !isMuted;
        setIsMuted(!isMuted);
      }
    };

    const handleVolumeChange = (e: React.ChangeEvent<HTMLInputElement>) => {
      const newVol = parseFloat(e.target.value);
      setVolume(newVol);
      if (videoRef.current) {
        videoRef.current.volume = newVol;
        if (newVol > 0 && isMuted) {
          videoRef.current.muted = false;
          setIsMuted(false);
        }
      }
    };

    const toggleFullscreen = () => {
      if (!containerRef.current) return;
      if (document.fullscreenElement) {
        document.exitFullscreen().catch(() => {});
      } else {
        containerRef.current.requestFullscreen().catch(() => {});
      }
    };

    const progressPercent = duration > 0 ? (currentTime / duration) * 100 : 0;

    return (
      <div
        ref={containerRef}
        className="group relative flex flex-col overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--panel-bg)]"
      >
        {/* Video Canvas */}
        <div
          className="relative aspect-video w-full cursor-pointer bg-black flex items-center justify-center overflow-hidden"
          onClick={togglePlayPause}
        >
          <video
            ref={videoRef}
            src={resolvedVideoUrl}
            crossOrigin={resolvedVideoUrl.startsWith('blob:') ? undefined : 'use-credentials'}
            onLoadedMetadata={handleLoadedMetadata}
            onTimeUpdate={handleTimeUpdate}
            onPlay={() => setIsPlaying(true)}
            onPause={() => setIsPlaying(false)}
            onEnded={() => setIsPlaying(false)}
            onError={() => setVideoError((prev) => prev || 'Unable to play video in this browser')}
            className="h-full w-full object-contain"
            playsInline
          />

          {videoError && (
            <div className="absolute bottom-3 left-3 right-3 rounded-lg bg-black/75 px-3 py-1.5 text-center text-xs text-red-300">
              {videoError}
            </div>
          )}

          {/* Quick Play/Pause Overlay indicator on hover or pause */}
          {!isPlaying && (
            <div className="absolute inset-0 flex items-center justify-center bg-black/40 backdrop-blur-[1px]">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-white/10 text-[#F1EFFA] shadow-lg backdrop-blur-md transition hover:scale-110 hover:bg-white/20">
                <Play className="ml-0.5 h-5 w-5 fill-[#F1EFFA]" />
              </div>
            </div>
          )}
        </div>

        {/* Video Controls Bar */}
        <div className="flex flex-col space-y-2 p-3 bg-[var(--panel-bg)] border-t border-[var(--border)]">
          {/* Progress Slider */}
          <div className="relative flex items-center">
            <input
              type="range"
              min={0}
              max={duration || 100}
              step={0.1}
              value={currentTime}
              onChange={handleSeek}
              className="h-1 w-full cursor-pointer appearance-none rounded-full bg-[var(--border)] accent-[var(--accent-cyan)] focus:outline-none"
              style={{
                background: `linear-gradient(to right, var(--accent-cyan) ${progressPercent}%, var(--border) ${progressPercent}%)`,
              }}
            />
          </div>

          <div className="flex items-center justify-between">
            {/* Playback Transport Buttons */}
            <div className="flex items-center space-x-1">
              <button
                onClick={() => handleSkip(-5)}
                title="Rewind 5s"
                className="rounded p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>

              <button
                onClick={togglePlayPause}
                className="flex h-7 w-7 items-center justify-center rounded-md bg-[var(--subtle-fill)] text-[var(--text-primary)] hover:bg-[var(--card-hover-bg)] transition active:scale-95 border border-[var(--border)]"
              >
                {isPlaying ? (
                  <Pause className="h-3.5 w-3.5" />
                ) : (
                  <Play className="ml-0.5 h-3.5 w-3.5 fill-[var(--text-primary)]" />
                )}
              </button>

              <button
                onClick={() => handleSkip(5)}
                title="Forward 5s"
                className="rounded p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
              >
                <RotateCw className="h-3.5 w-3.5" />
              </button>

              {/* Time Indicator */}
              <div className="ml-2 font-mono text-[11px] text-[var(--text-secondary)]">
                <span className="text-[var(--accent-cyan)] font-medium">{formatTime(currentTime)}</span>
                <span className="text-[var(--border)] mx-1">/</span>
                <span>{formatTime(duration)}</span>
              </div>
            </div>

            {/* Right Controls: Speed, Volume, Fullscreen */}
            <div className="flex items-center space-x-3">
              {/* Playback Speed Pill */}
              <button
                onClick={handleSpeedChange}
                className="rounded border border-[var(--border)] bg-[var(--subtle-fill)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--accent-violet)] hover:text-[var(--text-primary)] hover:border-[var(--accent-violet)] transition"
              >
                {playbackRate}x
              </button>

              {/* Volume Slider & Toggle */}
              <div className="flex items-center space-x-1.5">
                <button
                  onClick={toggleMute}
                  className="rounded p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
                >
                  {isMuted || volume === 0 ? (
                    <VolumeX className="h-3.5 w-3.5" />
                  ) : (
                    <Volume2 className="h-3.5 w-3.5" />
                  )}
                </button>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={isMuted ? 0 : volume}
                  onChange={handleVolumeChange}
                  className="h-1 w-14 cursor-pointer appearance-none rounded-full bg-[var(--border)] accent-[var(--accent-cyan)] focus:outline-none"
                />
              </div>

              {/* Fullscreen Button */}
              <button
                onClick={toggleFullscreen}
                title="Toggle Fullscreen"
                className="rounded p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
              >
                <Maximize2 className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }
);
