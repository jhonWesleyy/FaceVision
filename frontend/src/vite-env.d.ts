/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** URL base do backend. Vazio/ausente = chamadas relativas via proxy do Vite. */
  readonly VITE_API_URL?: string;
}
