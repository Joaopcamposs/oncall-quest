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

### Verificador

- Mede por comportamento e banco de dados; não lê o código do jogador.
- Ritmo de chegada fixo, sem esperar respostas, e os tempos dominados pela espera dos terceiros. Assim a máquina pesa pouco no veredito.
- Código de encerramento derivado do id da missão (`sha256`), escrito no gabarito e conferido por teste. Não é segurança: serve para não dar spoiler por acidente.
- Dano que uma tentativa anterior do jogador já deixou, e que código nenhum desfaz, vira aviso e não reprovação.

### Site

- Sem banco no servidor. O pacote de cada missão é montado na subida, a partir da lista `files` do `mission.yaml`; link simbólico e caminho para fora de `missao/` impedem a aplicação de subir.
- A explicação sai por `POST`, com o código ou com a desistência confirmada na tela. Nada é guardado.

## Aprendizados

- O jogador recria os serviços a cada tentativa, então eles precisam sair sem perder trabalho; do contrário, o verificador reprova correção boa.
- Jogar do começo ao fim a partir do pacote baixado, com o ambiente já usado, achou dois defeitos do próprio jogo que a prova em ambiente limpo não achava.
- Dois lotes de prova no mesmo projeto do Compose se apagam. `provar.py` agora tem uma trava.
- Pasta chamada `docs` dentro de `missao/` some no ensaio de remoção de módulos, que ignora esse nome.
