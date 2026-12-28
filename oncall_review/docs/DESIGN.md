# OnCall Review: desenho do jogo

Code review às cegas. O jogador recebe um pull request de backend Python, marca linhas no diff, diz que tipo de problema vê em cada uma e envia a revisão. Depois vê o que achou, o que deixou passar e o que apontou sem motivo.

## Como se joga

1. **Escolher o PR.** A lista mostra título, dificuldade, tempo estimado e tamanho do diff (arquivos alterados, fora os arquivos de referência). Quando o PR já foi jogado neste navegador, mostra também a nota da primeira revisão (`Primeira revisão: 62, B`). Nunca diz quantos problemas existem nem de que tipo.
2. **Ler o contexto.** Descrição curta e honesta do PR, escrita pelo autor, um contexto breve e neutro sobre o serviço e os arquivos de referência sem mudança neste PR (como `docs/*.md`, modelos e contratos de clientes). Tudo que a correção usa está nesses arquivos ou no código.
3. **Revisar.** Diff unificado por arquivo, com o arquivo inteiro à disposição. Documentos Markdown de referência exibem o rótulo "Referência, sem mudança neste PR.", ficam fora do contador do diff e não aceitam marcação. Tocar numa linha do diff abre o painel: categoria (obrigatória) e anotação livre (opcional, só para a própria pessoa comparar depois; não vale nota). Uma marcação por linha; dá para editar e apagar.
4. **Enviar.** Escolher o veredito (aprovar, ou pedir mudanças) e confirmar. Uma revisão por partida.
5. **Resultado.** Nota, contas da nota, o diff anotado e, por problema: o que é, como quebra em produção (sequência concreta) e como corrigir. Marcação sem problema recebe o motivo de a linha estar certa, quando o cenário tem um.

O resultado revela o gabarito e permite abrir outra partida do mesmo PR: é modo de treino e permanece assim por decisão de produto. Para preservar a avaliação inicial, o navegador guarda em `localStorage` (`oncall-review:first-results`) a nota e o conceito da **primeira** revisão concluída de cada PR, exibindo-a na lista sem sobrescrevê-la em tentativas posteriores. Partida em andamento e rascunho sobrevivem a recarregar a página.

## Categorias

Lista fixa, igual em todos os PRs, com uma frase de explicação cada (visível ao escolher). Ids em inglês, rótulos em português. Cobrem o que aparece em backend: concorrência, transação e consistência, consulta ineficiente, autorização e vazamento de dados, injeção e entrada não confiável, tratamento de erro, idempotência e repetição, recursos e limites (conexão, memória, timeout), data e fuso, dinheiro e arredondamento, cache desatualizado, contrato e compatibilidade, lógica de negócio. As fronteiras entre categorias próximas ficam escritas na explicação.

## Nota

Os problemas de um PR somam 100 pontos, com peso por gravidade.

| Situação | Pontos |
|---|---|
| Linha certa (ou a até 3 linhas no mesmo trecho do diff) e categoria aceita | peso inteiro |
| Linha aceita exata, categoria errada | metade do peso |
| Problema não marcado | 0 |
| Marcação sem problema | desconta 10 |
| Observação válida, mas menor (prevista no gabarito) | 0, sem desconto |
| Marcação repetida do mesmo problema, com categoria aceita | 0, sem desconto |
| Marcação repetida do mesmo problema, com categoria errada, quando outra já acertou | desconta 10 |
| Aprovar um PR que tem problema grave | desconta 20 |

Mínimo 0. Faixas: S a partir de 90, A de 75, B de 55, C abaixo. No máximo 20 marcações por revisão. A tolerância de 3 linhas vale só para acerto com categoria aceita (por exemplo, marcar uma linha acima do erro com a categoria certa dá peso inteiro; com categoria errada desconta 10, pois metade do peso vale apenas na linha aceita exata). Linhas corretas suspeitas nunca são convertidas em acerto por proximidade; linhas de observação menor podem virar acerto quando estão a até 3 linhas com categoria aceita. Quando uma marcação é descontada e há um problema não achado no mesmo arquivo a até 15 linhas com a mesma categoria, o resultado informa "Perto: o problema está na linha N" (sem alterar a nota). As regras ficam visíveis para o jogador antes de enviar.

Consequência que os testes garantem: marcar tudo, marcar uma linha por trecho ou repetir a mesma categoria em toda parte nunca passa de C.

## Formato do cenário

```text
scenarios/<id>/
  scenario.yaml    o que o jogador vê: título, resumo, dificuldade, minutos, dados do PR, descrição, contexto
  base/            arquivos antes do PR
  head/            arquivos depois do PR
  gabarito.yaml    problemas, linhas aceitas, categorias aceitas, explicações, linhas corretas suspeitas, revisões de exemplo
```

O diff é calculado de `base/` e `head/` na subida. Assim o código é real: dá para executá-lo e provar que cada problema existe.

O gabarito aponta linhas pelo **texto exato** (arquivo, lado `old` ou `new`, trecho e ocorrência quando se repete), não pelo número. Cada problema aceita todas as linhas em que um revisor razoável comentaria: a que causa, a que deveria mudar e a assinatura ou o `with` que a contém, se for o caso.

Validação na subida: texto apontado existe e está visível no diff, pesos somam 100, categorias existem, linhas de problemas diferentes não se sobrepõem, toda revisão de exemplo produz a nota declarada.

## API (`/review/api`)

| Rota | Resposta |
|---|---|
| `GET /scenarios` | lista para a tela inicial |
| `GET /categories` | categorias com rótulo e explicação, e as regras da nota |
| `POST /sessions` `{scenario_id}` | `201 {session_id}` |
| `GET /sessions/{sid}` | cenário, contexto, arquivos com linhas do diff, e o resultado se já enviada |
| `POST /sessions/{sid}/review` `{verdict, comments: [{file, side, line, category, note?}]}` | resultado; `409` na segunda vez; `404` se a partida não existir ou tiver sido apagada |
| `DELETE /sessions/{sid}` | `204` sem corpo; `404` se não existir |

O gabarito, a quantidade de problemas e a palavra "gabarito" não aparecem em resposta alguma antes do envio. Sem vazamento também nos erros: linha fora do diff é 422 sem dica.

## Celular

- Cada linha do diff é um alvo de toque inteiro; o número da linha fica fixo ao rolar o código para o lado.
- Padrão no celular: quebra de linha visual em espaços, com recuo da continuação; um botão alterna para rolagem horizontal por arquivo. Nunca quebra no meio de um identificador que caiba na tela.
- O painel de marcação sobe de baixo, com a linha escolhida visível acima dele e o campo de texto acima do teclado (`visualViewport`).
- Navegação entre arquivos e contador de marcações sempre ao alcance.

## Aceite

- Três PRs de dificuldades diferentes (fácil, médio, difícil), com código que roda e problemas demonstrados por teste (unitário e de integração em Postgres quando envolve concorrência/travas).
- Testes: nota (tabela acima inteira), estratégias de burla, vazamento de gabarito, sessão única, validação de conteúdo, e as revisões de exemplo.
- Partida completa no navegador em desktop e celular (retrato e paisagem), sem erro de console ou HTTP.
