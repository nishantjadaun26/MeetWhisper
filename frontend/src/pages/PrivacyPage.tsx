import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, ShieldCheck } from 'lucide-react';

export const PrivacyPage: React.FC = () => (
  <div className="mx-auto max-w-3xl px-6 py-12 text-[var(--text-primary)]">
    <Link
      to="/"
      className="mb-6 inline-flex items-center space-x-1.5 text-xs font-mono text-[var(--accent-cyan)] hover:underline"
    >
      <ArrowLeft className="h-3.5 w-3.5" />
      <span>Back to Home</span>
    </Link>
    <div className="flex items-center space-x-2.5 mb-4">
      <ShieldCheck className="h-6 w-6 text-[var(--accent-cyan)]" />
      <h1 className="text-2xl font-bold">Privacy Policy</h1>
    </div>
    <p className="text-xs font-mono text-[var(--text-secondary)] mb-8">
      Template — Last updated: November 2026
    </p>

    <div className="space-y-6 text-xs leading-relaxed text-[var(--text-secondary)]">
      <section>
        <h2 className="text-sm font-semibold text-[var(--text-primary)] mb-1.5">1. Data We Collect</h2>
        <p>
          MeetWhisper collects account information (name, email address, authentication provider) and the audio/video recordings, transcripts, summaries, and flowcharts you choose to upload or record.
        </p>
      </section>
      <section>
        <h2 className="text-sm font-semibold text-[var(--text-primary)] mb-1.5">2. How We Process Your Recordings</h2>
        <p>
          Recordings are normalized to 16 kHz audio, transcribed, and analyzed solely to generate your requested outputs. Every meeting is strictly scoped to your user account.
        </p>
      </section>
      <section>
        <h2 className="text-sm font-semibold text-[var(--text-primary)] mb-1.5">3. Data Retention & Deletion</h2>
        <p>
          You may delete individual recordings at any time or permanently delete your entire account and all associated media, transcripts, and tokens from Settings.
        </p>
      </section>
    </div>
  </div>
);
