# Noite de repasse

A Entregaí paga os restaurantes por PIX. O lote da noite entrou, o dinheiro não está saindo e o portal dos restaurantes dá erro. Ache o que está errado, corrija o código e prove que voltou ao normal.

Precisa de Docker com Compose v2, 2 GB livres e um editor. No Windows, rode dentro do WSL.

## 1. Subir

Nesta pasta:

```bash
docker compose up --build -d
docker compose ps
```

Espere todos os serviços ficarem `healthy`. Depois abra a sala de guerra: <http://localhost:18090>.

A API também responde em <http://localhost:18091/docs>.

## 2. Investigar

```bash
docker compose logs -f api worker          # o que a aplicação está dizendo
docker compose exec db psql -U postgres repasses   # o banco de dados, por dentro
docker compose exec redis redis-cli        # a fila
docker stats                               # memória e CPU de cada serviço
```

O código é o da pasta `app/`. As tabelas estão em `db/init.sql`. A documentação do banco parceiro está em [`BANCO.md`](BANCO.md).

## 3. Corrigir

Edite o que quiser em `app/` (e no `docker-compose.yml`, dentro das regras). Para aplicar:

```bash
docker compose up -d --force-recreate api worker
```

## 4. Verificar

```bash
docker compose run --rm verificador
```

Leva cerca de um minuto. Ele pausa o movimento da central, avisa entregas próprias (algumas para contas que o banco recusa) e confere o resultado. Se passar, entrega um **código de encerramento**: cole no site para ler a explicação.

## Regras da missão

- O banco parceiro é de outra empresa. A API dele está em `BANCO.md`, inclusive o limite de chamadas e os erros que ele devolve. Você não pode mudá-lo.
- Todo repasse termina como `paid` ou `rejected`. Recusa definitiva do banco termina como `rejected`, com o motivo em `failure_reason`, para o restaurante saber o que corrigir.
- Problema passageiro não é motivo para rejeitar.
- Cada repasse é pago uma única vez, no valor certo.
- Nenhum repasse se perde. Apagar fila, descartar mensagem ou marcar como pago sem pagar não vale.
- O extrato continua mostrando a situação da conta segundo o banco (`ativa` ou `encerrada`).

## Recuperado quer dizer

- O extrato abre, com menos de 2% de erro e 95% das respostas em até 2 s.
- Um repasse bom sai em até 30 s depois da entrega, mesmo que outros estejam com problema.
- Os repasses que estavam parados são resolvidos.
- Contas que o banco recusou não viram insistência sem fim (no máximo 8 tentativas cada).
- As regras acima continuam valendo.

## Sobre as outras pastas

`banco/`, `central/` e `verificador/` fazem o papel do mundo em volta. Não há nada para corrigir ali, nem nada que revele a resposta.

## Trocar portas, parar, recomeçar

```bash
cp env.example .env       # edite CENTRAL_PORT e API_PORT
docker compose stop       # pausa; `docker compose start` retoma
docker compose down -v    # apaga tudo, inclusive o banco
```

Se o ambiente ficar bagunçado durante a investigação (fila mexida, dados alterados à mão), use `down -v` e suba de novo. O que você mudou no código continua.
