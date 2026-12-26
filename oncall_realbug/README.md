# OnCall Real Bug

Incidente ao vivo. Um sistema quebrado sobe no seu computador. Investigue, corrija o código e prove que ele se recuperou.

Nada do código do jogador roda no servidor: o site apresenta a missão, entrega os arquivos e, no fim, mostra a explicação.

| Missão | Dificuldade | Tempo | Portas (central e API) |
|---|---|---|---|
| Sexta no almoço (`sexta-no-almoco`) | média | 20 a 40 min | 18080 e 18081 |
| Noite de repasse (`noite-de-repasse`) | difícil | 30 a 60 min | 18090 e 18091 |

Contrato de módulo: [docs/MODULES.md](../docs/MODULES.md). Regras do jogo, formato e API: [docs/DESIGN.md](docs/DESIGN.md). Decisões: [DIARIO.md](DIARIO.md). Provas de execução: [docs/EVIDENCE.md](docs/EVIDENCE.md).

Os tempos são estimativa.

**Quem vai jogar não deve abrir nenhuma pasta `gabarito/`.**

## Como jogar

Precisa de Docker com Compose v2, 2 GB de memória livres e um editor. No Windows, use o WSL.

1. Abra `/realbug/` no site, escolha a missão e copie o comando de download. Ou use a pasta do repositório: `cd oncall_realbug/scenarios/<id>/missao`.
2. `docker compose up --build -d` e abra a central (`http://localhost:18080` ou `18090`).
3. Investigue, edite `app/` e aplique com `docker compose up -d --force-recreate api worker`.
4. `docker compose run --rm verificador`. Se passar, cole o código de encerramento no site.
5. `docker compose down -v` apaga tudo.

O `README.md` dentro de cada missão tem os comandos e as regras.

## Desenvolver o site

```bash
make run PORT=8104                    # site com reload, em http://localhost:8104/realbug/
make front M=oncall_realbug           # Vite em http://localhost:5176/realbug/, com proxy para a API
make front-build M=oncall_realbug     # build servido pela API
make check M=oncall_realbug
make test M=oncall_realbug
make front-check M=oncall_realbug
```

O módulo não tem banco no servidor.

### API (`/realbug/api`)

| Rota | Resposta |
|---|---|
| `GET /missions` | lista das missões |
| `GET /missions/{id}` | história, regras, requisitos e comando para aplicar |
| `GET /missions/{id}/download` | `.tar.gz` de `missao/`, só com os arquivos listados em `mission.yaml` |
| `POST /missions/{id}/debrief` | a explicação, com `{"code": "..."}` ou `{"give_up": true}`; `422` com código errado |

## Criar uma missão

```text
scenarios/<id>/
  mission.yaml     título, história, regras, portas e `files` (lista de permitidos do pacote)
  missao/          o que o jogador recebe: docker-compose.yml, README.md, app/, central/, verificador/
  gabarito/        gabarito.yaml (explicação e código), patches, casos.json e provar.py
```

- O conteúdo é validado na subida: campo desconhecido, arquivo listado que não existe, link simbólico ou caminho para fora de `missao/` impedem a aplicação de subir.
- Nenhum nome em `files` pode começar com `.env`: o deploy não envia esses arquivos e a app não subiria. O exemplo de ambiente chama `env.example`.
- Todo arquivo de `missao/` precisa estar em `files` (há teste). Não use pastas chamadas `docs`, `tests` ou `src` dentro de `missao/`: o ensaio de remoção de módulos (`app/tests`) não as copia.
- O código de terceiro (`externo/`, `banco/`) tem a impressão digital anotada no verificador. Ao mudar esse código, atualize a constante (um teste cobra).
- Cada missão é autossuficiente: `central/` e `verificador/` são copiados, não compartilhados.
- O Compose tem `name: oncall-<id>`, portas só em `127.0.0.1` entre 18080 e 18099, imagens com versão fixa e limite de memória em todo serviço.
- O verificador sai com 0 (passou), 1 (não passou) ou 2 (ambiente fora do ar), mede por comportamento e descreve o sintoma, nunca a causa. O código de encerramento é derivado do id da missão (há teste que compara com o gabarito).
- Prove por execução: liste em `casos.json` o estado original, as correções e as gambiarras, com o veredito esperado.

```bash
cd oncall_realbug/scenarios/<id>
python3 gabarito/provar.py                      # todos os casos, uma vez
python3 gabarito/provar.py --repetir 3          # três execuções seguidas
python3 gabarito/provar.py --casos original     # só os escolhidos
```

`provar.py` usa um projeto do Compose próprio (`...-provas`), portas próprias e uma tag de imagem própria (`:provas`), começa cada execução do zero e apaga o ambiente ao terminar. Precisa de `git` e Python 3.
