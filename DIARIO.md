# Diário da raiz

Decisões que valem para o repositório inteiro. O histórico do jogo original está em [oncall_quest/DIARIO.md](oncall_quest/DIARIO.md); cada módulo tem o seu.

## Separação em módulos (2026-12-26)

- **Uma pasta por jogo e uma shell fina** (decisão do dono): código totalmente separado no mesmo repo e no mesmo deploy. Duplicar é aceito; em comum, só `brand/tokens.css`.
- **Aplicação montada, não router incluído:** cada módulo é um FastAPI próprio em `app.mount("/<slug>")`. Handlers de erro, middleware e Swagger de um não alcançam o outro. Custo: `lifespan` de aplicação montada não roda, e o caminho chega com o prefixo (o middleware de cache precisou descontá-lo).
- **`/api` responde direto, sem redirecionar:** a API do jogo original já estava publicada nesse endereço. O alias desfaz o prefixo e entrega à mesma aplicação de `/quest`; páginas antigas (`/play`, `/summary`, `/docs`, `/redoc`) redirecionam. Uma partida criada pela versão anterior foi continuada pela nova, no mesmo banco.
- **Verificador próprio no lugar do `import-linter`:** ele exige a lista de módulos na configuração, e remover um módulo passaria a mexer em mais um arquivo. O teste acha as pastas sozinho e cobre também o front.
- **Nomes dos jobs de CI preservados:** `checks` e `frontend` são obrigatórios na proteção da `main`. Uma matriz por módulo mudaria os nomes e travaria os merges, então um job só percorre os módulos.
- **Um lockfile de front por módulo:** um workspace pnpm economizaria instalação, mas amarraria as versões de todos.
- **Sem volume de cenários no Compose:** montar a pasta de cada módulo criaria mais um lugar para editar ao remover um deles. Para editar conteúdo com reload, use `make run`.
- **`test_golden` de 205 s para cerca de 20 s:** cada caso carregava todos os cenários de novo; agora divide a aplicação, com uma partida por caso.
- **Pacote de deploy testado como a CLI o monta:** a revisão final achou que um `.env.example` exigido por um módulo na subida nunca chega ao FastAPI Cloud, e isso derrubaria todos os jogos. CI, testes e Docker não viam, porque leem o repo. O teste usa a função da própria CLI para escolher os arquivos.

## Ícone na tela de início (2027-01-01)

- **O iPhone mostrava só um "O":** o iOS ignora favicon em SVG e, sem `apple-touch-icon`, desenha a primeira letra do título. Agora há PNG gerado de `app/static/icon.svg` (o símbolo da marca, sangrado até a borda) e manifest na home.
- **Ícone servido na raiz:** o iOS procura `/apple-touch-icon.png` por convenção quando a página não o declara. Assim os módulos ganham o ícone sem apontar para arquivo da shell; cada um declara só o próprio nome e a tela cheia.
- **Barra de status `black`, não `black-translucent`:** a translúcida põe a página embaixo do relógio e exigiria `safe-area` em todo cabeçalho e barra fixa dos módulos.
- **Ícone já instalado não se atualiza:** é preciso remover da tela de início e adicionar de novo.
