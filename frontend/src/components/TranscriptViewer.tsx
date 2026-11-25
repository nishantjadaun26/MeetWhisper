import React, { useState, useEffect, useRef, useMemo } from 'react';
import { TranscriptSegment } from '../types/meeting';
import { formatTime } from '../utils/format';
import { Search, Clock, ArrowDown, Users, Pencil, Check, X, Info } from 'lucide-react';

interface TranscriptViewerProps {
  segments: TranscriptSegment[];
  currentTime: number;
  onSeek: (time: number) => void;
  diarizationEnabled?: boolean;
  onRenameSpeakers?: (mapping: Record<string, string>) => Promise<void>;
  onEditSegment?: (segmentId: string, newText: string) => Promise<void>;
}

export const TranscriptViewer: React.FC<TranscriptViewerProps> = ({
  segments,
  currentTime,
  onSeek,
  diarizationEnabled = true,
  onRenameSpeakers,
  onEditSegment,
}) => {
  const [filterText, setFilterText] = useState('');
  const [autoScroll, setAutoScroll] = useState(true);
  const [showSpeakerEditor, setShowSpeakerEditor] = useState(false);
  const [speakerDrafts, setSpeakerDrafts] = useState<Record<string, string>>({});
  const [isSavingSpeakers, setIsSavingSpeakers] = useState(false);

  const [editingSegId, setEditingSegId] = useState<string | null>(null);
  const [editingText, setEditingText] = useState('');
  const [isSavingSeg, setIsSavingSeg] = useState(false);

  const activeSegmentRef = useRef<HTMLDivElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  const uniqueSpeakers = useMemo(
    () => Array.from(new Set(segments.map((s) => s.speaker))),
    [segments]
  );

  const activeSegmentIndex = segments.findIndex(
    (s) => currentTime >= s.start_time && currentTime <= s.end_time
  );

  useEffect(() => {
    if (autoScroll && activeSegmentRef.current && containerRef.current) {
      activeSegmentRef.current.scrollIntoView({
        behavior: 'smooth',
        block: 'nearest',
      });
    }
  }, [activeSegmentIndex, autoScroll]);

  const openSpeakerEditor = () => {
    const initial: Record<string, string> = {};
    uniqueSpeakers.forEach((sp) => {
      initial[sp] = sp;
    });
    setSpeakerDrafts(initial);
    setShowSpeakerEditor((v) => !v);
  };

  const handleSaveSpeakers = async () => {
    if (!onRenameSpeakers) return;
    const changed: Record<string, string> = {};
    for (const [oldName, newName] of Object.entries(speakerDrafts)) {
      if (newName.trim() && newName.trim() !== oldName) {
        changed[oldName] = newName.trim();
      }
    }
    if (Object.keys(changed).length === 0) {
      setShowSpeakerEditor(false);
      return;
    }
    setIsSavingSpeakers(true);
    try {
      await onRenameSpeakers(changed);
      setShowSpeakerEditor(false);
    } finally {
      setIsSavingSpeakers(false);
    }
  };

  const handleSaveSegment = async (segmentId: string) => {
    if (!onEditSegment || !editingText.trim()) return;
    setIsSavingSeg(true);
    try {
      await onEditSegment(segmentId, editingText.trim());
      setEditingSegId(null);
    } finally {
      setIsSavingSeg(false);
    }
  };

  const filteredSegments = segments.filter((s) =>
    filterText
      ? s.text.toLowerCase().includes(filterText.toLowerCase()) ||
        s.speaker.toLowerCase().includes(filterText.toLowerCase())
      : true
  );

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--panel-bg)]">
      {/* Header & Search */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] px-4 py-3">
        <div className="flex items-center space-x-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)] font-mono">
            Transcript
          </span>
          <span className="font-mono text-[11px] text-[var(--text-secondary)]/50">
            ({segments.length})
          </span>
        </div>

        <div className="flex items-center space-x-2">
          {onRenameSpeakers && uniqueSpeakers.length > 0 && (
            <button
              type="button"
              onClick={openSpeakerEditor}
              className="flex items-center space-x-1 rounded-md border border-[var(--border)] bg-[var(--subtle-fill)] px-2 py-1 text-[11px] font-mono text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:border-[var(--accent-violet)] transition"
              title="Rename speakers"
            >
              <Users className="h-3 w-3 text-[var(--accent-violet)]" />
              <span>Speakers</span>
            </button>
          )}

          <div className="relative">
            <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-[var(--text-secondary)]/40" />
            <input
              type="text"
              placeholder="Find in transcript..."
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              className="h-7 w-32 rounded-md border border-[var(--border)] bg-[var(--input-bg)] pl-8 pr-2 text-xs text-[var(--text-primary)] placeholder-[var(--text-secondary)]/40 transition focus:w-44 focus:border-[var(--accent-violet)] focus:outline-none font-mono"
            />
          </div>

          <button
            onClick={() => setAutoScroll(!autoScroll)}
            className={`flex items-center space-x-1 rounded-md px-2 py-1 text-[11px] font-mono transition border ${
              autoScroll
                ? 'border-[var(--accent-violet)]/40 bg-[var(--accent-violet)]/10 text-[var(--accent-violet)]'
                : 'border-[var(--border)] text-[var(--text-secondary)]/60 hover:text-[var(--text-secondary)]'
            }`}
            title="Auto-scroll to current speaker"
          >
            <ArrowDown className="h-3 w-3" />
            <span>Follow</span>
          </button>
        </div>
      </div>

      {/* Diarization Status Notice */}
      {!diarizationEnabled && (
        <div className="flex items-center space-x-2 border-b border-[var(--border)] bg-[var(--subtle-fill)] px-4 py-1.5 text-[11px] text-[var(--text-secondary)]">
          <Info className="h-3.5 w-3.5 shrink-0 text-[var(--accent-cyan)]" />
          <span>
            Automatic speaker diarization is off (set <code className="font-mono">ENABLE_DIARIZATION=true</code> and <code className="font-mono">HF_TOKEN</code> to auto-separate speakers). You can rename speakers manually.
          </span>
        </div>
      )}

      {/* Speaker Rename Panel */}
      {showSpeakerEditor && (
        <div className="border-b border-[var(--border)] bg-[var(--card-bg)] p-3 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-mono font-semibold uppercase text-[var(--accent-violet)]">
              Rename Speakers
            </span>
            <button
              type="button"
              onClick={() => setShowSpeakerEditor(false)}
              className="text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {uniqueSpeakers.map((sp) => (
              <div key={sp} className="flex items-center space-x-2">
                <span className="text-[11px] font-mono text-[var(--text-secondary)] truncate w-24">
                  {sp}
                </span>
                <input
                  type="text"
                  value={speakerDrafts[sp] ?? sp}
                  onChange={(e) =>
                    setSpeakerDrafts((prev) => ({ ...prev, [sp]: e.target.value }))
                  }
                  className="h-7 flex-1 rounded border border-[var(--border)] bg-[var(--input-bg)] px-2 text-xs text-[var(--text-primary)] focus:border-[var(--accent-cyan)] focus:outline-none"
                />
              </div>
            ))}
          </div>
          <div className="flex justify-end">
            <button
              type="button"
              disabled={isSavingSpeakers}
              onClick={handleSaveSpeakers}
              className="btn-gradient !h-7 !px-3 !text-[11px]"
            >
              {isSavingSpeakers ? 'Saving...' : 'Apply Names'}
            </button>
          </div>
        </div>
      )}

      {/* Segments List */}
      <div ref={containerRef} className="flex-1 overflow-y-auto p-3 space-y-2">
        {filteredSegments.length === 0 ? (
          <div className="flex h-full items-center justify-center text-xs text-[var(--text-secondary)]/50">
            {segments.length === 0 ? 'No speech detected in this recording' : 'No matching results'}
          </div>
        ) : (
          filteredSegments.map((segment) => {
            const isActive =
              currentTime >= segment.start_time && currentTime <= segment.end_time;
            const isEditing = editingSegId === segment.id;

            return (
              <div
                key={segment.id}
                ref={isActive ? activeSegmentRef : null}
                onClick={() => !isEditing && onSeek(segment.start_time)}
                className={`group cursor-pointer rounded-lg border p-3 transition-all duration-150 ${
                  isActive
                    ? 'border-[var(--accent-cyan)] bg-[var(--accent-cyan)]/[0.08] shadow-sm'
                    : 'border-[var(--border)]/70 bg-[var(--card-bg)] hover:border-[var(--accent-violet)]/70 hover:bg-[var(--card-hover-bg)]'
                }`}
              >
                <div className="flex items-center justify-between mb-1.5">
                  <div className="flex items-center space-x-2">
                    <span
                      className={`text-xs font-semibold ${
                        isActive ? 'text-[var(--accent-cyan)]' : 'text-[var(--accent-violet)]'
                      }`}
                    >
                      {segment.speaker}
                    </span>
                    {segment.is_edited && (
                      <span className="rounded bg-[var(--accent-violet)]/15 px-1.5 py-0.5 text-[9px] font-mono text-[var(--accent-violet)]">
                        Edited
                      </span>
                    )}
                  </div>

                  <div className="flex items-center space-x-2">
                    {onEditSegment && !isEditing && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setEditingSegId(segment.id);
                          setEditingText(segment.text);
                        }}
                        title="Edit segment text"
                        className="opacity-0 group-hover:opacity-100 rounded p-0.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
                      >
                        <Pencil className="h-3 w-3" />
                      </button>
                    )}

                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        onSeek(segment.start_time);
                      }}
                      className={`flex items-center space-x-1 font-mono text-[10px] transition ${
                        isActive ? 'text-[var(--accent-cyan)]' : 'text-[var(--text-secondary)]/60 group-hover:text-[var(--accent-cyan)]'
                      }`}
                    >
                      <Clock className="h-2.5 w-2.5" />
                      <span>{formatTime(segment.start_time)}</span>
                    </button>
                  </div>
                </div>

                {isEditing ? (
                  <div className="space-y-2" onClick={(e) => e.stopPropagation()}>
                    <textarea
                      value={editingText}
                      onChange={(e) => setEditingText(e.target.value)}
                      rows={2}
                      className="w-full rounded border border-[var(--accent-cyan)] bg-[var(--input-bg)] p-2 text-xs text-[var(--text-primary)] focus:outline-none"
                    />
                    <div className="flex justify-end space-x-1.5">
                      <button
                        type="button"
                        onClick={() => setEditingSegId(null)}
                        className="rounded px-2 py-1 text-[11px] font-mono text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        disabled={isSavingSeg}
                        onClick={() => handleSaveSegment(segment.id)}
                        className="flex items-center space-x-1 rounded bg-[var(--accent-cyan)]/20 border border-[var(--accent-cyan)]/40 px-2.5 py-1 text-[11px] font-mono text-[var(--accent-cyan)]"
                      >
                        <Check className="h-3 w-3" />
                        <span>Save</span>
                      </button>
                    </div>
                  </div>
                ) : (
                  <p
                    className={`text-xs leading-relaxed transition ${
                      isActive ? 'text-[var(--text-primary)] font-medium' : 'text-[var(--text-secondary)]'
                    }`}
                  >
                    {segment.text}
                  </p>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
