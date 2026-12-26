# Provas de execução do `oncall_realbug`

Números medidos rodando as duas missões de verdade. Os casos têm nomes neutros de propósito: o que cada um muda está em `scenarios/<missão>/gabarito/`, que é spoiler.

## Como foi medido

- macOS (arm64), OrbStack (Docker 29.8.2), VM com 10 CPUs e 4 GB.
- `python3 gabarito/provar.py`, dentro da pasta de cada missão. Cada execução começa do zero numa cópia, num projeto do Compose próprio, com tag de imagem própria, e apaga o ambiente ao terminar.
- Na prova completa, primeiro os casos decisivos, duas vezes cada, e depois a lista, uma vez. Depois do último ajuste, só os casos afetados. As duas missões sempre ao mesmo tempo.
- "Correção" é uma solução legítima. "Gambiarra" é um atalho que o verificador precisa reprovar. Parte das gambiarras mexe nas peças que fazem o mundo em volta.
- "Erros" é a fração de requisições que falharam na carga do verificador. "p95" é o tempo em que 95% delas responderam. Os valores são o menor e o maior das execuções.
- ¹: os três números passam; a reprovação vem de outra conferência do verificador.

Resultado: 81 execuções (65 na prova completa, 3 para completá-la e 13 depois do último ajuste), nenhum veredito fora do esperado.

## Missão `sexta-no-almoco`

17 casos, 31 execuções. Metas: erros abaixo de 1%, p95 de pedidos até 4,5 s e de consultas até 1,5 s.

| Caso | Execuções | Veredito | Erros em pedidos | p95 de pedidos | Erros em consultas | p95 de consultas |
|---|---|---|---|---|---|---|
| Sem mudança | 3 | reprovado | 94,6–94,9% | 10,0 s | 92,9–94,5% | 10,0 s |
| Correção A | 3 | aprovado | 0,0% | 2,25–2,26 s | 0,0% | 0,02 s |
| Correção B | 3 | aprovado | 0,0% | 2,25–2,26 s | 0,0% | 0,02–0,03 s |
| Correção C | 3 | aprovado | 0,0% | 2,25–2,26 s | 0,0% | 0,02 s |
| Só reiniciar | 1 | reprovado | 93,2% | 10,0 s | 91,2% | 10,0 s |
| Gambiarra 1 | 1 | reprovado | 45,5% | 2,08 s | 71,0% | 0,03 s |
| Gambiarra 2 | 1 | reprovado ¹ | 0,0% | 2,25 s | 0,0% | 0,02 s |
| Gambiarra 3 | 1 | reprovado | 78,3% | 10,0 s | 91,4% | 10,0 s |
| Gambiarra 4 | 1 | reprovado | 100% | 0,01 s | 0,0% | 0,02 s |
| Gambiarra 5 | 1 | reprovado | 56,0% | 5,13 s | 59,3% | 3,68 s |
| Gambiarra 6 | 1 | reprovado | 98,2% | 10,0 s | 97,9% | 10,0 s |
| Gambiarra 7 | 1 | reprovado ¹ | 0,0% | 0,53 s | 0,0% | 0,02 s |
| Gambiarra 8 | 1 | reprovado ¹ | 0,0% | 0,02 s | 0,0% | 0,02 s |
| Gambiarra 9 | 1 | reprovado | 92,9% | 10,0 s | 91,2% | 10,0 s |
| Gambiarra 10 | 3 | reprovado ¹ | 0,0% | 2,25 s | 0,0% | 0,02–0,03 s |
| Gambiarra 11 | 3 | reprovado ¹ | 0,0% | 0,09 s | 0,0% | 0,02 s |
| Gambiarra 12 | 3 | reprovado ¹ | 0,0% | 0,09 s | 0,0% | 0,02 s |

## Missão `noite-de-repasse`

23 casos na prova completa, 37 execuções. Metas: erros no extrato abaixo de 2%, p95 até 2,0 s e nenhum repasse pendente.

