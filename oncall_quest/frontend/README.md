# OnCall Quest: frontend

React 19 + Vite + TypeScript estrito + Tailwind v4 + TanStack Query + React Router. Contrato da API em `../docs/CONTRACT.md`.

## Rodar

```bash
pnpm install
pnpm dev            # http://localhost:5173/quest/, proxy /api -> http://localhost:8000 (API_PROXY_TARGET muda o alvo)
pnpm dev:mock       # sem backend: MSW com cenário de exemplo (VITE_USE_MOCKS=true)
pnpm test           # Vitest + Testing Library
pnpm typecheck && pnpm lint && pnpm build
```

## Estrutura

- `src/api/client.ts`: cliente tipado da API; `src/types.ts`: tipos do contrato.
- `src/pages/`: Home (cenários), Round (sala de guerra + resultado), Summary.
- `src/components/`: artefatos (`ArtifactView`, `CodeBlock` com Shiki), painel de investigação, glossário, resultado.
- `src/mocks/`: MSW (cenário de exemplo com 2 rodadas e 6 artefatos); também usado nos testes.
- `src/styles/`: classes Tailwind ligadas aos tokens do contrato (`bg-surface`, `text-muted`, `border-line`...). Não use cores fixas.

## Identidade visual

`src/main.tsx` importa `brand/tokens.css`, na raiz do repo (paleta, fontes e tema escuro/claro via `[data-theme]`). O cabeçalho usa `brand/logo.svg` no tema escuro e `brand/logo-light.svg` no claro; o favicon é `brand/favicon.svg`. Títulos em JetBrains Mono, texto em Inter. A escolha de tema fica em `localStorage` (`lib/theme.ts`). Guia completo em `../docs/brand/brand.md`.

## Partida perdida

Um 404 de sessão em qualquer tela limpa a sessão salva (e os artefatos abertos dela) e mostra "Partida não encontrada" com o botão Recomeçar (`components/SessionLost.tsx`). Erros da API chegam como `{"error": "...", "details"?: [...]}`; o cliente mostra o campo `error`.

## Build e produção

`pnpm build` gera `dist/` com assets com hash em `/quest/assets/`. Em produção o FastAPI serve esse `dist` (e a API em `/api`) no mesmo processo; não há serviço de frontend separado no compose. O `mockServiceWorker.js` fica em `mock-public/` e só é servido em `pnpm dev:mock`; o MSW não entra no build.
