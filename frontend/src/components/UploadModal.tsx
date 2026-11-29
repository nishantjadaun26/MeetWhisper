import React, { useState, useRef, useEffect } from 'react';
import { uploadMeetingAudio, subscribeJobProgress, cancelJob } from '../services/api';
import { JobProgress } from '../types/meeting';
import {
  UploadCloud,
  X,
  CheckCircle2,
  AlertCircle,
  Loader2,
  GitBranch,
  FileText,
  Layers,
  Video,
  Music,
  Mic,
  Monitor,
  Square,
  Pause,
  Play,
  RotateCcw
} from 'lucide-react';

interface UploadModalProps {
  isOpen: boolean;
  onClose: () => void;
  onUploadSuccess: (meetingId: string) => void;
}

const STAGE_ORDER = ['queued', 'normalizing', 'transcribing', 'chunking', 'extracting_graph', 'completed'];

const STAGE_LABELS: Record<string, string> = {
  queued: 'Queued',
  normalizing: 'Normalizing media & extracting audio (16kHz PCM WAV)',
  transcribing: 'Transcribing speech & labeling speakers',
  chunking: 'Detecting semantic topic boundaries',
  extracting_graph: 'Synthesizing intelligence & validating graph',
  completed: 'Processing complete',
  failed: 'Processing failed',
};

