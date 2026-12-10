

import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { TooltipProvider } from './componentes/Tooltip';
import { instalarSuperficie } from './superficie';
import './styles.css';

const raiz = document.getElementById('root');
if (!raiz) throw new Error('#root ausente no index.html');

instalarSuperficie();

createRoot(raiz).render(
  <StrictMode>
    <TooltipProvider skipDelayDuration={300}>
      <App />
    </TooltipProvider>
  </StrictMode>,
);
