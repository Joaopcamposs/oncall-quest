# OnCall Quest: frontend

React 19 + Vite + TypeScript estrito + Tailwind v4 + TanStack Query + React Router. Contrato da API em `../docs/CONTRACT.md`.

## Rodar

```bash
pnpm install
pnpm dev            # http://localhost:5173, proxy /api -> http://localhost:8000 (API_PROXY_TARGET muda o alvo)
pnpm dev:mock       # sem backend: MSW com cenário de exemplo (VITE_USE_MOCKS=true)
pnpm test           # Vitest + Testing Library
pnpm typecheck && pnpm lint && pnpm build
```

## Estrutura

- `src/api/client.ts`: cliente tipado da API; `src/types.ts`: tipos do contrato.
- `src/pages/`: Home (cenários), Round (sala de guerra + resultado), Summary.
- `src/components/`: artefatos (`ArtifactView`, `CodeBlock` com Shiki), painel de investigação, glossário, resultado.
- `src/mocks/`: MSW (cenário de exemplo com 2 rodadas e 8 artefatos); também usado nos testes.
- `src/styles/`: classes Tailwind ligadas aos tokens do contrato (`bg-surface`, `text-muted`, `border-line`...). Não use cores fixas.

## Identidade visual

`src/main.tsx` importa hoje `styles/fallback-tokens.css`. Quando o PR de identidade visual (`src/brand/tokens.css`) entrar em `main`, troque essa linha (marcada `TODO(brand)`) e apague o fallback.

## Docker / compose

Ainda não há `docker-compose.yml` na `main`. Para plugar: serviço `frontend` com `node:22` rodando `pnpm install && pnpm dev --host`, porta 5173, e `API_PROXY_TARGET=http://backend:8000`.
