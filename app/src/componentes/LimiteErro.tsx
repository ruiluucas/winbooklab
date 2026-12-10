

import { Component, type ErrorInfo, type ReactNode } from 'react';

interface Props {
  children: ReactNode;

  onde?: string;
}

interface Estado {
  erro: Error | null;
}

export class LimiteErro extends Component<Props, Estado> {
  state: Estado = { erro: null };

  static getDerivedStateFromError(erro: Error): Estado {
    return { erro };
  }

  componentDidCatch(erro: Error, info: ErrorInfo): void {

    console.error(`[limite] falha em ${this.props.onde ?? 'app'}:`, erro, info.componentStack);
  }

  render(): ReactNode {
    const { erro } = this.state;
    if (!erro) return this.props.children;
    return (
      <div className="m-4 rounded-lg border border-red-800 bg-red-950/40 p-4 text-sm text-red-200">
        <p className="mb-1 font-semibold">
          Falha ao desenhar {this.props.onde ?? 'a tela'}
        </p>
        <pre className="mb-3 whitespace-pre-wrap break-words font-mono text-xs opacity-80">
          {erro.message}
        </pre>
        <button
          type="button"
          onClick={() => this.setState({ erro: null })}
          className="rounded bg-red-800 px-3 py-1 text-xs font-semibold text-white hover:bg-red-700"
        >
          Tentar de novo
        </button>
      </div>
    );
  }
}