export const UploadModal: React.FC<UploadModalProps> = ({
  isOpen,
  onClose,
  onUploadSuccess,
}) => {
  const [inputMode, setInputMode] = useState<'upload' | 'record'>('upload');
  const [recordSource, setRecordSource] = useState<'mic' | 'tab'>('mic');
  const [recordState, setRecordState] = useState<'idle' | 'recording' | 'paused' | 'stopped'>('idle');
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [audioLevel, setAudioLevel] = useState(0);
  const [recordedBlob, setRecordedBlob] = useState<Blob | null>(null);
  const [recordedUrl, setRecordedUrl] = useState<string | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [outputMode, setOutputMode] = useState<'flowchart' | 'notes' | 'both'>('both');
  const [isUploading, setIsUploading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [jobProgress, setJobProgress] = useState<JobProgress | null>(null);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const unsubscribeRef = useRef<(() => void) | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const timerRef = useRef<number | null>(null);
  const rafRef = useRef<number | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);

  const cleanupRecordingResources = () => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((t) => t.stop());
      mediaStreamRef.current = null;
    }
    setAudioLevel(0);
  };

  useEffect(() => {
    if (!isOpen) {
      cleanupRecordingResources();
    }
    return () => {
      cleanupRecordingResources();
    };
  }, [isOpen]);

  if (!isOpen) return null;

  const isVideoFile = (f: File | null) => {
    if (!f) return false;
    return f.type.startsWith('video/') || /\.(mp4|webm|mov|mkv|avi|m4v)$/i.test(f.name);
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const selected = e.target.files[0];
      setFile(selected);
      if (!title) {
        setTitle(selected.name.replace(/\.[^/.]+$/, '').replace(/_/g, ' '));
      }
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      const dropped = e.dataTransfer.files[0];
      setFile(dropped);
      if (!title) {
        setTitle(dropped.name.replace(/\.[^/.]+$/, '').replace(/_/g, ' '));
      }
    }
  };

  const startLevelMeter = (stream: MediaStream) => {
    try {
      const ctx = new AudioContext();
      audioCtxRef.current = ctx;
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      source.connect(analyser);
      const data = new Uint8Array(analyser.frequencyBinCount);
      const tick = () => {
        analyser.getByteFrequencyData(data);
        const avg = data.reduce((a, b) => a + b, 0) / data.length;
        setAudioLevel(Math.min(100, Math.round((avg / 128) * 100)));
        rafRef.current = requestAnimationFrame(tick);
      };
      rafRef.current = requestAnimationFrame(tick);
    } catch {
      // Ignore Web Audio API errors in restricted environments
    }
  };

  const handleStartRecording = async () => {
    setErrorMessage(null);
    if (!navigator.mediaDevices || typeof MediaRecorder === 'undefined') {
      setErrorMessage('In-browser audio recording is not supported in this browser.');
      return;
    }

    try {
      let stream: MediaStream;
      if (recordSource === 'tab') {
        const displayStream = await navigator.mediaDevices.getDisplayMedia({
          audio: true,
          video: true,
        });
        const audioTracks = displayStream.getAudioTracks();
        if (audioTracks.length === 0) {
          displayStream.getTracks().forEach((t) => t.stop());
          setErrorMessage('No audio track was shared. Please enable "Share tab audio" when selecting a tab.');
          return;
        }
        displayStream.getVideoTracks().forEach((t) => t.stop());
        stream = new MediaStream(audioTracks);
      } else {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      }

      mediaStreamRef.current = stream;
      chunksRef.current = [];
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : 'audio/webm';
      const recorder = new MediaRecorder(stream, { mimeType });
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) chunksRef.current.push(e.data);
      };

      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: mimeType });
        setRecordedBlob(blob);
        if (recordedUrl) URL.revokeObjectURL(recordedUrl);
        setRecordedUrl(URL.createObjectURL(blob));
        setRecordState('stopped');
        cleanupRecordingResources();
        if (!title) {
          setTitle(`Live Recording ${new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`);
        }
      };

      recorder.start(250);
      setRecordSeconds(0);
      setRecordState('recording');
      startLevelMeter(stream);
      timerRef.current = window.setInterval(() => {
        setRecordSeconds((s) => s + 1);
      }, 1000);
    } catch (err: any) {
      cleanupRecordingResources();
      if (err?.name === 'NotAllowedError') {
        setErrorMessage('Microphone or screen audio permission was denied.');
      } else if (err?.name === 'NotFoundError') {
        setErrorMessage('No microphone device was found.');
      } else {
        setErrorMessage(err?.message || 'Failed to start recording.');
      }
    }
  };

  const handlePauseResumeRecording = () => {
    const rec = mediaRecorderRef.current;
    if (!rec) return;
    if (recordState === 'recording' && rec.state === 'recording') {
      rec.pause();
      if (timerRef.current) {
        window.clearInterval(timerRef.current);
        timerRef.current = null;
      }
      setRecordState('paused');
    } else if (recordState === 'paused' && rec.state === 'paused') {
      rec.resume();
      timerRef.current = window.setInterval(() => {
        setRecordSeconds((s) => s + 1);
      }, 1000);
      setRecordState('recording');
    }
  };

  const handleStopRecording = () => {
    const rec = mediaRecorderRef.current;
    if (rec && rec.state !== 'inactive') {
      rec.stop();
    }
  };

  const handleResetRecording = () => {
    if (recordedUrl) URL.revokeObjectURL(recordedUrl);
    setRecordedBlob(null);
    setRecordedUrl(null);
    setRecordSeconds(0);
    setRecordState('idle');
    setErrorMessage(null);
  };

  const formatTimer = (sec: number) => {
    const m = Math.floor(sec / 60).toString().padStart(2, '0');
    const s = (sec % 60).toString().padStart(2, '0');
    return `${m}:${s}`;
  };

  const handleStartUpload = async () => {
    const uploadTarget: File | null =
      inputMode === 'record' && recordedBlob
        ? new File([recordedBlob], `live_recording_${Date.now()}.webm`, {
            type: recordedBlob.type || 'audio/webm',
          })
        : file;
    if (!uploadTarget) return;

    setIsUploading(true);
    setErrorMessage(null);

    try {
      const result = await uploadMeetingAudio(uploadTarget, title, outputMode);
      const { meeting_id, job_id } = result;
      setActiveJobId(job_id);

      unsubscribeRef.current = subscribeJobProgress(
        job_id,
        (progress) => {
          setJobProgress(progress);
          if (progress.status === 'completed') {
            setActiveJobId(null);
            setTimeout(() => {
              onUploadSuccess(meeting_id);
              onClose();
            }, 1000);
          } else if (progress.status === 'failed' || progress.status === 'cancelled') {
            setActiveJobId(null);
            setErrorMessage(progress.error_message || (progress.status === 'cancelled' ? 'Processing cancelled' : 'Processing failed'));
            setIsUploading(false);
          }
        },
        (err: any) => {
          console.error('Job status tracking error', err);
          setActiveJobId(null);
          setErrorMessage(err?.message || 'Lost connection while checking processing status');
          setIsUploading(false);
        }
      );
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to upload media');
      setIsUploading(false);
    }
  };

  const handleCancelJob = async () => {
    if (!activeJobId) return;
    try {
      await cancelJob(activeJobId);
      unsubscribeRef.current?.();
      unsubscribeRef.current = null;
      setActiveJobId(null);
      setIsUploading(false);
      setErrorMessage('Processing cancelled.');
    } catch (err: any) {
      setErrorMessage(err.message || 'Could not cancel job');
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-md p-4 animate-fade">
      <div className="relative w-full max-w-md rounded-2xl border border-[var(--border)] bg-[var(--panel-bg)] p-6 shadow-2xl animate-slide-up text-[var(--text-primary)]">
        {/* Close Button */}
        {!isUploading && (
          <button
            onClick={onClose}
            className="absolute right-4 top-4 text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
          >
            <X className="h-4 w-4" />
          </button>
        )}

        <h2 className="text-base font-semibold text-[var(--text-primary)] mb-1">Upload Recording or Video</h2>
        <p className="text-xs text-[var(--text-secondary)] mb-5">
          Process speech or video into verified summaries, structured notes & validated flowcharts.
        </p>

        {!isUploading ? (
          <div className="space-y-4">
            {/* Input Source Switcher */}
            <div className="grid grid-cols-2 gap-1 rounded-xl border border-[var(--border)] bg-[var(--subtle-fill)] p-1 font-mono text-xs">
              <button
                type="button"
                onClick={() => {
                  setInputMode('upload');
                  setErrorMessage(null);
                }}
                className={`flex items-center justify-center space-x-1.5 rounded-lg py-1.5 transition ${
                  inputMode === 'upload'
                    ? 'bg-[var(--card-hover-bg)] text-[var(--text-primary)] border border-[var(--accent-violet)]/40'
                    : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                }`}
              >
                <UploadCloud className="h-3.5 w-3.5" />
                <span>Upload File</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setInputMode('record');
                  setErrorMessage(null);
                }}
                className={`flex items-center justify-center space-x-1.5 rounded-lg py-1.5 transition ${
                  inputMode === 'record'
                    ? 'bg-[var(--card-hover-bg)] text-[var(--accent-cyan)] border border-[var(--accent-cyan)]/40'
                    : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                }`}
              >
                <Mic className="h-3.5 w-3.5" />
                <span>Record Live</span>
              </button>
            </div>

            {inputMode === 'upload' ? (
              /* Dropzone */
              <div
                onDragOver={(e) => e.preventDefault()}
                onDrop={handleDrop}
                onClick={() => fileInputRef.current?.click()}
                className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--border)] bg-[var(--subtle-fill)] p-6 text-center transition hover:border-[var(--accent-violet)] hover:bg-[var(--card-hover-bg)] cursor-pointer"
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".mp3,.wav,.m4a,.mp4,.webm,.mov,.mkv,.avi,.ogg,.flac,.aac"
                  onChange={handleFileChange}
                  className="hidden"
                />
                <div className="flex items-center space-x-2 text-[var(--accent-violet)] mb-2">
                  {file ? (
                    isVideoFile(file) ? <Video className="h-6 w-6 text-[var(--accent-cyan)]" /> : <Music className="h-6 w-6 text-[var(--accent-violet)]" />
                  ) : (
                    <UploadCloud className="h-6 w-6" />
                  )}
                </div>
                <p className="text-xs font-medium text-[var(--text-primary)] truncate max-w-xs">
                  {file ? file.name : 'Choose file or drag & drop'}
                </p>
                <p className="text-[11px] font-mono text-[var(--text-secondary)] mt-1">
                  .mp3 · .wav · .mp4 · .mov · .webm
                </p>
              </div>
            ) : (
              /* Live Recorder */
              <div className="rounded-xl border border-[var(--border)] bg-[var(--subtle-fill)] p-4 space-y-3">
                {recordState === 'idle' && (
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      onClick={() => setRecordSource('mic')}
                      className={`flex items-center justify-center space-x-1.5 rounded-lg border py-2 text-xs font-mono transition ${
                        recordSource === 'mic'
                          ? 'border-[var(--accent-cyan)] bg-[var(--accent-cyan)]/10 text-[var(--text-primary)]'
                          : 'border-[var(--border)] text-[var(--text-secondary)]'
                      }`}
                    >
                      <Mic className="h-3.5 w-3.5" />
                      <span>Microphone</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => setRecordSource('tab')}
                      className={`flex items-center justify-center space-x-1.5 rounded-lg border py-2 text-xs font-mono transition ${
                        recordSource === 'tab'
                          ? 'border-[var(--accent-violet)] bg-[var(--accent-violet)]/10 text-[var(--text-primary)]'
                          : 'border-[var(--border)] text-[var(--text-secondary)]'
                      }`}
                    >
                      <Monitor className="h-3.5 w-3.5" />
                      <span>Tab / Screen</span>
                    </button>
                  </div>
                )}

                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-2">
                    <span
                      className={`h-2.5 w-2.5 rounded-full ${
                        recordState === 'recording'
                          ? 'bg-red-500 animate-pulse'
                          : recordState === 'paused'
                          ? 'bg-amber-400'
                          : 'bg-[var(--text-secondary)]/40'
                      }`}
                    />
                    <span className="font-mono text-sm font-semibold text-[var(--text-primary)]">
                      {formatTimer(recordSeconds)}
                    </span>
                  </div>
                  <div className="h-2 w-32 overflow-hidden rounded-full bg-[var(--border)]">
                    <div
                      className="h-full bg-[var(--accent-cyan)] transition-all duration-75"
                      style={{ width: `${audioLevel}%` }}
                    />
                  </div>
                </div>

                {recordState === 'stopped' && recordedUrl ? (
                  <div className="space-y-2">
                    <audio controls src={recordedUrl} className="w-full h-9" />
                    <button
                      type="button"
                      onClick={handleResetRecording}
                      className="inline-flex items-center space-x-1 text-[11px] font-mono text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    >
                      <RotateCcw className="h-3 w-3" />
                      <span>Discard & re-record</span>
                    </button>
                  </div>
                ) : (
                  <div className="flex items-center justify-center space-x-2 pt-1">
                    {recordState === 'idle' ? (
                      <button
                        type="button"
                        onClick={handleStartRecording}
                        className="flex items-center space-x-1.5 rounded-lg bg-red-500/20 border border-red-500/40 px-4 py-1.5 text-xs font-mono text-red-400 hover:bg-red-500/30 transition"
                      >
                        <Mic className="h-3.5 w-3.5" />
                        <span>Start Recording</span>
                      </button>
                    ) : (
                      <>
                        <button
                          type="button"
                          onClick={handlePauseResumeRecording}
                          className="flex items-center space-x-1 rounded-lg border border-[var(--border)] bg-[var(--panel-bg)] px-3 py-1.5 text-xs font-mono text-[var(--text-primary)]"
                        >
                          {recordState === 'recording' ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                          <span>{recordState === 'recording' ? 'Pause' : 'Resume'}</span>
                        </button>
                        <button
                          type="button"
                          onClick={handleStopRecording}
                          className="flex items-center space-x-1 rounded-lg bg-red-500/20 border border-red-500/40 px-3 py-1.5 text-xs font-mono text-red-400"
                        >
                          <Square className="h-3.5 w-3.5" />
                          <span>Stop</span>
                        </button>
                      </>
                    )}
                  </div>
                )}
              </div>
            )}

            {/* Output Choice Selector */}
            <div>
              <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1.5 font-mono">
                Choose Output Mode
              </label>
              <div className="grid grid-cols-3 gap-2">
                <button
                  type="button"
                  onClick={() => setOutputMode('notes')}
                  className={`flex flex-col items-center justify-center rounded-lg border p-2.5 text-center transition ${
                    outputMode === 'notes'
                      ? 'border-[var(--accent-cyan)] bg-[var(--accent-cyan)]/10 text-[var(--text-primary)] shadow-sm'
                      : 'border-[var(--border)] bg-[var(--subtle-fill)] text-[var(--text-secondary)] hover:border-[var(--accent-violet)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  <FileText className="h-4 w-4 mb-1 text-[var(--accent-cyan)]" />
                  <span className="text-[11px] font-semibold">Notes Only</span>
                  <span className="text-[9px] text-[var(--text-secondary)]">Summary & tasks</span>
                </button>

                <button
                  type="button"
                  onClick={() => setOutputMode('flowchart')}
                  className={`flex flex-col items-center justify-center rounded-lg border p-2.5 text-center transition ${
                    outputMode === 'flowchart'
                      ? 'border-[var(--accent-violet)] bg-[var(--accent-violet)]/10 text-[var(--text-primary)] shadow-sm'
                      : 'border-[var(--border)] bg-[var(--subtle-fill)] text-[var(--text-secondary)] hover:border-[var(--accent-violet)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  <GitBranch className="h-4 w-4 mb-1 text-[var(--accent-violet)]" />
                  <span className="text-[11px] font-semibold">Flowchart</span>
                  <span className="text-[9px] text-[var(--text-secondary)]">Decision graph</span>
                </button>

                <button
                  type="button"
                  onClick={() => setOutputMode('both')}
                  className={`flex flex-col items-center justify-center rounded-lg border p-2.5 text-center transition ${
                    outputMode === 'both'
                      ? 'border-[var(--accent-violet)] bg-[var(--accent-violet)]/10 text-[var(--text-primary)] shadow-sm'
                      : 'border-[var(--border)] bg-[var(--subtle-fill)] text-[var(--text-secondary)] hover:border-[var(--accent-violet)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  <Layers className="h-4 w-4 mb-1 text-[var(--accent-violet)]" />
                  <span className="text-[11px] font-semibold">Both</span>
                  <span className="text-[9px] text-[var(--text-secondary)]">Complete suite</span>
                </button>
              </div>
            </div>

            {/* Title Input */}
            <div>
              <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1 font-mono">
                Title (Optional)
              </label>
              <input
                type="text"
                placeholder="e.g. Q4 Architecture Review"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full rounded-md border border-[var(--border)] bg-[var(--input-bg)] px-3 py-1.5 text-xs text-[var(--text-primary)] placeholder-[var(--text-secondary)]/40 transition focus:border-[var(--accent-violet)] focus:outline-none font-mono"
              />
            </div>

            {errorMessage && (
              <div className="flex items-center space-x-2 rounded-md border border-red-500/20 bg-red-950/20 p-2.5 text-xs text-red-400">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{errorMessage}</span>
              </div>
            )}

            <p className="rounded-lg border border-[var(--border)] bg-[var(--subtle-fill)] px-3 py-2 text-[10px] leading-relaxed text-[var(--text-secondary)]">
              Recording consent: Please ensure all participants have consented to being recorded and transcribed before uploading or recording audio.
            </p>

            {/* Actions */}
            <div className="flex justify-end space-x-2 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-md px-3 py-1.5 text-xs font-medium text-[#B3AFCB] hover:text-[#F1EFFA] transition font-mono"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleStartUpload}
                disabled={(inputMode === 'upload' && !file) || (inputMode === 'record' && !recordedBlob)}
                className="btn-gradient !h-9 !px-4 !text-xs disabled:opacity-40"
              >
                Process Recording
              </button>
            </div>
          </div>
        ) : (
          /* Live Progress SSE Tracker */
          <div className="space-y-4 py-3 animate-fade">
            <div className="flex items-center justify-between">
              <div className="flex items-center space-x-2">
                <Loader2 className="h-3.5 w-3.5 animate-spin text-[#67E8F9]" />
                <span className="text-xs font-medium text-[#F1EFFA]">
                  {jobProgress ? STAGE_LABELS[jobProgress.status] || jobProgress.status : 'Initializing...'}
                </span>
              </div>
              <span className="font-mono text-xs text-[#67E8F9]">
                {jobProgress?.progress_percent || 0}%
              </span>
            </div>

            {/* Progress bar */}
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#2E2B45]">
              <div
                className="h-full bg-[#67E8F9] transition-all duration-300 ease-out"
                style={{ width: `${jobProgress?.progress_percent || 0}%` }}
              />
            </div>

            {/* Stage Stepper */}
            <div className="space-y-1.5 pt-2">
              {STAGE_ORDER.slice(1, -1).map((stage) => {
                const isDone =
                  jobProgress &&
                  STAGE_ORDER.indexOf(jobProgress.status) > STAGE_ORDER.indexOf(stage);
                const isCurrent = jobProgress?.status === stage;

                return (
                  <div
                    key={stage}
                    className={`flex items-center justify-between rounded-md px-2.5 py-1.5 text-xs transition ${
                      isCurrent
                        ? 'text-[#F1EFFA] font-medium bg-white/[0.04]'
                        : isDone
                        ? 'text-[#B3AFCB]'
                        : 'text-[#B3AFCB]/40'
                    }`}
                  >
                    <span>{STAGE_LABELS[stage]}</span>
                    {isDone ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-[#67E8F9]" />
                    ) : isCurrent ? (
                      <Loader2 className="h-3 w-3 animate-spin text-[#C4B5FD]" />
                    ) : (
                      <span className="h-1 w-1 rounded-full bg-[#2E2B45]" />
                    )}
                  </div>
                );
              })}
            </div>

            {errorMessage && (
              <div className="flex items-center space-x-2 rounded-md border border-red-500/20 bg-red-950/20 p-2.5 text-xs text-red-400">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{errorMessage}</span>
              </div>
            )}

            <p className="rounded-lg border border-[var(--border)] bg-[var(--subtle-fill)] px-3 py-2 text-[10px] leading-relaxed text-[var(--text-secondary)]">
              Recording consent: Please ensure all participants have consented to being recorded and transcribed before uploading or recording audio.
            </p>

            {activeJobId && (
              <button
                type="button"
                onClick={handleCancelJob}
                className="w-full rounded-lg border border-red-500/30 bg-red-500/10 py-2 text-xs font-mono text-red-400 hover:bg-red-500/20 transition"
              >
                Cancel Processing
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
