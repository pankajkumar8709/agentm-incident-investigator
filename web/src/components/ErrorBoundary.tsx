import { Component, type ErrorInfo, type ReactNode } from 'react';

interface Props {
  children: ReactNode;
  /** Custom fallback; receives the error and a reset callback. */
  fallback?: (error: Error, reset: () => void) => ReactNode;
  label?: string;
}
interface State {
  error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(`[ErrorBoundary${this.props.label ? `:${this.props.label}` : ''}]`, error, info.componentStack);
  }

  reset = () => this.setState({ error: null });

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    if (this.props.fallback) return this.props.fallback(error, this.reset);
    return (
      <div role="alert" className="m-4 rounded-lg border border-bad/40 bg-bad/10 p-4 text-sm">
        <div className="font-semibold text-bad">Something broke{this.props.label ? ` in ${this.props.label}` : ''}</div>
        <div className="mt-1 font-mono text-xs text-white/70">{error.message}</div>
        <button className="btn mt-3" onClick={this.reset}>
          Try again
        </button>
      </div>
    );
  }
}
