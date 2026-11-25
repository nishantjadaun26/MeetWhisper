import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, FileText } from 'lucide-react';

export const TermsPage: React.FC = () => (
  <div className="mx-auto max-w-3xl px-6 py-12 text-[var(--text-primary)]">
    <Link
      to="/"
      className="mb-6 inline-flex items-center space-x-1.5 text-xs font-mono text-[var(--accent-cyan)] hover:underline"
    >
      <ArrowLeft className="h-3.5 w-3.5" />
      <span>Back to Home</span>
    </Link>
    <div className="flex items-center space-x-2.5 mb-4">
      <FileText className="h-6 w-6 text-[var(--accent-violet)]" />
      <h1 className="text-2xl font-bold">Terms of Service</h1>
    </div>
    <p className="text-xs font-mono text-[var(--text-secondary)] mb-8">
      Template — Last updated: November 2026
    </p>

    <div className="space-y-6 text-xs leading-relaxed text-[var(--text-secondary)]">
      <section>
        <h2 className="text-sm font-semibold text-[var(--text-primary)] mb-1.5">1. Recording Consent</h2>
        <p>
          You are responsible for obtaining all legally required consents from meeting participants before recording or uploading audio or video to MeetWhisper.
        </p>
      </section>
      <section>
        <h2 className="text-sm font-semibold text-[var(--text-primary)] mb-1.5">2. Acceptable Use</h2>
        <p>
          You may not use MeetWhisper to process unlawful content, attempt unauthorized access to other users&apos; data, or abuse rate limits.
        </p>
      </section>
      <section>
        <h2 className="text-sm font-semibold text-[var(--text-primary)] mb-1.5">3. Service Availability</h2>
        <p>
          MeetWhisper is provided &quot;as is&quot;. AI-generated transcripts and summaries should be verified using the built-in timestamped audio grounding.
        </p>
      </section>
    </div>
  </div>
);
