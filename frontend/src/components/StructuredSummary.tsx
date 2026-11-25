import React, { useState } from 'react';
import { MeetingAnalysis } from '../types/meeting';
import { formatTime } from '../utils/format';
import {
  Clock,
  User,
  Calendar,
  Check,
  FileText,
  Loader2,
  Pencil,
  X
} from 'lucide-react';

interface StructuredSummaryProps {
  analysis: MeetingAnalysis;
  onSeek: (time: number) => void;
  onGenerateNotes?: () => void;
  isGenerating?: boolean;
  onUpdateAnalysis?: (
    patch: Partial<
      Pick<
        MeetingAnalysis,
        'executive_summary' | 'decisions_json' | 'action_items_json' | 'open_questions_json'
      >
    >
  ) => Promise<void>;
}

export const StructuredSummary: React.FC<StructuredSummaryProps> = ({
  analysis,
  onSeek,
  onGenerateNotes,
  isGenerating,
  onUpdateAnalysis,
}) => {
  const [editingSummary, setEditingSummary] = useState(false);
  const [summaryDraft, setSummaryDraft] = useState(analysis.executive_summary || '');

  const [editingActionIdx, setEditingActionIdx] = useState<number | null>(null);
  const [actionOwnerDraft, setActionOwnerDraft] = useState('');
  const [actionDeadlineDraft, setActionDeadlineDraft] = useState('');

  const [editingQuestionIdx, setEditingQuestionIdx] = useState<number | null>(null);
  const [questionDraft, setQuestionDraft] = useState('');

  const toggleTask = async (index: number) => {
    const updated = analysis.action_items_json.map((item, idx) =>
      idx === index ? { ...item, completed: !item.completed } : item
    );
    if (onUpdateAnalysis) {
      await onUpdateAnalysis({ action_items_json: updated });
    }
  };

  const handleSaveSummary = async () => {
    if (!onUpdateAnalysis || !summaryDraft.trim()) return;
    await onUpdateAnalysis({ executive_summary: summaryDraft.trim() });
    setEditingSummary(false);
  };

  const handleSaveActionMeta = async (index: number) => {
    if (!onUpdateAnalysis) return;
    const updated = analysis.action_items_json.map((item, idx) =>
      idx === index
        ? {
            ...item,
            owner: actionOwnerDraft.trim() || null,
            deadline: actionDeadlineDraft.trim() || null,
          }
        : item
    );
    await onUpdateAnalysis({ action_items_json: updated });
    setEditingActionIdx(null);
  };

  const handleSaveQuestion = async (index: number) => {
    if (!onUpdateAnalysis || !questionDraft.trim()) return;
    const updated = analysis.open_questions_json.map((q, idx) =>
      idx === index ? { ...q, question: questionDraft.trim() } : q
    );
    await onUpdateAnalysis({ open_questions_json: updated });
    setEditingQuestionIdx(null);
  };

  const edited = analysis.edited_fields_json || {};

  const hasNotes = Boolean(
    (analysis.executive_summary && analysis.executive_summary.trim().length > 0) ||
    (analysis.decisions_json && analysis.decisions_json.length > 0)
  );

  if (!hasNotes) {
    return (
      <div className="flex h-full flex-col items-center justify-center p-8 text-center animate-fade">
        <div className="h-10 w-10 rounded-full bg-[var(--subtle-fill)] border border-[var(--border)] flex items-center justify-center text-[var(--text-secondary)] mb-3">
          <FileText className="h-5 w-5 text-[var(--accent-cyan)]" />
        </div>
        <h3 className="text-xs font-semibold text-[var(--text-primary)] mb-1">Notes & Summary Not Generated</h3>
        <p className="text-[11px] text-[var(--text-secondary)] max-w-xs mb-4">
          You chose Flowchart Only during upload. You can generate executive summary, decisions, and action items on demand.
        </p>
        {onGenerateNotes && (
          <button
            onClick={onGenerateNotes}
            disabled={isGenerating}
            className="flex items-center space-x-1.5 rounded-lg border border-[var(--accent-cyan)]/40 bg-[var(--accent-cyan)]/10 px-3.5 py-1.5 text-xs font-medium text-[var(--accent-cyan)] hover:bg-[var(--accent-cyan)]/20 transition active:scale-95 disabled:opacity-50"
          >
            {isGenerating ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <FileText className="h-3.5 w-3.5" />
            )}
            <span>{isGenerating ? 'Generating Notes...' : 'Generate Notes & Summary'}</span>
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto space-y-5 pr-2 animate-slide-up">
      {/* Executive Summary */}
      {analysis.executive_summary && (
        <section className="rounded-xl border border-[var(--border)] bg-[var(--card-bg)] p-4 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center space-x-2">
              <h3 className="text-[11px] font-mono font-semibold uppercase tracking-wider text-[var(--accent-violet)]">
                Overview
              </h3>
              {edited.executive_summary && (
                <span className="rounded bg-[var(--accent-violet)]/15 px-1.5 py-0.5 text-[9px] font-mono text-[var(--accent-violet)]">
                  Edited
                </span>
              )}
            </div>
            <div className="flex items-center space-x-2">
              {onUpdateAnalysis && !editingSummary && (
                <button
                  type="button"
                  onClick={() => {
                    setSummaryDraft(analysis.executive_summary);
                    setEditingSummary(true);
                  }}
                  title="Edit summary"
                  className="text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                >
                  <Pencil className="h-3 w-3" />
                </button>
              )}
              <span className="font-mono text-[10px] text-[var(--accent-cyan)] border border-[var(--accent-cyan)]/30 px-1.5 py-0.5 rounded">
                VERIFIED
              </span>
            </div>
          </div>

          {editingSummary ? (
            <div className="space-y-2">
              <textarea
                value={summaryDraft}
                onChange={(e) => setSummaryDraft(e.target.value)}
                rows={4}
                className="w-full rounded border border-[var(--accent-cyan)] bg-[var(--input-bg)] p-2 text-xs text-[var(--text-primary)] focus:outline-none"
              />
              <div className="flex justify-end space-x-2">
                <button
                  type="button"
                  onClick={() => setEditingSummary(false)}
                  className="rounded px-2 py-1 text-[11px] font-mono text-[var(--text-secondary)]"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleSaveSummary}
                  className="rounded bg-[var(--accent-cyan)]/20 border border-[var(--accent-cyan)]/40 px-2.5 py-1 text-[11px] font-mono text-[var(--accent-cyan)]"
                >
                  Save
                </button>
              </div>
            </div>
          ) : (
            <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
              {analysis.executive_summary}
            </p>
          )}
        </section>
      )}

      {/* Decisions */}
      {analysis.decisions_json && analysis.decisions_json.length > 0 && (
        <section className="space-y-2">
          <div className="flex items-center justify-between px-1">
            <h3 className="text-[11px] font-mono font-semibold uppercase tracking-wider text-[var(--accent-violet)]">
              Decisions ({analysis.decisions_json.length})
            </h3>
          </div>

          <div className="space-y-1.5">
            {analysis.decisions_json.map((d, idx) => (
              <div
                key={idx}
                onClick={() => onSeek(d.timestamp_start)}
                className="group cursor-pointer rounded-lg border border-[var(--border)] bg-[var(--card-bg)] p-3 transition-all duration-150 hover:border-[var(--accent-violet)] hover:bg-[var(--card-hover-bg)] shadow-sm"
              >
                <div className="flex items-start justify-between">
                  <span className="text-xs font-medium text-[var(--text-primary)] group-hover:text-[var(--accent-violet)] transition">
                    {d.statement}
                  </span>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      onSeek(d.timestamp_start);
                    }}
                    className="flex shrink-0 ml-3 items-center space-x-1 font-mono text-[10px] text-[var(--accent-cyan)] hover:underline"
                    title="Seek audio/video"
                  >
                    <Clock className="h-2.5 w-2.5" />
                    <span>{formatTime(d.timestamp_start)}</span>
                  </button>
                </div>

                <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                  {d.context}
                </p>

                {d.speaker && (
                  <div className="mt-2 flex items-center text-[10px] text-[var(--accent-violet)] font-mono">
                    <User className="mr-1 h-2.5 w-2.5" />
                    <span>{d.speaker}</span>
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Action Items */}
      {analysis.action_items_json && analysis.action_items_json.length > 0 && (
        <section className="space-y-2">
          <div className="flex items-center space-x-2 px-1">
            <h3 className="text-[11px] font-mono font-semibold uppercase tracking-wider text-[var(--accent-violet)]">
              Action Items ({analysis.action_items_json.length})
            </h3>
            {edited.action_items_json && (
              <span className="rounded bg-[var(--accent-violet)]/15 px-1.5 py-0.5 text-[9px] font-mono text-[var(--accent-violet)]">
                Edited
              </span>
            )}
          </div>

          <div className="space-y-1.5">
            {analysis.action_items_json.map((a, idx) => {
              const isChecked = Boolean(a.completed);
              const isEditing = editingActionIdx === idx;

              return (
                <div
                  key={idx}
                  className={`group flex items-start space-x-3 rounded-lg border border-[var(--border)] bg-[var(--card-bg)] p-3 transition-all duration-150 hover:border-[var(--accent-violet)] shadow-sm ${
                    isChecked ? 'opacity-50' : ''
                  }`}
                >
                  <button
                    onClick={() => toggleTask(idx)}
                    className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border transition ${
                      isChecked
                        ? 'border-[var(--accent-cyan)] bg-[var(--accent-cyan)] text-white'
                        : 'border-[var(--border)] bg-[var(--subtle-fill)] hover:border-[var(--accent-violet)]'
                    }`}
                  >
                    {isChecked && <Check className="h-3 w-3 stroke-[3]" />}
                  </button>

                  <div className="flex-1 min-w-0">
                    <p
                      className={`text-xs font-medium transition ${
                        isChecked ? 'line-through text-[var(--text-secondary)]' : 'text-[var(--text-primary)]'
                      }`}
                    >
                      {a.task}
                    </p>

                    {isEditing ? (
                      <div className="mt-2 flex flex-wrap items-center gap-2">
                        <input
                          type="text"
                          placeholder="Owner"
                          value={actionOwnerDraft}
                          onChange={(e) => setActionOwnerDraft(e.target.value)}
                          className="h-6 w-28 rounded border border-[var(--border)] bg-[var(--input-bg)] px-2 text-[11px] font-mono text-[var(--text-primary)]"
                        />
                        <input
                          type="text"
                          placeholder="Deadline"
                          value={actionDeadlineDraft}
                          onChange={(e) => setActionDeadlineDraft(e.target.value)}
                          className="h-6 w-28 rounded border border-[var(--border)] bg-[var(--input-bg)] px-2 text-[11px] font-mono text-[var(--text-primary)]"
                        />
                        <button
                          type="button"
                          onClick={() => handleSaveActionMeta(idx)}
                          className="rounded bg-[var(--accent-cyan)]/20 px-2 py-0.5 text-[10px] font-mono text-[var(--accent-cyan)]"
                        >
                          Save
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingActionIdx(null)}
                          className="text-[10px] text-[var(--text-secondary)]"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </div>
                    ) : (
                      <div className="mt-1 flex flex-wrap items-center gap-3 font-mono text-[10px] text-[var(--text-secondary)]">
                        {a.owner && (
                          <div className="flex items-center text-[var(--accent-violet)]">
                            <User className="mr-1 h-2.5 w-2.5" />
                            <span>{a.owner}</span>
                          </div>
                        )}
                        {a.deadline && (
                          <div className="flex items-center text-[var(--accent-cyan)]">
                            <Calendar className="mr-1 h-2.5 w-2.5" />
                            <span>{a.deadline}</span>
                          </div>
                        )}
                      </div>
                    )}
                  </div>

                  <div className="flex items-center space-x-2">
                    {onUpdateAnalysis && !isEditing && (
                      <button
                        type="button"
                        onClick={() => {
                          setEditingActionIdx(idx);
                          setActionOwnerDraft(a.owner || '');
                          setActionDeadlineDraft(a.deadline || '');
                        }}
                        title="Edit owner or deadline"
                        className="opacity-0 group-hover:opacity-100 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      >
                        <Pencil className="h-3 w-3" />
                      </button>
                    )}

                    <button
                      onClick={() => onSeek(a.timestamp_start)}
                      className="flex shrink-0 items-center space-x-1 font-mono text-[10px] text-[var(--accent-cyan)] hover:underline"
                      title="Seek audio/video"
                    >
                      <Clock className="h-2.5 w-2.5" />
                      <span>{formatTime(a.timestamp_start)}</span>
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Open Questions */}
      {analysis.open_questions_json && analysis.open_questions_json.length > 0 && (
        <section className="space-y-2">
          <div className="flex items-center space-x-2 px-1">
            <h3 className="text-[11px] font-mono font-semibold uppercase tracking-wider text-[var(--accent-violet)]">
              Open Questions ({analysis.open_questions_json.length})
            </h3>
            {edited.open_questions_json && (
              <span className="rounded bg-[var(--accent-violet)]/15 px-1.5 py-0.5 text-[9px] font-mono text-[var(--accent-violet)]">
                Edited
              </span>
            )}
          </div>

          <div className="space-y-1.5">
            {analysis.open_questions_json.map((q, idx) => (
              <div
                key={idx}
                onClick={() => editingQuestionIdx !== idx && onSeek(q.timestamp_start)}
                className="group flex items-start justify-between rounded-lg border border-[var(--border)] bg-[var(--card-bg)] p-3 transition-all duration-150 hover:border-[var(--accent-violet)] cursor-pointer shadow-sm"
              >
                <div className="flex-1 min-w-0">
                  {editingQuestionIdx === idx ? (
                    <div className="flex items-center space-x-2" onClick={(e) => e.stopPropagation()}>
                      <input
                        type="text"
                        value={questionDraft}
                        onChange={(e) => setQuestionDraft(e.target.value)}
                        className="h-7 flex-1 rounded border border-[var(--accent-cyan)] bg-[var(--input-bg)] px-2 text-xs text-[var(--text-primary)]"
                      />
                      <button
                        type="button"
                        onClick={() => handleSaveQuestion(idx)}
                        className="rounded bg-[var(--accent-cyan)]/20 px-2 py-1 text-[10px] font-mono text-[var(--accent-cyan)]"
                      >
                        Save
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingQuestionIdx(null)}
                        className="text-[10px] text-[var(--text-secondary)]"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </div>
                  ) : (
                    <>
                      <span className="text-xs font-medium text-[var(--text-primary)] group-hover:text-[var(--accent-violet)]">
                        {q.question}
                      </span>
                      {q.raised_by && (
                        <div className="mt-1 flex items-center text-[10px] text-[var(--text-secondary)] font-mono">
                          <User className="mr-1 h-2.5 w-2.5 text-[var(--accent-violet)]" />
                          <span>{q.raised_by}</span>
                        </div>
                      )}
                    </>
                  )}
                </div>

                <div className="flex items-center space-x-2 ml-3">
                  {onUpdateAnalysis && editingQuestionIdx !== idx && (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setEditingQuestionIdx(idx);
                        setQuestionDraft(q.question);
                      }}
                      title="Edit question"
                      className="opacity-0 group-hover:opacity-100 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    >
                      <Pencil className="h-3 w-3" />
                    </button>
                  )}
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      onSeek(q.timestamp_start);
                    }}
                    className="flex shrink-0 items-center space-x-1 font-mono text-[10px] text-[var(--accent-cyan)] hover:underline"
                    title="Seek audio/video"
                  >
                    <Clock className="h-2.5 w-2.5" />
                    <span>{formatTime(q.timestamp_start)}</span>
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
};
