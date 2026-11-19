/** Reexportações dos primitivos do modal. A implementação mora nos arquivos acima. */
export { Campo } from './Campo';
export { Select, Botao, type Opcao } from './Controles';
// `FundoModal`/`useEsc` saíram junto com o modal caseiro: quem faz overlay,
// Esc, foco preso e devolver foco agora é o Radix (ver `ui/dialog.tsx`).