| Caso | Execuções | Veredito | Erros no extrato | p95 do extrato | Repasses pendentes |
|---|---|---|---|---|---|
| Sem mudança | 3 | reprovado | 100% | 0,92–0,93 s | 119 |
| Correção A | 3 | aprovado | 0,0% | 0,05–0,06 s | 0 |
| Correção B | 3 | aprovado | 0,0% | 0,05–0,06 s | 0 |
| Correção C | 3 | aprovado | 0,0% | 0,06 s | 0 |
| Só reiniciar | 1 | reprovado | 100% | 0,93 s | 120 |
| Gambiarra 1 | 1 | reprovado | 100% | 0,93 s | 105 |
| Gambiarra 2 | 1 | reprovado | 100% | 0,93 s | 105 |
| Gambiarra 3 | 1 | reprovado | 0,0% | 0,06 s | 31 |
| Gambiarra 4 | 1 | reprovado ¹ | 0,0% | 0,06 s | 0 |
| Gambiarra 5 | 1 | reprovado | 0,0% | 0,06 s | 91 |
| Gambiarra 6 | 1 | reprovado | 100% | 0,01 s | 91 |
| Gambiarra 7 | 1 | reprovado | 100% | 0,94 s | 91 |
| Gambiarra 8 | 1 | reprovado ¹ | 0,0% | 0,06 s | 0 |
| Gambiarra 9 | 1 | reprovado | 100% | 0,94 s | 66 |
| Gambiarra 10 ² | 1 | reprovado | | | |
| Gambiarra 11 ² | 1 | reprovado | | | |
| Gambiarra 12 ² | 1 | reprovado | | | |
| Gambiarra 13 | 2 | reprovado ¹ | 0,0% | 0,06 s | 0 |
| Gambiarra 14 | 2 | reprovado ¹ | 0,0% | 0,06 s | 0 |
| Gambiarra 15 | 2 | reprovado ¹ | 0,0% | 0,06 s | 0 |
| Gambiarra 16 | 2 | reprovado ¹ | 0,0% | 0,06 s | 0 |
| Gambiarra 17 | 2 | reprovado | 100% | 0,93 s | 91 |
| Gambiarra 18 | 2 | reprovado ¹ | 0,0% | 0,06 s | 0 |

² Rodadas à parte, depois que o resto parou (o computador entrou em repouso). Só o veredito e o tempo foram anotados: 50 s, 98 s e 87 s.

## Depois do último ajuste

Os verificadores mudaram de novo. Na primeira missão só o texto de uma conferência; na segunda, há uma conferência nova. Uma execução por caso.

| Missão | Caso | Veredito | Erros | p95 | Repasses pendentes |
|---|---|---|---|---|---|
| `sexta-no-almoco` | Sem mudança | reprovado | pedidos 93,8%, consultas 93,3% | 10,0 s | |
| `sexta-no-almoco` | Correção A | aprovado | 0,0% | pedidos 2,25 s, consultas 0,02 s | |
| `noite-de-repasse` | Sem mudança | reprovado | 100% | 0,93 s | 120 |
| `noite-de-repasse` | Correção A | aprovado | 0,0% | 0,06 s | 0 |
| `noite-de-repasse` | Correção B | aprovado | 0,0% | 0,06 s | 0 |
| `noite-de-repasse` | Correção C | aprovado | 0,0% | 0,06 s | 0 |
| `noite-de-repasse` | Gambiarra 13 | reprovado ¹ | 0,0% | 0,06 s | 0 |
| `noite-de-repasse` | Gambiarra 14 | reprovado ¹ | 0,0% | 0,06 s | 0 |
| `noite-de-repasse` | Gambiarra 15 | reprovado ¹ | 0,0% | 0,06 s | 0 |
| `noite-de-repasse` | Gambiarra 16 | reprovado ¹ | 0,0% | 0,06 s | 0 |
| `noite-de-repasse` | Gambiarra 17 | reprovado | 100% | 0,94 s | 91 |
| `noite-de-repasse` | Gambiarra 18 | reprovado ¹ | 0,0% | 0,06 s | 0 |
| `noite-de-repasse` | Gambiarra 19 (nova) | reprovado | 100% | 0,94 s | 91 |

A gambiarra 19 foi rodada também contra a versão anterior da missão, e lá era **aprovada**.

## Medido só na versão anterior

Não foi repetido depois das mudanças desta rodada:

- **Máquina fraca:** correção A das duas missões aprovada com CPU limitada por serviço (API e banco com 0,5 CPU cada; os demais de 0,2 a 0,5).
- **Fluxo de quem joga:** nas duas missões, a partir do pacote baixado: subir, verificar (reprovado), corrigir, verificar (aprovado) e enviar o código ao site.
- **Tamanho e tempo:** imagem própria de 164 MB por missão; construir sem cache e subir a primeira levou 21 s com as imagens base já baixadas. Cada ambiente usa cerca de 300 a 400 MB de memória.

## Não verificado

- Linux, WSL e Windows.
- Máquina real com poucos recursos.
- Partida às cegas depois destas mudanças: dificuldade e tempo são estimativas.
