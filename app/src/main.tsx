// main.tsx — monta o React. Nenhum dado passa por aqui: o store é alimentado
// pelo cliente WS (hooks/useMercado + store/mercado).
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { instalarSuperficie } from './superficie';
import './styles.css';

const raiz = document.getElementById('root');
if (!raiz) throw new Error('#root ausente no index.html');

// Superfície de teste E2E (só em dev; no build é no-op).
instalarSuperficie();

createRoot(raiz).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
