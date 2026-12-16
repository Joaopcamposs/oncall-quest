# OnCall Quest — backend

FastAPI + motor de pontuação determinístico (sem LLM). Contrato em `../docs/CONTRACT.md`.

## Rodar

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload   # http://localhost:8000/docs
```

Variáveis de ambiente:

| Var | Padrão | Descrição |
|---|---|---|
| `SCENARIOS_DIR` | `../scenarios` | pasta com `<id>/scenario.yaml` e `rounds/*.yaml` |
| `DATABASE_URL` | `sqlite:///./oncall.db` | banco (SQLModel/SQLite) |

Os cenários são validados na subida; conteúdo inválido derruba o servidor com mensagem clara.

Com Docker (na raiz do repo): `docker compose up --build backend`.

## Testar / lint

```bash
uv run pytest -x --tb=short -q
uv run ruff check . && uv run ruff format --check .
```

`tests/test_golden.py` roda os `golden_answers` de todo cenário em `scenarios/`.

## Estrutura

- `app/models.py` modelos Pydantic (cenário e API)
- `app/loader.py` leitura e validação dos YAMLs
- `app/scorer.py` `Scorer` (Protocol) e `RubricScorer`
- `app/db.py` tabelas SQLModel (sessão, artefatos abertos, resultados)
- `app/main.py` `create_app()` e rotas `/api`
