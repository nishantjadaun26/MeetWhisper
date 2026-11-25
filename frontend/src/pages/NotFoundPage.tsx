import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';

export const NotFoundPage: React.FC = () => (
  <div className="flex min-h-[70vh] flex-col items-center justify-center px-6 text-center">
    <span className="font-mono text-4xl font-bold text-[var(--accent-violet)] mb-2">404</span>
    <h1 className="text-lg font-semibold text-[var(--text-primary)] mb-2">Page not found</h1>
    <p className="text-xs text-[var(--text-secondary)] mb-6 max-w-sm">
      The page you requested does not exist or has been moved.
    </p>
    <Link
      to="/"
      className="btn-gradient !h-9 !px-4 !text-xs inline-flex items-center space-x-1.5"
    >
      <ArrowLeft className="h-3.5 w-3.5" />
      <span>Return Home</span>
    </Link>
  </div>
);
