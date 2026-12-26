# Provedor de frete (terceiro)

Isto faz o papel de uma empresa de fora. Na vida real você não teria este código nem poderia mudá-lo, e a missão segue essa regra. Não há nada para corrigir aqui, e ler esta pasta estraga a surpresa.

O que o contrato do provedor garante:

- `POST /quotes` devolve `quote_id` e `price_cents`.
- A cotação leva de 1,5 a 3 segundos. Fica mais lenta quando há muitas chamadas ao mesmo tempo.
- O valor vale o que o provedor cotou. Não existe tabela para calcular do seu lado.
