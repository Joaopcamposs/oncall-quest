# Banco parceiro: API de PIX

Documentação do provedor. O banco é de outra empresa: não dá para mudar o comportamento dele. O contrato é só o que está neste documento.

## `POST /transfers`

Cabeçalho `Idempotency-Key` e corpo `{"pix_key", "amount_cents", "reference"}`.

| Resposta | Significado |
|---|---|
| 200 | transferência feita: `{"transfer_id", "reference", "amount_cents"}` |
| 409 | a mesma `Idempotency-Key` já foi usada com outros dados |
| 422 | recusada em definitivo (por exemplo, conta encerrada) |
| 429 | limite de chamadas estourado |
| 502, 503, 504 | problema passageiro. A transferência pode ou não ter sido feita |

Repetir uma `Idempotency-Key` devolve a transferência original, sem transferir de novo.

## `GET /transfers?reference=...`

Lista as transferências com aquela `reference`.

## `GET /accounts/{pix_key}`

`{"status": "ativa"}` ou `{"status": "encerrada"}`.

## Limite

20 chamadas por segundo por empresa. Acima disso, 429. As chamadas recusadas também contam para o limite.
