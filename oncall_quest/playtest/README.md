# Playtest

Ferramentas para jogar às cegas, gravar partidas e analisar onde o roteiro ou a rubrica falham.

## O que tem aqui

- `play.py`: cliente de terminal que fala só com a API pública (sem dependências fora da biblioteca padrão).
- `personas/`: perfis de teste às cegas (`junior.md`, `pleno.md`, `senior.md`) e as regras comuns (`_rules.md`).
- `explore.py`: CLI para gerar relatório, exportar gravações em JSON e reaplicar partidas no roteiro atual.

## Como rodar jogadores às cegas

1. Suba um servidor de teste apontando para um banco SQLite separado (sem mexer no banco de uso diário).
2. Copie apenas `play.py` para uma pasta vazia e dê a instrução da persona escolhida (`personas/<perfil>.md` + `personas/_rules.md`) para o jogador.
3. O jogador joga do início ao fim usando só `python3 play.py start`, `open <id>`, `say '<texto>'`, `choose <id>`, `look` e `next`.

## Como explorar e reaplicar gravações

```sh
# Relatório Markdown por rodada (perguntas, % rota padrão, tempo mediano, critérios e nota média)
make playtest-report DB=sqlite:///data/playtest.db

# Exporta um JSON por partida em oncall_quest/playtest/recordings/
make playtest-export DB=sqlite:///data/playtest.db

# Reaplica uma partida do banco ou de um JSON exportado no roteiro atual (em memória)
make playtest-replay DB=sqlite:///data/playtest.db S=<session_id>
make playtest-replay F=oncall_quest/playtest/recordings/<session_id>.json
```

O `export` grava o formato público do contrato mais um bloco `debug` por passo (`node_from`, `node_to`, `decided_by`, `content_version`).

## Privacidade

A pasta `oncall_quest/playtest/recordings/` está no `.gitignore`. **Nunca** commite gravações reais nem bancos `.db` no repositório.
