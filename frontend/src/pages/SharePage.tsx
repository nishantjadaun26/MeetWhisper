import React from 'react';
import { Link, useParams } from 'react-router-dom';
import { Share2, ArrowLeft } from 'lucide-react';

export const SharePage: React.FC = () => {
  const { token } = useParams<{ token: string }>();

  return (
    <div className="mx-auto flex min-h-[70vh] max-w-xl flex-col items-center justify-center px-6 text-center">
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--border)] bg-[var(--card-bg)] text-[var(--accent-cyan)]">
        <Share2 className="h-6 w-6" />
      </div>
      <h1 className="text-xl font-bold text-[var(--text-primary)] mb-2">
        Shared Meeting View
      </h1>
      <p className="text-xs text-[var(--text-secondary)] mb-6">
        Share token <code className="font-mono text-[var(--accent-cyan)]">{token}</code> — public read-only sharing is being enabled in Phase C.
      </p>
      <Link
        to="/"
        className="btn-gradient !h-9 !px-4 !text-xs inline-flex items-center space-x-1.5"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        <span>Back to MeetWhisper</span>
      </Link>
    </div>
  );
};
