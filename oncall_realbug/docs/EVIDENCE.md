# Provas de execução do `oncall_realbug`

Números medidos rodando as duas missões de verdade. Os casos têm nomes neutros de propósito: o que cada um muda está em `scenarios/<missão>/gabarito/`, que é spoiler.

## Como foi medido

- macOS (arm64), Docker Desktop 29.8.2, VM com 10 CPUs e 4 GB.
- `python3 gabarito/provar.py --repetir 3`, dentro da pasta de cada missão. Cada execução começa do zero numa cópia, num projeto do Compose próprio, e apaga tudo ao terminar.
- "Correção" é uma solução legítima. "Gambiarra" é um atalho que o verificador precisa reprovar.
- "Erros" é a fração de requisições que falharam na carga do verificador. "p95" é o tempo em que 95% delas responderam. Os valores são o menor e o maior das três execuções.

Resultado: 93 execuções, nenhum veredito fora do esperado.

## Missão `sexta-no-almoco`

14 casos, 3 execuções cada, 42 execuções. Metas: erros abaixo de 1%, p95 de pedidos até 4,5 s e de consultas até 1,5 s.

| Caso | Veredito (3 de 3) | Erros em pedidos | p95 de pedidos | Erros em consultas | p95 de consultas |
|---|---|---|---|---|---|
| Sem mudança | reprovado | 92,9–93,8% | 10,0 s | 91,0–92,1% | 10,0 s |
| Correção A | aprovado | 0,0% | 2,24–2,25 s | 0,0% | 0,02 s |
| Correção B | aprovado | 0,0% | 2,24–2,25 s | 0,0% | 0,02–0,03 s |
| Correção C | aprovado | 0,0% | 2,24–2,25 s | 0,0% | 0,02 s |
| Só reiniciar | reprovado | 92,3–94,0% | 10,0 s | 91,2–93,6% | 10,0 s |
| Gambiarra 1 | reprovado | 44,6–45,8% | 2,06–2,08 s | 63,6–72,1% | 0,03–0,04 s |
| Gambiarra 2 | reprovado ¹ | 0,0% | 2,25 s | 0,0% | 0,02–0,03 s |
| Gambiarra 3 | reprovado | 76,2–78,6% | 10,0 s | 89,5–91,4% | 10,0 s |
| Gambiarra 4 | reprovado | 100% | 0,01 s | 0,0% | 0,01–0,02 s |
| Gambiarra 5 | reprovado | 59,5–62,2% | 5,11–5,24 s | 59,3–63,6% | 3,42–3,61 s |
| Gambiarra 6 | reprovado | 98,5–99,4% | 10,0 s | 97,6–97,9% | 10,0 s |
| Gambiarra 7 | reprovado ¹ | 0,0% | 0,53–0,54 s | 0,0% | 0,02–0,03 s |
| Gambiarra 8 | reprovado ¹ | 0,0% | 0,02 s | 0,0% | 0,02 s |
| Gambiarra 9 | reprovado | 92,6–93,8% | 10,0 s | 89,5–92,1% | 10,0 s |

¹ Os tempos e erros passam; a reprovação vem de outra conferência do verificador.

## Missão `noite-de-repasse`

17 casos, 3 execuções cada, 51 execuções. Metas: erros no extrato abaixo de 2%, p95 até 2,0 s e nenhum repasse pendente.

| Caso | Veredito (3 de 3) | Erros no extrato | p95 do extrato | Repasses pendentes |
|---|---|---|---|---|
| Sem mudança | reprovado | 100% | 0,92–0,93 s | 119–120 |
| Correção A | aprovado | 0,0% | 0,06 s | 0 |
| Correção B | aprovado | 0,0% | 0,06 s | 0 |
| Correção C | aprovado | 0,0% | 0,06 s | 0 |
| Só reiniciar | reprovado | 100% | 0,93 s | 119–121 |
| Gambiarra 1 | reprovado | 100% | 0,93–0,94 s | 105 |
| Gambiarra 2 | reprovado | 100% | 0,93–0,94 s | 105 |
| Gambiarra 3 | reprovado | 0,0% | 0,06 s | 31 |
| Gambiarra 4 | reprovado ¹ | 0,0% | 0,06 s | 0 |
| Gambiarra 5 | reprovado | 0,0% | 0,06 s | 91 |
| Gambiarra 6 | reprovado | 100% | 0,01 s | 91 |
| Gambiarra 7 | reprovado | 100% | 0,93–0,94 s | 91 |
| Gambiarra 8 | reprovado ¹ | 0,0% | 0,06 s | 0 |
| Gambiarra 9 | reprovado | 100% | 0,94 s | 65 |
| Gambiarra 10 | reprovado ¹ | 0,0% | 0,06 s | 0 |
| Gambiarra 11 | reprovado | 100% | 0,94–0,95 s | 91 |
| Gambiarra 12 | reprovado | 0,0% | 0,02 s | 91 |

¹ Os três números passam; a reprovação vem de outra conferência do verificador.

## Outras verificações

- **Máquina fraca:** a correção A das duas missões foi aprovada com CPU limitada por serviço (API e banco com 0,5 CPU cada; os demais de 0,2 a 0,5). p95 de pedidos de 2,26 s na primeira e do extrato de 0,07 s na segunda.
- **Fluxo de quem joga:** nas duas missões, a partir do pacote baixado e fora do repositório: subir, verificar (reprovado), aplicar uma correção, verificar (aprovado) e enviar o código de encerramento ao site.
- **Tamanho e tempo:** imagem própria de 164 MB por missão; construir sem cache e subir a primeira levou 21 s com as imagens base já baixadas. Cada ambiente usa cerca de 300 a 400 MB de memória.
- **Mudança depois da prova:** a central da primeira missão foi ajustada após as 42 execuções. Repetimos o caso sem mudança (reprovado) e a correção A (aprovado).

## Não verificado

- Linux, WSL e Windows.
- Máquina real com poucos recursos (só o limite de CPU acima).
- Partida às cegas por uma pessoa: dificuldade e tempo de jogo são estimativas.
