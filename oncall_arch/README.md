# OnCall Arch

Arquitetura sob pressão. Escolha um cenário, monte a arquitetura com decisões estruturadas, estime tempo e disponibilidade a partir das fórmulas públicas e conviva com os efeitos das suas escolhas nas rodadas seguintes.

Contrato de módulo: [docs/MODULES.md](../docs/MODULES.md). Regras do jogo, modelo e API: [docs/DESIGN.md](docs/DESIGN.md). Registro de decisões e contagens de balanceamento: [DIARIO.md](DIARIO.md).

## Como jogar

1. Escolha um cenário na tela inicial (`Entregaí` — Médio, 5 rodadas; ou `Bilheteria Já` — Difícil, 6 rodadas).
2. Leia o contexto, a carga por fluxo (`pedidos/s`), as regiões, o nível de volume de dados e as metas com pesos (soma 100).
3. Ajuste as 8 decisões comparando as opções lado a lado (no celular, uma decisão por vez com abas). O custo faturado (considerando piso de contrato), o saldo aplicado (limite simétrico de ±20% do orçamento da rodada), o esforço (inclusive para desligar etapas) e a carga/uso (`u`) por etapa atualizam na hora; tempo de resposta, disponibilidade e nota ficam para você estimar até colocar no ar.
4. Consulte **Como o modelo calcula** (fórmulas + exemplo resolvido independente, *Rádio Bairro*) e o **Glossário** quando precisar.
5. Ao colocar no ar, veja o resultado por requisito (com marcação de **Eliminatório** quando aplicável), o gargalo, a tabela etapa por etapa e a seção **O que passou batido** (comparação real com uma vizinha válida).
6. Ao final da última rodada, confira a linha do tempo, a nota final, o saldo acumulado, a nota sobre a armadilha do cenário e outros caminhos que funcionam (nome, ideia em prosa e nota, sem lista de escolhas).

## Desenvolvimento

Portas de desenvolvimento (`docs/MODULES.md`):

- API: `8103`
- Vite: `5175`
- SQLite local: `data/arch.db`

```bash
# Backend em desenvolvimento (com banco exclusivo local)
DATABASE_URL=sqlite:///data/arch.db make run PORT=8103

# Front em modo dev (em outro terminal)
make front M=oncall_arch

# Verificações
make check M=oncall_arch
make test M=oncall_arch
make front-check M=oncall_arch
make front-build M=oncall_arch
make test T=app/tests

# Integração com Postgres descartável
POSTGRES_TEST_URL=postgresql://postgres:x@127.0.0.1:55432/postgres make test-int M=oncall_arch
```

## Banco de dados

- Usa `DATABASE_URL` (padrão `sqlite:///data/oncall.db`) e `ARCH_DB_SCHEMA` (padrão `oncall_arch`, aplicado apenas no Postgres).
- `MetaData` próprio (`arch_metadata`) e tabelas prefixadas: `arch_sessions`, `arch_round_results` e `arch_round_rehearsals`.
- No Postgres com pooler em modo transaction: `prepare_threshold=None`, `schema_translate_map`, sem `search_path`, trava `pg_advisory_xact_lock(20261221)` e teto de 3 conexões por processo (`POOL_SIZE=1`, `MAX_OVERFLOW=2`).

## Estrutura

```text
oncall_arch/
  backend/
    domain/scenario.py       Modelos Pydantic (StrEnum, validação estrutural e gabarito)
    db/                      MetaData próprio, tabelas arch_* e Database
    services/
      engine.py              Motor puro, cotações, nota e TradeoffAnalyzer
      scenario_loader.py     Validação de scenario.yaml e gabarito.yaml na subida
      balancer.py            Busca automática das garantias de balanceamento
      game.py                Sessões, persistência, bloqueio de vazamento e relatório final
    routers/                 Rotas /arch/api/scenarios e /arch/api/sessions
    schemas.py               Payloads JSON da API
    errors.py                Tradução de exceções para {"error": ...}
    settings.py              DATABASE_URL, ARCH_DB_SCHEMA e caminhos relativos
  frontend/                  React + Vite + TS estrito (base /arch/, tokens da marca)
  scenarios/
    entregai/                Médio, 5 rodadas (scenario.yaml + gabarito.yaml)
    bilheteria/              Difícil, 6 rodadas (scenario.yaml + gabarito.yaml)
  tests/                     Motor à mão, balanceamento, API, vazamento e banco
```

## API (`/arch/api`)

| Rota | Função |
|---|---|
| `GET /scenarios` | Lista pública de cenários |
| `POST /sessions` | Cria partida (`201 {session_id}`) |
| `GET /sessions/{sid}` | Estado atual, piso contratual, avisos de contrato vencido, rodada corrente, decisões e histórico (sem rodadas futuras nem gabarito antecipado) |
| `POST /sessions/{sid}/quote` | Custo (calculado, piso ativo/proposto, base com desconto), saldo aplicado (±20%), esforço, violações e carga/uso (`u`) por etapa |
| `POST /sessions/{sid}/rounds/{n}/rehearsal` | Único ensaio da rodada: tempo por fluxo/região, disponibilidade e falhas (sem nota nem veredito; `409` repetida, `422` inválida sem gastar) |
| `POST /sessions/{sid}/rounds/{n}` | Aplica escolhas da rodada atual, avalia requisitos e devolve trade-off (`409` se repetida ou fora de ordem) |
| `DELETE /sessions/{sid}` | Apaga a partida e todas as linhas dependentes (`204`); `404` se não existir |

## Criar cenários

Crie `oncall_arch/scenarios/<id>/scenario.yaml` e `gabarito.yaml` seguindo os existentes. Regras validadas na subida:

- Pesos dos requisitos somam `100` em cada rodada; frações regionais somam `1.0`.
- Cada componente é controlado por no máximo uma decisão.
- Cada decisão tem de 3 a 5 opções e `initial_option_id` válido.
- Caminhos de exemplo do gabarito precisam respeitar esforço e contratos de todas as rodadas.
- O teste `oncall_arch/tests/test_balance.py` verifica as garantias da seção "Nota" do `DESIGN.md`.
