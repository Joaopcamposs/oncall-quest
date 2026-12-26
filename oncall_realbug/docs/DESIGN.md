# OnCall Real Bug: desenho do jogo

Incidente ao vivo. Um sistema pequeno e real (FastAPI, Postgres, fila) sobe quebrado no computador do jogador, com tráfego batendo nele. O jogador investiga com as ferramentas de verdade, corrige o código e pede ao verificador que meça a recuperação.

**Nenhum código do jogador roda no servidor.** O site só apresenta a missão, entrega os arquivos e, no fim, mostra a explicação.

## Como se joga

1. No site, escolher a missão e ler a história, as regras e o que precisa ter instalado (Docker e um editor).
2. Baixar a pasta da missão (um `.tar.gz` servido pelo site, com o comando pronto para copiar) ou usar a pasta do repositório.
3. `docker compose up --build` sobe tudo: API, worker, banco, fila, um serviço externo simulado, o gerador de tráfego e a **central**.
4. A central, em `http://localhost:<porta>`, é a sala de guerra: conversa do time e métricas ao vivo (pedidos por segundo, erros, tempo de resposta, fila). A história avança com o relógio e com o estado real do sistema: quem cobra, cobra porque está ruim; quando melhora, o tom muda.
5. Investigar: `docker compose logs`, `docker compose exec db psql ...`, a central e o código em `app/`. Editar e aplicar com um comando informado no README da missão.
6. `docker compose run --rm verificador` mede o sistema sob carga por cerca de um minuto e responde o que passou e o que não passou, em termos de comportamento, sem dizer a causa.
7. Passou: o verificador entrega um **código de encerramento**. No site, ele libera a explicação: o que aconteceu, linha do tempo, correções possíveis e o que cada uma troca. Quem desistir pode abrir a explicação sem código, depois de confirmar.

O código de encerramento evita spoiler por acidente. Não é segurança, e o site não guarda nada.

## Regras da missão

Escritas na missão e no README, porque o jogador precisa delas para decidir: o que não pode mudar (por exemplo, limites de um banco dividido com outros times), o que o sistema precisa continuar fazendo e o que conta como recuperado. O verificador só reprova pelo que está escrito.

## Verificador

Mede de fora, pelo comportamento, e aceita **qualquer** correção que o produza. Não lê o código do jogador nem procura uma solução específica.

- **Sob carga:** taxa de erro e tempo de resposta dentro da meta por tempo suficiente para o defeito reaparecer se ainda existir. Reiniciar não basta.
- **Função preservada:** pedidos criados durante o teste existem no banco, com os dados certos, e o que é assíncrono termina. Desligar endpoint, responder vazio ou engolir erro reprova.
- **Regras respeitadas:** os limites declarados continuam valendo.
- **Dados anteriores:** nada do que já existia se perde.

A mensagem de reprovação descreve o sintoma medido, com números ("12% dos pedidos falharam"), nunca a causa.

## Formato

```text
scenarios/<id>/
  mission.yaml     o que o site mostra: título, história, regras, requisitos, comandos, dificuldade, minutos
  missao/          o que o jogador recebe: docker-compose.yml, README.md, app/, central/, verificador/, ...
  gabarito/        explicação, correções legítimas e gambiarras (como patches), dicas de revisão
```

`missao/` é autossuficiente e não cita `gabarito/`. Nada nela entrega a causa: nem comentário, nem nome, nem log enfeitado. O código parece o que um time razoável escreveria com pressa, e o defeito não é o único trecho discutível. Quem abrir `central/` ou `verificador/` encontra um aviso de que ali não há nada para corrigir e nada que revele a resposta.

## API (`/realbug/api`)

| Rota | Resposta |
|---|---|
| `GET /missions` | lista para a tela inicial |
| `GET /missions/{id}` | história, regras, requisitos e comandos |
| `GET /missions/{id}/download` | `.tar.gz` de `missao/`, gerado de uma lista de arquivos permitidos |
| `POST /missions/{id}/debrief` `{code}` ou `{give_up: true}` | a explicação; `422` com código inválido |

Sem banco no servidor.

## Máquina do jogador

- Cabe em 2 GB de memória livre e sobe em menos de dois minutos depois de baixadas as imagens.
- macOS, Linux e Windows (WSL). Portas configuráveis por variável; padrões entre 18080 e 18099, publicadas só em `127.0.0.1`.
- Projeto do Compose com nome próprio por missão, para não esbarrar em outros. `docker compose down -v` apaga tudo.

## Aceite

- Duas missões de dificuldades diferentes.
- Prova por execução real, automatizada em `gabarito/` e registrada em `docs/`: o sistema quebra como descrito; ao menos duas correções legítimas diferentes passam; cada gambiarra listada (desligar o endpoint, engolir o erro, só reiniciar e outras próprias da missão) reprova; o verificador dá o mesmo veredito em três execuções seguidas.
- Testes do site: download sem gabarito, explicação só com código ou desistência, conteúdo válido.
- Site conferido no navegador em desktop e celular, sem erro de console ou HTTP; central conferida no desktop e no celular.
