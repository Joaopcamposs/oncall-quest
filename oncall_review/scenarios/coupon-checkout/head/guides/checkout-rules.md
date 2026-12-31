# Regras de checkout e financeiro

Referência de negócio e operação do serviço `coupon-checkout`.

## Valores e moeda

- `subtotal_cents` chega calculado pelo catálogo no servidor; nunca é aceito diretamente do cliente.
- Faixa aceita para pedidos no checkout: de R$ 10,00 (`1000`) a R$ 500,00 (`50000`).
- Política do financeiro: arredondamento de descontos e taxas usa meio para cima (`ROUND_HALF_UP`) no centavo mais próximo.
- Vales-presente são abatidos no serviço de carrinho, antes da chamada de checkout.
- Pedidos com total igual a `0` centavos (ex.: cupom de 100%) continuam passando por `PaymentGateway.charge` para gerar referência interna de auditoria.
- Estornos de pedidos já pagos são processados pelo `refund-worker`, fora deste serviço.

## Cupons e datas

- Códigos em `coupons.code` são sempre persistidos em maiúsculas, sem espaços nas pontas.
- `coupons.expires_at` e o `clock` injetado trabalham sempre em UTC com timezone (`DateTime(timezone=True)`).
- Um cupom é válido enquanto `active=True`, `expires_at >= now` e houver saldo em `max_uses - used_count`.
- Cálculo de frete é responsabilidade do serviço `shipping-svc` antes da criação do pedido.

## Operação, banco e integrações

- Produção roda com 6 réplicas atrás de load balancer contra o mesmo Postgres em isolamento `READ COMMITTED`.
- Cada réplica usa pool SQLAlchemy de 10 conexões.
- Migrações de banco seguem estratégia expand-and-contract em PR separado.
- A análise antifraude roda de forma síncrona dentro do gateway durante `charge`.
- Emissão de nota fiscal (`NFC-e`) ocorre de modo assíncrono via Kafka após confirmação do pedido.
- O cabeçalho `X-Order-Id` é propagado para correlação de logs entre serviços.
- Após timeout de rede, o aplicativo móvel pode reenviar o checkout com o mesmo `idempotency_key`; o contrato da API garante que a mesma chave não cria dois pedidos nem gera duas cobranças.
- O analytics de resgate de cupom dispara e-mails de marketing e não deve ser notificado se o pedido não for confirmado no banco.
