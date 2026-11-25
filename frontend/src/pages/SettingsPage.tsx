import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, Shield, Trash2, KeyRound, CheckCircle2 } from 'lucide-react';
import { User } from '../types/auth';
import { Meeting } from '../types/meeting';
import { forgotPassword } from '../services/api';

interface SettingsPageProps {
  currentUser: User | null;
  meetings: Meeting[];
  isMockMode: boolean;
  onDeleteAccount: () => Promise<void>;
  onOpenAuth: () => void;
}

export const SettingsPage: React.FC<SettingsPageProps> = ({
  currentUser,
  meetings,
  isMockMode,
  onDeleteAccount,
  onOpenAuth,
}) => {
  const [resetSent, setResetSent] = useState(false);

  if (!currentUser) {
    return (
      <div className="mx-auto flex min-h-[65vh] max-w-md flex-col items-center justify-center px-6 text-center">
        <h1 className="text-lg font-semibold text-[var(--text-primary)] mb-2">Sign in to view Settings</h1>
        <p className="text-xs text-[var(--text-secondary)] mb-5">
          Manage your profile, password, usage, and privacy preferences.
        </p>
        <button onClick={onOpenAuth} className="btn-gradient !h-9 !px-5 !text-xs">
          Sign In
        </button>
      </div>
    );
  }

  const totalBytes = meetings.reduce((acc, m) => acc + (m.file_size_bytes || 0), 0);
  const totalMinutes = Math.round(
    meetings.reduce((acc, m) => acc + (m.duration_seconds || 0), 0) / 60
  );

  const handlePasswordResetEmail = async () => {
    await forgotPassword(currentUser.email);
    setResetSent(true);
  };

  return (
    <div className="mx-auto max-w-3xl px-4 sm:px-6 py-10 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <Link
            to="/studio"
            className="mb-2 inline-flex items-center space-x-1 text-xs font-mono text-[var(--accent-cyan)] hover:underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Back to Studio</span>
          </Link>
          <h1 className="text-xl font-bold text-[var(--text-primary)]">Account & Settings</h1>
        </div>
      </div>

      {/* Profile */}
      <section className="rounded-xl border border-[var(--border)] bg-[var(--card-bg)] p-5 space-y-3">
        <h2 className="text-xs font-mono font-semibold uppercase tracking-wider text-[var(--accent-violet)]">
          Profile
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
          <div>
            <span className="block text-[var(--text-secondary)] font-mono text-[11px]">Name</span>
            <span className="font-medium text-[var(--text-primary)]">{currentUser.full_name}</span>
          </div>
          <div>
            <span className="block text-[var(--text-secondary)] font-mono text-[11px]">Email</span>
            <span className="font-mono text-[var(--text-primary)]">{currentUser.email}</span>
          </div>
        </div>
      </section>

      {/* Usage */}
      <section className="rounded-xl border border-[var(--border)] bg-[var(--card-bg)] p-5 space-y-3">
        <h2 className="text-xs font-mono font-semibold uppercase tracking-wider text-[var(--accent-violet)]">
          Usage
        </h2>
        <div className="grid grid-cols-3 gap-4 text-xs">
          <div>
            <span className="block text-[var(--text-secondary)] font-mono text-[11px]">Recordings</span>
            <span className="text-base font-semibold text-[var(--text-primary)]">{meetings.length}</span>
          </div>
          <div>
            <span className="block text-[var(--text-secondary)] font-mono text-[11px]">Audio Minutes</span>
            <span className="text-base font-semibold text-[var(--text-primary)]">{totalMinutes} min</span>
          </div>
          <div>
            <span className="block text-[var(--text-secondary)] font-mono text-[11px]">Storage Used</span>
            <span className="text-base font-semibold text-[var(--text-primary)]">
              {(totalBytes / (1024 * 1024)).toFixed(1)} MB
            </span>
          </div>
        </div>
      </section>

      {/* Security & Privacy */}
      <section className="rounded-xl border border-[var(--border)] bg-[var(--card-bg)] p-5 space-y-3">
        <div className="flex items-center space-x-2">
          <Shield className="h-4 w-4 text-[var(--accent-cyan)]" />
          <h2 className="text-xs font-mono font-semibold uppercase tracking-wider text-[var(--accent-violet)]">
            Security & Privacy
          </h2>
        </div>
        <p className="text-xs text-[var(--text-secondary)]">
          Mode: <span className="font-mono text-[var(--text-primary)]">{isMockMode ? 'Demo (Mock AI)' : 'Production AI'}</span>. All recordings are isolated to your account via httpOnly cookie sessions and CSRF protection.
        </p>
        <div className="pt-1 flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={handlePasswordResetEmail}
            className="inline-flex items-center space-x-1.5 rounded-lg border border-[var(--border)] bg-[var(--subtle-fill)] px-3 py-1.5 text-xs font-mono text-[var(--text-primary)] hover:border-[var(--accent-cyan)] transition"
          >
            <KeyRound className="h-3.5 w-3.5 text-[var(--accent-cyan)]" />
            <span>Send Password Reset Link</span>
          </button>
          {resetSent && (
            <span className="inline-flex items-center space-x-1 text-xs text-emerald-400">
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>Reset link sent to {currentUser.email}</span>
            </span>
          )}
        </div>
      </section>

      {/* Danger Zone */}
      <section className="rounded-xl border border-red-500/30 bg-red-500/5 p-5 space-y-3">
        <h2 className="text-xs font-mono font-semibold uppercase tracking-wider text-red-400">
          Danger Zone
        </h2>
        <p className="text-xs text-[var(--text-secondary)]">
          Permanently delete your account and all uploaded recordings, transcripts, and flowcharts.
        </p>
        <button
          type="button"
          onClick={onDeleteAccount}
          className="inline-flex items-center space-x-1.5 rounded-lg border border-red-500/40 bg-red-500/15 px-3.5 py-2 text-xs font-mono text-red-300 hover:bg-red-500/25 transition"
        >
          <Trash2 className="h-3.5 w-3.5" />
          <span>Delete My Account & All Data</span>
        </button>
      </section>
    </div>
  );
};
