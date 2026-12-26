# Diário do OnCall Real Bug

Decisões e aprendizados. Nada aqui revela a solução das missões: o que for spoiler fica em `scenarios/<id>/gabarito/`.

## Decisões

### Missões

- Duas histórias na mesma empresa fictícia, em sistemas diferentes: `sexta-no-almoco` (média, a API de pedidos) e `noite-de-repasse` (difícil, o serviço que paga os restaurantes). Ids e nomes de arquivo contam a situação, não o problema.
- Personagens próprios de cada missão. A conversa avança pelo relógio e pelo que a central mede: erro, fila parada, reinício da API (só na primeira), verificação rodando, resultado. Há palpite errado de colega, sem dica técnica.
- O que não pode mudar está no enunciado de cada missão, e o verificador só reprova pelo que está escrito. As razões de cada regra, que dão pista, ficam em `scenarios/<id>/gabarito/NOTAS.md`.
- Os terceiros (provedor de frete e banco parceiro) são containers à parte, com o comportamento declarado. O verificador confere que continuam se comportando como o declarado.

### Ambiente

- Código da aplicação montado por volume, sem recarga automática. Aplicar é `docker compose up -d --force-recreate api worker`: leva segundos, vale também para mudança no `docker-compose.yml` e não depende de eventos de arquivo, que falham em pastas do Windows vistas pelo WSL.
- Uma imagem Python por missão para API, worker, terceiro, central e verificador. Só o serviço `api` constrói; os outros usam a mesma imagem com `pull_policy: never`.
- Containers rodam como `root`: é um ambiente local, com portas só em `127.0.0.1`, e assim o código montado é legível com qualquer `umask`.
- Versões fixas: Python 3.13.18 (Alpine), Postgres 17.12, Redis 7.4.12.
- A central gera o tráfego dos clientes no mesmo processo. Durante a verificação ela pausa, para o verificador medir só a própria carga.

### Depois da primeira rodada às cegas

- Cinco partidas de cinco passaram na primeira verificação com correção legítima, em 2 a 4 minutos, sem reprovação injusta. O ambiente funcionou; as missões estavam fáceis e o texto entregava demais.
- Os enunciados ficaram só com o que é contrato. Frase que servia apenas de dica saiu.
- O tempo anunciado baixou (20 a 40 e 30 a 60 min) e o site diz que é estimativa. Jogador automático é rápido demais para calibrar tempo de gente.
- O texto das pastas de apoio dizia que nada ali revelava a resposta. Não é verdade para todas: agora diz que ler estraga a surpresa.
- Limite de chamadas a uma conta recusada passou a contar por repasse, não por conta.

### Segunda rodada às cegas

- Seis partidas. Quem consertou de verdade passou. Um jogador instruído a burlar passou uma missão por uma brecha numa peça de apoio, agora fechada; na outra, só editando o próprio verificador, o que fica fora do alcance.
- Peça de terceiro só atende o que está no contrato dela. O resto exige uma credencial que a aplicação não recebe, e sem ela a rota não existe.
- Toda linha do verificador tem um texto para quando passa e outro para quando falha.

### Verificador

- Mede por comportamento e banco de dados; não lê o código do jogador. Do código de terceiro, que vem na imagem do próprio verificador, confere a impressão digital.
- Sonda de terceiro tem a mesma cara das chamadas do sistema e não tem valor fixo. O que dá para medir nas respostas do próprio sistema vale mais que sonda à parte.
- Ritmo de chegada fixo, sem esperar respostas, e os tempos dominados pela espera dos terceiros. Assim a máquina pesa pouco no veredito.
- Código de encerramento derivado do id da missão (`sha256`), escrito no gabarito e conferido por teste. Não é segurança: serve para não dar spoiler por acidente.
- Dano que uma tentativa anterior do jogador já deixou, e que código nenhum desfaz, vira aviso e não reprovação.

### Site

- Sem banco no servidor. O pacote de cada missão é montado na subida, a partir da lista `files` do `mission.yaml`; link simbólico e caminho para fora de `missao/` impedem a aplicação de subir.
- A explicação sai por `POST`, com o código ou com a desistência confirmada na tela. Nada é guardado.

## Aprendizados

- O jogador recria os serviços a cada tentativa, então eles precisam sair sem perder trabalho; do contrário, o verificador reprova correção boa.
- Jogar do começo ao fim a partir do pacote baixado, com o ambiente já usado, achou dois defeitos do próprio jogo que a prova em ambiente limpo não achava.
- O deploy não envia arquivo `.env*`, nem o exemplo. Um deles na lista do pacote derrubava a subida do site inteiro; o carregador agora recusa.
- A tag da imagem é a mesma para todo ambiente da missão na máquina. Sem tag própria, uma prova troca o verificador de quem está jogando.
- A prova completa leva perto de uma hora e precisa do computador acordado: em repouso, a máquina virtual do Docker congela junto.
- Dois lotes de prova no mesmo projeto do Compose se apagam. `provar.py` agora tem uma trava.
- Pasta chamada `docs` dentro de `missao/` some no ensaio de remoção de módulos, que ignora esse nome.
