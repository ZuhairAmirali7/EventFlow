import { Component, type ErrorInfo, type ReactNode } from 'react';

export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  componentDidCatch(error: Error, info: ErrorInfo) { console.error('Unhandled UI error', error, info.componentStack); }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div role="alert" className="flex min-h-screen flex-col items-start justify-center bg-bg px-6 sm:items-center sm:text-center">
        <h1 className="font-serif text-title-sm font-normal text-ink sm:text-title">Something went wrong</h1>
        <p className="mt-3 max-w-md text-body text-secondary">An unexpected error occurred. You can reload the page or go back to the home page</p>
        <p className="mt-3 max-w-md font-mono text-meta text-muted [overflow-wrap:anywhere]">{this.state.error.message}</p>
        <div className="mt-8 flex gap-3">
          <button type="button" className="h-10 rounded-control bg-accent px-4 text-body font-medium text-white transition-colors hover:bg-accent-hover" onClick={() => window.location.reload()}>Reload page</button>
          <a href="/" className="inline-flex h-10 items-center rounded-control border border-line bg-paper px-4 text-body font-medium text-ink transition-colors hover:bg-raised">Go home</a>
        </div>
      </div>
    );
  }
}
