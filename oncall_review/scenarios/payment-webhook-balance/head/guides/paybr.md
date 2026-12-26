# Integração PayBr (webhooks v2) e saldos

Documentação de referência compartilhada entre o time de pagamentos e os parceiros.

## Entrega e retentativas

- Webhooks chegam em paralelo a partir de múltiplos workers no modelo *at-least-once*.
- A assinatura HMAC (`X-PayBr-Signature`) é validada no middleware antes da rota; chaves rotacionam a cada 90 dias com janela dupla de 7 dias.
- Respostas `2xx` encerram a entrega daquele `event_id`.
- Respostas `4xx` e `5xx` entram em fila de retentativa com backoff exponencial por até 24 horas.
- Timeout do lado do PayBr é de 5 segundos por tentativa.
- O cabeçalho `X-PayBr-Env` diferencia eventos de sandbox e produção em homologação.

## Eventos e formato do payload

Todos os eventos trazem `event_id` (único por ocorrência lógica), `event_type`, `restaurant_id` e `occurred_at` (sempre em UTC `Z`).

| Evento | Campos adicionais |
|---|---|
| `payment.confirmed` | `payment_id`, `amount_cents` |
| `payment.refunded` | `payment_id`, `amount_cents`, `refunded_cents` |
| `payout.scheduled` | `payout_id`, `scheduled_for` (não envia `payment_id` nem `amount_cents`) |
| `dispute.opened` | `dispute_id`, `reason_code` |

Em `payment.refunded`, `refunded_cents` informa o total acumulado já estornado daquele pagamento até o momento do evento, não apenas o valor da parcela estornada agora. Exemplo: em um pagamento de `6000` centavos, o primeiro estorno de R$ 15,00 chega com `refunded_cents: 1500`; um segundo estorno de R$ 20,00 chega com `refunded_cents: 3500`.

## Regras financeiras e fechamento

- Todos os valores monetários trafegam em centavos inteiros (BRL).
- Toda criação de restaurante já insere a linha correspondente em `restaurant_balances` com saldos zerados.
- Após o repasse semanal (toda quarta-feira), `available_cents` pode ficar legitimamente negativo caso chegue um estorno tardio.
- O extrato diário (`DailyLedger.settlement_date`) fecha no horário de Brasília (`UTC-3`, sem horário de verão no Brasil), das `00:00:00` às `23:59:59` locais, segundo a data em que a operação ocorreu.
- Timestamps de auditoria gravados no banco permanecem sempre em UTC.

## Clientes e cache

- O gateway valida o JWT de parceiro nas rotas `/v1/restaurants/{restaurant_id}/*` antes da rota executar.
- O app do restaurante 3.x (cerca de 70% dos parceiros ativos) consome `GET /v1/restaurants/{restaurant_id}/balance` esperando `{restaurant_id, available_cents, pending_cents, updated_at}`.
- O `BalanceCache` no Redis gerenciado opera com TTL de 10 minutos (`600 s`).
