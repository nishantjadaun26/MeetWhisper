import React, { useState, useRef, useEffect } from 'react';
import { Send, Sparkles, Clock, Loader2, Globe, FileText } from 'lucide-react';
import { askMeeting } from '../services/api';
import { AskCitation } from '../types/meeting';
import { formatTime } from '../utils/format';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  citations?: AskCitation[];
}

interface AskPanelProps {
  meetingId: string;
  meetingTitle: string;
  onSeek: (time: number) => void;
  onOpenMeeting?: (meetingId: string, seekTime: number) => void;
}

export const AskPanel: React.FC<AskPanelProps> = ({
  meetingId,
  meetingTitle,
  onSeek,
  onOpenMeeting,
}) => {
  const [scope, setScope] = useState<'single' | 'all'>('single');
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isAsking, setIsAsking] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = input.trim();
    if (!q || isAsking) return;

    const userMsg: ChatMessage = { id: `u_${Date.now()}`, role: 'user', text: q };
    const assistantId = `a_${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      userMsg,
      { id: assistantId, role: 'assistant', text: '', citations: [] },
    ]);
    setInput('');
    setIsAsking(true);

    try {
      const result = await askMeeting(
        q,
        scope === 'single' ? meetingId : undefined,
        (citations) => {
          setMessages((prev) =>
            prev.map((m) => (m.id === assistantId ? { ...m, citations } : m))
          );
        },
        (chunk) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId ? { ...m, text: m.text + chunk } : m
            )
          );
        }
      );

      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId
            ? {
                ...m,
                text: result.answer || m.text,
                citations: result.citations.length ? result.citations : m.citations,
              }
            : m
        )
      );
    } catch (err: any) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId
            ? { ...m, text: `Error: ${err.message || 'Could not answer question.'}` }
            : m
        )
      );
    } finally {
      setIsAsking(false);
    }
  };

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--panel-bg)]">
      {/* Header & Scope Toggle */}
      <div className="flex items-center justify-between border-b border-[var(--border)] px-4 py-2.5">
        <div className="flex items-center space-x-2">
          <Sparkles className="h-3.5 w-3.5 text-[var(--accent-cyan)]" />
          <span className="text-xs font-mono font-semibold uppercase tracking-wider text-[var(--text-primary)]">
            Ask MeetWhisper
          </span>
        </div>

        <div className="flex items-center rounded-lg border border-[var(--border)] bg-[var(--subtle-fill)] p-0.5 font-mono text-[10px]">
          <button
            type="button"
            onClick={() => setScope('single')}
            className={`flex items-center space-x-1 rounded-md px-2 py-1 transition ${
              scope === 'single'
                ? 'bg-[var(--card-hover-bg)] text-[var(--accent-cyan)]'
                : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
            }`}
          >
            <FileText className="h-3 w-3" />
            <span>This Meeting</span>
          </button>
          <button
            type="button"
            onClick={() => setScope('all')}
            className={`flex items-center space-x-1 rounded-md px-2 py-1 transition ${
              scope === 'all'
                ? 'bg-[var(--card-hover-bg)] text-[var(--accent-violet)]'
                : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
            }`}
          >
            <Globe className="h-3 w-3" />
            <span>All Meetings</span>
          </button>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {messages.length === 0 && (
          <div className="flex h-full flex-col items-center justify-center text-center px-4">
            <Sparkles className="h-7 w-7 text-[var(--accent-violet)]/60 mb-2" />
            <p className="text-xs font-medium text-[var(--text-primary)]">
              Ask anything about {scope === 'single' ? `"${meetingTitle}"` : 'your recordings'}
            </p>
            <p className="text-[11px] text-[var(--text-secondary)] mt-1 max-w-xs">
              Answers are grounded in your indexed topics and transcripts with clickable timestamps.
            </p>
          </div>
        )}

        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex flex-col ${msg.role === 'user' ? 'items-end' : 'items-start'}`}
          >
            <div
              className={`max-w-[88%] rounded-xl px-3.5 py-2.5 text-xs leading-relaxed ${
                msg.role === 'user'
                  ? 'bg-[var(--accent-violet)]/15 border border-[var(--accent-violet)]/30 text-[var(--text-primary)]'
                  : 'bg-[var(--card-bg)] border border-[var(--border)] text-[var(--text-primary)]'
              }`}
            >
              {msg.text ? (
                <p className="whitespace-pre-wrap">{msg.text}</p>
              ) : (
                <span className="inline-flex items-center space-x-1.5 text-[var(--text-secondary)]">
                  <Loader2 className="h-3 w-3 animate-spin" />
                  <span>Searching transcripts...</span>
                </span>
              )}

              {msg.citations && msg.citations.length > 0 && (
                <div className="mt-2.5 flex flex-wrap gap-1.5 border-t border-[var(--border)] pt-2">
                  {msg.citations.map((c) => (
                    <button
                      key={`${c.segment_id}_${c.index}`}
                      type="button"
                      onClick={() => {
                        if (c.meeting_id === meetingId) {
                          onSeek(c.start_time);
                        } else if (onOpenMeeting) {
                          onOpenMeeting(c.meeting_id, c.start_time);
                        }
                      }}
                      title={`${c.meeting_title}: ${c.excerpt}`}
                      className="inline-flex items-center space-x-1 rounded-md border border-[var(--accent-cyan)]/30 bg-[var(--accent-cyan)]/10 px-2 py-0.5 text-[10px] font-mono text-[var(--accent-cyan)] hover:bg-[var(--accent-cyan)]/20 transition cursor-pointer"
                    >
                      <Clock className="h-2.5 w-2.5" />
                      <span>
                        [{c.index}] {formatTime(c.start_time)} · {c.title.slice(0, 24)}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <form
        onSubmit={handleSend}
        className="flex items-center space-x-2 border-t border-[var(--border)] p-3 bg-[var(--panel-bg)]"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={
            scope === 'single'
              ? 'Ask about decisions, owners, or topics...'
              : 'Ask across all your meetings...'
          }
          className="h-9 flex-1 rounded-lg border border-[var(--border)] bg-[var(--input-bg)] px-3 text-xs text-[var(--text-primary)] placeholder-[var(--text-secondary)]/40 focus:border-[var(--accent-cyan)] focus:outline-none"
        />
        <button
          type="submit"
          disabled={!input.trim() || isAsking}
          className="btn-gradient !h-9 !px-3.5 !text-xs flex items-center space-x-1.5 disabled:opacity-40"
        >
          {isAsking ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
          <span>Ask</span>
        </button>
      </form>
    </div>
  );
};
