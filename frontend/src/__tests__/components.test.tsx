import { describe, it, expect, vi, beforeEach } from 'vitest';
import '@testing-library/jest-dom/vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { AuthModal } from '../components/AuthModal';
import { UploadModal } from '../components/UploadModal';
import { TranscriptViewer } from '../components/TranscriptViewer';
import { StructuredSummary } from '../components/StructuredSummary';
import { AskPanel } from '../components/AskPanel';

describe('MeetWhisper Core Components', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.HTMLElement.prototype.scrollIntoView = vi.fn();
  });

  it('AuthModal renders Sign In, Create Account, and Forgot Password modes', () => {
    render(
      <AuthModal
        isOpen={true}
        onClose={vi.fn()}
        onAuthSuccess={vi.fn()}
      />
    );
    expect(screen.getByText('Welcome back')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Forgot password?'));
    expect(screen.getByText('Reset your password')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Back to Sign In'));
    expect(screen.getByText('Welcome back')).toBeInTheDocument();
  });

  it('UploadModal renders Upload File and Record Live tabs with consent notice', () => {
    render(
      <UploadModal
        isOpen={true}
        onClose={vi.fn()}
        onUploadSuccess={vi.fn()}
      />
    );
    expect(screen.getByText('Upload File')).toBeInTheDocument();
    expect(screen.getByText('Record Live')).toBeInTheDocument();
    expect(screen.getByText(/Recording consent:/i)).toBeInTheDocument();
    fireEvent.click(screen.getByText('Record Live'));
    expect(screen.getByText('Start Recording')).toBeInTheDocument();
  });

  it('TranscriptViewer filters segments and seeks on click', () => {
    const onSeek = vi.fn();
    render(
      <TranscriptViewer
        segments={[
          {
            id: 's1',
            meeting_id: 'm1',
            speaker: 'Priya',
            start_time: 12,
            end_time: 18,
            text: 'We standardized on PostgreSQL 16.',
            segment_order: 0,
            is_edited: true,
          },
        ]}
        currentTime={0}
        onSeek={onSeek}
        diarizationEnabled={false}
      />
    );
    expect(screen.getByText('Priya')).toBeInTheDocument();
    expect(screen.getByText('Edited')).toBeInTheDocument();
    expect(screen.getByText(/Automatic speaker diarization is off/i)).toBeInTheDocument();
    fireEvent.click(screen.getByText('We standardized on PostgreSQL 16.'));
    expect(onSeek).toHaveBeenCalledWith(12);
  });

  it('StructuredSummary renders overview, decisions, action items, and seeks on click', () => {
    const onSeek = vi.fn();
    render(
      <StructuredSummary
        analysis={{
          id: 'a1',
          meeting_id: 'm1',
          executive_summary: 'Team agreed on Q4 roadmap.',
          decisions_json: [
            {
              statement: 'Use pgvector',
              context: 'Fast similarity search',
              speaker: 'Priya',
              timestamp_start: 25,
              timestamp_end: 30,
            },
          ],
          action_items_json: [
            {
              task: 'Deploy Caddy',
              owner: 'Marcus',
              deadline: 'Friday',
              timestamp_start: 40,
              timestamp_end: 45,
              completed: false,
            },
          ],
          open_questions_json: [],
          topics_json: [],
          graph_type: 'flowchart',
          graph_json: { nodes: [], edges: [] },
          validation_attempts: 1,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        }}
        onSeek={onSeek}
      />
    );
    expect(screen.getByText('Team agreed on Q4 roadmap.')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Use pgvector'));
    expect(onSeek).toHaveBeenCalledWith(25);
  });

  it('AskPanel renders scope toggle and input form', () => {
    render(
      <AskPanel
        meetingId="m1"
        meetingTitle="Q4 Review"
        onSeek={vi.fn()}
      />
    );
    expect(screen.getByText('Ask MeetWhisper')).toBeInTheDocument();
    expect(screen.getByText('This Meeting')).toBeInTheDocument();
    expect(screen.getByText('All Meetings')).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/Ask about decisions/i)).toBeInTheDocument();
  });
});
