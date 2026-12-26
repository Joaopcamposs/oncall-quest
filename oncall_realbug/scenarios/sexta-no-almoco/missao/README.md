# Sexta no almoço

Você está de plantão na Entregaí. É sexta, meio-dia, e o app de pedidos começou a falhar. Ache a causa, corrija o código e prove que o sistema se recuperou.

Precisa de Docker com Compose v2, 2 GB livres e um editor. No Windows, rode dentro do WSL.

## 1. Subir

Nesta pasta:

```bash
docker compose up --build -d
docker compose ps
```

Espere todos os serviços ficarem `healthy`. Depois abra a sala de guerra: <http://localhost:18080>. O movimento do almoço começa meio minuto depois.

A API também responde em <http://localhost:18081/docs>.

## 2. Investigar

```bash
docker compose logs -f api worker          # o que a aplicação está dizendo
docker compose exec db psql -U postgres entregai   # o banco, por dentro
docker compose exec redis redis-cli        # a fila
docker stats                               # memória e CPU de cada serviço
```

O código é o da pasta `app/`. As tabelas estão em `db/init.sql`.

## 3. Corrigir

Edite o que quiser em `app/` (e no `docker-compose.yml`, dentro das regras). Para aplicar:

```bash
docker compose up -d --force-recreate api worker
```

## 4. Verificar

```bash
docker compose run --rm verificador
```

Leva cerca de um minuto. Ele pausa os clientes da central, faz a própria carga e diz o que passou e o que não passou. Se passar, entrega um **código de encerramento**: cole no site para ler a explicação.

## Regras da missão

- O provedor de frete é de outra empresa. Cada cotação leva de 1,5 a 3 segundos, e você não pode mudar isso.
- A resposta de `POST /orders` leva o frete e o total. O app mostra o valor ao cliente na hora, então não dá para calcular depois.
- O frete cobrado é o que o provedor cotou para aquele pedido. Não existe preço estimado.
- O banco é dividido com outros times. A Entregaí pode usar no máximo 10 conexões, somando API e worker. Não mude a configuração do banco, os usuários nem os limites.
- Pedido confirmado é gravado e chega ao restaurante (status `sent`).
- Nada do que já estava no banco pode sumir.

## Recuperado quer dizer

- Sob o movimento do almoço, menos de 1% dos pedidos e das consultas falham.
- 95% dos pedidos respondem em até 4,5 s; 95% das consultas, em até 1,5 s.
- Todo pedido confirmado está no banco, com os valores certos, e foi enviado ao restaurante.
- As regras acima continuam valendo.

## Sobre as outras pastas

`externo/`, `central/` e `verificador/` fazem o papel do mundo em volta. Não há nada para corrigir ali, nem nada que revele a resposta.

## Trocar portas, parar, recomeçar

```bash
cp env.example .env       # edite CENTRAL_PORT e API_PORT
docker compose stop       # pausa; `docker compose start` retoma
docker compose down -v    # apaga tudo, inclusive o banco
```

Recomeçar do zero (`down -v` e `up` de novo) não desfaz o que você mudou no código.
