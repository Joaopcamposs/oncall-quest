# Notas de projeto (CONTÉM SPOILER)

- **Contrato do `POST /orders`:** o total vai na resposta. Por isso, calcular o frete em segundo plano não vale, e um prazo curto com preço estimado também não (o frete cobrado é o cotado).
- **Limite de 10 conexões:** imposto pelo Postgres (`CONNECTION LIMIT` no usuário) e conferido pelo verificador, que também entra como outro time. `max_connections` baixo faz o outro time sofrer se o limite for alterado.
- **Carga do verificador:** 8 pedidos por segundo com cotação de 1,5 s ou mais exigem mais de 10 conexões se cada uma ficar presa durante a espera. É o que faz "só aumentar o pool" reprovar.
- **Contagem de conexões:** por usuário, porque `application_name` é texto livre. Ficam de fora `verificador`, `central`, `financeiro` (nenhum deles grava pedidos) e o `psql` de `docker compose exec` (usuário `postgres` pelo socket local).
- **Provedor de frete:** as cotações de conferência têm corpo sorteado, igual ao de um pedido, e se espalham pela carga. Como o provedor vê de onde vem a chamada, o que fecha a porta é o tempo mínimo: pedido respondido em menos de 1,4 s não teve cotação nova.
- **Fora do alcance:** quem edita `verificador/` passa como quiser. Não tentamos impedir.
- **Caminho do pedido:** o preço é montado em `app/pricing.py`, chamado por `OrderService`. A causa pede seguir a chamada, não ler um método só.
- **Worker:** ao ser recriado, pode deixar um pedido em `confirmed`. Não afeta o veredito: o verificador só cobra o envio dos pedidos que ele mesmo criou.
