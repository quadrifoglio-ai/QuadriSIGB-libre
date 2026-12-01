// Déclaration ambiante pour qz-tray : la bibliothèque (impression directe via
// QZ Tray) ne fournit pas ses propres types TypeScript. On décrit ici la
// surface réellement utilisée dans src/lib/print.ts.
declare module 'qz-tray' {
  interface QzConfig {
    [key: string]: unknown
  }

  interface QzSecurity {
    // Deux styles d'API sont acceptés par qz-tray : un callback renvoyant une
    // promesse (utilisé ici) ou un callback style resolver (resolve, reject).
    setCertificatePromise(resolver: () => Promise<string> | string): void
    setSignaturePromise(resolver: (toSign?: string) => Promise<string> | string): void
  }

  interface QzWebsocket {
    isActive(): boolean
    connect(options?: { retries?: number; delay?: number }): Promise<void>
    disconnect(): Promise<void>
  }

  interface QzPrinters {
    getDefault(): Promise<string>
    find(query?: string): Promise<string | string[]>
  }

  interface QzConfigs {
    create(printer: string, options?: Record<string, unknown>): QzConfig
  }

  interface Qz {
    security: QzSecurity
    websocket: QzWebsocket
    printers: QzPrinters
    configs: QzConfigs
    print(config: QzConfig, data: unknown): Promise<void>
  }

  const qz: Qz
  export default qz
}
