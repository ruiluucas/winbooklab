
declare global {
  interface Window {

    stack?: import('./ipc/stack').StackApiPublica;

    __ready?: boolean
  }
}

export {}
