import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle2, AlertCircle, Loader2 } from 'lucide-react';
import { verifyEmail, resetPassword } from '../services/api';

export const VerifyEmailPage: React.FC = () => {
  const [params] = useSearchParams();
  const token = params.get('token') || params.get('verify_token') || '';
  const [status, setStatus] = useState<'loading' | 'ok' | 'error'>(token ? 'loading' : 'error');
  const [message, setMessage] = useState(token ? 'Verifying your email...' : 'Missing verification token.');

  useEffect(() => {
    if (!token) return;
    verifyEmail(token)
      .then((res) => {
        setStatus('ok');
        setMessage(res.message || 'Email verified successfully!');
      })
      .catch((err: any) => {
        setStatus('error');
        setMessage(err.message || 'Verification link is invalid or expired.');
      });
  }, [token]);

  return (
    <div className="mx-auto flex min-h-[65vh] max-w-md flex-col items-center justify-center px-6 text-center">
      {status === 'loading' && <Loader2 className="h-8 w-8 animate-spin text-[var(--accent-cyan)] mb-3" />}
      {status === 'ok' && <CheckCircle2 className="h-8 w-8 text-emerald-400 mb-3" />}
      {status === 'error' && <AlertCircle className="h-8 w-8 text-red-400 mb-3" />}
      <h1 className="text-lg font-semibold text-[var(--text-primary)] mb-2">Email Verification</h1>
      <p className="text-xs text-[var(--text-secondary)] mb-6">{message}</p>
      <Link to="/" className="btn-gradient !h-9 !px-4 !text-xs">
        Continue to MeetWhisper
      </Link>
    </div>
  );
};

export const ResetPasswordPage: React.FC = () => {
  const [params] = useSearchParams();
  const [token, setToken] = useState(params.get('token') || params.get('reset_token') || '');
  const [password, setPassword] = useState('');
  const [status, setStatus] = useState<'idle' | 'submitting' | 'ok' | 'error'>('idle');
  const [message, setMessage] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatus('submitting');
    try {
      const res = await resetPassword(token.trim(), password);
      setStatus('ok');
      setMessage(res.message || 'Password updated! You can now sign in.');
    } catch (err: any) {
      setStatus('error');
      setMessage(err.message || 'Failed to reset password.');
    }
  };

  return (
    <div className="mx-auto flex min-h-[65vh] max-w-md flex-col justify-center px-6">
      <h1 className="text-lg font-semibold text-[var(--text-primary)] mb-2">Reset Password</h1>
      <form onSubmit={handleSubmit} className="space-y-3">
        <input
          type="text"
          required
          placeholder="Reset token"
          value={token}
          onChange={(e) => setToken(e.target.value)}
          className="h-9 w-full rounded-lg border border-[var(--border)] bg-[var(--input-bg)] px-3 text-xs font-mono text-[var(--text-primary)]"
        />
        <input
          type="password"
          required
          minLength={8}
          placeholder="New password (min 8 chars)"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="h-9 w-full rounded-lg border border-[var(--border)] bg-[var(--input-bg)] px-3 text-xs font-mono text-[var(--text-primary)]"
        />
        {message && (
          <p className={`text-xs ${status === 'ok' ? 'text-emerald-400' : 'text-red-400'}`}>
            {message}
          </p>
        )}
        <button
          type="submit"
          disabled={status === 'submitting'}
          className="btn-gradient w-full !h-9 !text-xs"
        >
          {status === 'submitting' ? 'Updating...' : 'Update Password'}
        </button>
      </form>
    </div>
  );
};
