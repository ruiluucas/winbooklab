// main.tsx — monta o React. Nenhum dado passa por aqui: o store é alimentado
// pelo cliente WS (hooks/useMercado + store/mercado).
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { TooltipProvider } from './componentes/Tooltip';
import { instalarSuperficie } from './superficie';
import './styles.css';

const raiz = document.getElementById('root');
if (!raiz) throw new Error('#root ausente no index.html');

// Superfície de teste E2E (só em dev; no build é no-op).
instalarSuperficie();

// TooltipProvider do Radix: um só para a árvore inteira. Ele guarda o atraso
// compartilhado — passar o mouse por uma fileira de ícones abre o segundo na
// hora, em vez de esperar 150 ms de novo em cada um.
createRoot(raiz).render(
  <StrictMode>
    <TooltipProvider skipDelayDuration={300}>
      <App />
    </TooltipProvider>
  </StrictMode>,
);
