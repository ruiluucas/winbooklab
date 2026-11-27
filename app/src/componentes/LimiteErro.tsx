// LimiteErro — para o app não ficar em branco quando um componente lança.
//
// POR QUE EXISTE
//   Medido (27/11): a tela do app piscava, o bookmap desenhava uma vez e
//   depois tudo ficava na cor do fundo — inclusive ao trocar para outra tela.
//   Sem `ErrorBoundary`, uma exceção em qualquer componente desmonta a ÁRVORE
//   INTEIRA do React e o usuário vê o fundo do `body`. Não havia nenhum
//   `componentDidCatch`/`getDerivedStateFromError` no projeto.
//
//   Com um limite, a falha fica contida: a tela mostra O QUE quebrou (mensagem
//   e componente) e oferece recarregar, em vez de apagar o app todo.
//
// O QUE ELE **NÃO** FAZ
//   Não captura erro do laço rAF / canvas: esses não passam pelo React. Para
//   eles existe o try/catch em `useCanvas.desenhar` e `desenho.erro`.
import { Component, type ErrorInfo, type ReactNode } from 'react';

interface Props {
  children: ReactNode;
  /** Nome do bloco, para a mensagem dizer ONDE quebrou. */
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
    // O console é a fonte para o operador (DevTools) e para o log do Electron.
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
