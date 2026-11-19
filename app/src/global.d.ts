// Globais que o app expõe para teste E2E (scripts/smoke.js via CDP).
declare global {
  interface Window {
    /** true quando o App montou. O smoke espera isto antes de checar a tela. */
    __ready?: boolean
  }
}

export {}
