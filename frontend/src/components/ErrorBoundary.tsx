import { Component, type ReactNode } from "react";

interface State {
  error: Error | null;
}

/** Keeps a render error from blanking the whole portal. */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  render() {
    if (this.state.error) {
      return (
        <div className="view">
          <div className="alert red">
            <strong>Something went wrong while rendering this view.</strong>
            <div className="small">{this.state.error.message}</div>
          </div>
          <div>
            <button className="button" onClick={() => this.setState({ error: null })}>
              Try again
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
