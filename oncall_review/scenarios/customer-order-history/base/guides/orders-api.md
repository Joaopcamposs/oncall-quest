# API de pedidos do cliente

Guia de referência do serviço de histórico e acompanhamento de pedidos (`orders-api`).

## Ambiente e operação

- Stack: FastAPI, SQLAlchemy 2 e Postgres com deploys em rolling update no Kubernetes.
- Migrações são aplicadas antes da troca de versão dos pods.
- Rate limit na borda: 120 requisições por minuto por IP.
- Cada worker do uvicorn atende requisições simultâneas com memória finita; consultas individuais muito pesadas degradam a latência de todo o pod.
- Observabilidade: logs estruturados em JSON e métricas exportadas para o Grafana.
- SLO de leitura para rotas do app móvel: p99 abaixo de 300 ms.
- Suíte de integração completa roda no CI contra container Postgres antes do merge.

## Dados e índices

- `orders`: cerca de 12 milhões de linhas; `order_items`: mais de 38 milhões de linhas.
- `order_items.order_id` possui índice B-tree dedicado.
- Datas (`orders.created_at`) são persistidas em UTC com timezone (`DateTime(timezone=True)`).
- Valores monetários (`total_cents`, `unit_price_cents`) trafegam sempre em centavos inteiros; o aplicativo formata para reais.
- Clientes recorrentes acumulam entre 50 e 400 pedidos.
- O app móvel pede 20 pedidos por página e exibe os itens diretamente no cartão da lista.
- Paginação usa cursor (`limit + 1`) para evitar `COUNT(*)` sobre tabelas grandes.

## Autenticação e visibilidade

- Um middleware valida o JWT antes de a rota executar; `get_current_user` devolve sempre um `CustomerUser(id=...)` válido nas rotas autenticadas.
- Não há perfil de suporte ou operação usando estas rotas: cada cliente acessa apenas os próprios pedidos.
- Quando um pedido não está disponível para o cliente, o padrão da API é responder `404` sem confirmar a existência de IDs.
- Em `couriers`, os campos `phone`, `document_number` e `internal_rating` são restritos à operação interna; payloads de cliente expõem apenas `first_name` e `vehicle_type`.
