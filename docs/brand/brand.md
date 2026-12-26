# OnCall Quest — guia de identidade visual

**Nome:** OnCall Quest. **Subtítulo:** Plantão Dev Game (sempre abaixo ou depois do nome, nunca dentro do logo).
Preview ao vivo: `docs/brand/preview.html` (abra direto no navegador; botão alterna escuro/claro). Screenshots em `docs/brand/screenshots/`.

## Conceito: "pager às 3 da manhã"

Estética de **terminal/pager de madrugada**. Fundo azul-noite, títulos em monoespaçada, **âmbar** como cor de destaque (o pager aceso), verde-terminal para sucesso, vermelho para crítico. É a sensação de estar sozinho no plantão com o dashboard piscando, mas com um sorriso de canto: o tom é tensão divertida, não painel corporativo.

**Símbolo:** um prompt `>_` dentro de um tile escuro, com um ponto âmbar de alerta e um arco de sinal no canto (o "bip" chegando). Lê-se como terminal + alerta, funciona em 16 px (a versão favicon remove o arco e engrossa os traços) e em tamanho grande.
Escolhi o prompt em vez de um pager ou relógio literal porque é reconhecível por qualquer dev, simples de desenhar em poucos traços e escala bem.

## Ativos

| Arquivo | Uso |
|---|---|
| `logo.svg` | horizontal (símbolo + "OnCall Quest"), para fundo **escuro**. "OnCall" usa `var(--logo-fg, #E8ECF4)`: inline, defina `--logo-fg`; como `<img>`, fica claro. |
| `logo-light.svg` | mesma peça para fundo **claro** (texto `#131A2B`, "Quest" `#A65000`). |
| `logo-mark.svg` | só o símbolo, quadrado 64x64. |
| `favicon.svg` | símbolo simplificado para 16/32 px. |

SVG escritos à mão, sem raster. O texto do logo está convertido em paths (JetBrains Mono Bold, licença OFL), então não depende de fonte instalada. Cópias em `<modulo>/frontend/src/brand/` e `app/static/`.

## Paleta

Os nomes das variáveis são fixos por `brand/tokens.css`, na raiz: é o único arquivo que os módulos têm em comum.

| Token | Escuro (padrão) | Claro (`[data-theme="light"]`) | Uso |
|---|---|---|---|
| `--color-bg` | `#0A0F1C` | `#F7F5EF` | fundo da página |
| `--color-surface` | `#111A2E` | `#FFFFFF` | cards, painéis |
| `--color-surface-2` | `#18233D` | `#EFEBE1` | barras de painel, hover, mensagem do jogador |
| `--color-border` | `#2A3858` | `#CFC9B8` | bordas e divisórias |
| `--color-text` | `#E8ECF4` | `#131A2B` | texto principal |
| `--color-text-muted` | `#9DA9C2` | `#4F596E` | texto secundário, legendas |
| `--color-accent` | `#FFB020` | `#A65000` | CTA, links, títulos de seção, foco (o "pager aceso") |
| `--color-accent-contrast` | `#1A1203` | `#FFFFFF` | texto sobre `--color-accent` |
| `--color-ok` | `#3DDC84` | `#0B7A3E` | sucesso, resposta certa, tag "ok" |
| `--color-warn` | `#FFD166` | `#855400` | atenção, dificuldade média, relógio |
| `--color-danger` | `#FF6B6B` | `#C62828` | crítico, erro, derrota |

O âmbar claro é um laranja mais escuro de propósito: o âmbar vivo não passaria em contraste sobre fundo claro.

### Razões de contraste (WCAG 2.x)

Todas passam AA (4,5:1 para texto normal).

| Par | Escuro: bg / surface / surface-2 | Claro: bg / surface / surface-2 |
|---|---|---|
| `text` | 16,15 / 14,64 / 13,17 | 15,91 / 17,35 / 14,58 |
| `text-muted` | 8,09 / 7,34 / 6,60 | 6,45 / 7,03 / 5,91 |
| `accent` (texto/link) | 10,46 / 9,48 / 8,53 | 5,11 / 5,57 / 4,68 |
| `ok` | 10,72 / 9,72 / 8,74 | 4,98 / 5,43 / 4,56 |
| `warn` | 13,26 / 12,03 / 10,82 | 5,90 / 6,43 / 5,40 |
| `danger` | 6,89 / 6,25 / 5,62 | 5,16 / 5,62 / 4,72 |
| `accent-contrast` sobre `accent` (botão) | 10,15 | 5,57 |

`--color-border` é decorativa (não carrega informação sozinha); estados não dependem só de cor (as tags têm texto e ponto).

## Tipografia (Google Fonts, livres)

- **Títulos, rótulos, código:** JetBrains Mono (500, 700) → `--font-mono`.
- **Texto corrido e formulários:** Inter (400, 500, 600) → `--font-sans`.

Carregamento: já incluso no topo de `tokens.css`:

```css
@import url("https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@500;700&display=swap");
```

Se preferir evitar o `@import` (bloqueia render), use `<link rel="preconnect">` + `<link rel="stylesheet">` com a mesma URL no `index.html`. Fallbacks de sistema estão nas variáveis. Escala sugerida: 12 / 14 / 16 / 20 / 24 / 32 px; títulos mono com `letter-spacing: -0.01em`.

## Espaçamento, raio, sombra

- Espaço em múltiplos de 4 px: 4, 8, 12, 16, 24, 32, 48. Padding de card 20 px; gap de grid 14–16 px.
- `--radius: 10px` para botões, cards e painéis; tags em pílula (999px).
- `--shadow`: sombra funda no escuro, suave no claro. Use só em cards elevados e painéis, não em tudo.
- Foco visível: `outline: 2px solid var(--color-accent); outline-offset: 2px`.

## Tom de voz

Português do Brasil, segunda pessoa direta, frases curtas, humor seco de quem já foi acordado pelo pager. Nunca culpe o jogador; nunca use jargão corporativo.

1. **CTA:** "Iniciar plantão" (alternativas: "Atender o pager", "Assumir o plantão").
2. **Erro:** "Eita, o servidor não respondeu. Irônico, num jogo sobre isso. Tenta de novo?"
3. **Estado vazio:** "Nenhum incidente por aqui. Aproveita o silêncio: ele não dura."
4. **Vitória:** "Sistema estável. 03:52. Você merece um café (e um post-mortem sem culpados)."
5. **Derrota:** "O pager continua tocando. Revisa as pistas e volta ao plantão."

## Regras do logo

- **Área de respiro:** altura do ponto âmbar (≈ 1/8 da altura do símbolo) × 2 em todos os lados; na prática, deixe no mínimo metade da altura do símbolo livre.
- **Tamanho mínimo:** logo horizontal 120 px de largura; símbolo 16 px (use `favicon.svg` abaixo de 32 px).
- **Fundo:** `logo.svg` em fundos escuros, `logo-light.svg` em fundos claros. O tile do símbolo é `#0A0F1C`, então sobre o fundo escuro da app ele some na borda: aceitável, pois o `>_` âmbar segura a forma.
- **Proibido:** esticar ou distorcer; recolorir o símbolo fora da paleta; trocar a fonte do texto; adicionar sombra, brilho ou contorno; rotacionar; colocar sobre fotos ou fundos com pouco contraste; usar âmbar para "OnCall" e branco para "Quest" (a ordem é fixa); colocar o subtítulo dentro do logo.
