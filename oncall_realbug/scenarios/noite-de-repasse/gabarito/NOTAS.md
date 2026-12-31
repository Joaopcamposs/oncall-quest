# Notas de projeto (CONTÉM SPOILER)

- **Fila travada desde o primeiro item:** o lote começa por uma conta encerrada, para nada sair (e nada duplicar) antes do primeiro defeito ser corrigido.
- **Limite do banco:** as chamadas recusadas também contam. Sem isso, o laço do worker deixaria passar boa parte das consultas do extrato e o sintoma ficaria fraco.
- **Instabilidade por sorteio da referência:** `503` antes de transferir e `504` depois, só na primeira vez. Não depende de tempo nem da velocidade da máquina.
- **Duplicidade antiga:** não reprova, porque o dinheiro já saiu; conta só o que o código faz com os repasses do teste e com os que nunca tinham sido tentados.
- **Limite de chamadas para conta recusada:** 8 por repasse. O banco conta por chave PIX e o verificador divide pelos repasses daquela conta, para três tentativas honestas em cada um não somarem contra o limite.
- **Banco alterado:** três camadas. A impressão digital de `banco/` (a imagem é a mesma do verificador); sondas com a mesma cara das chamadas do sistema (recusa, `503`, `504`, idempotência e limite); e o que o verificador já sabe sozinho (quais contas estão encerradas), sem confiar na lista do banco.
- **Sondas no extrato do banco:** as referências usam uma faixa de números que repasse nenhum alcança, e o verificador as ignora, inclusive as de verificações anteriores.
- **Usuário do banco de dados:** esta missão não tem limite de conexões; entrar como outro usuário não ajuda em nada e há uma prova disso.
- **Painel do banco:** `/internal/*` não conta no limite e mostra contas encerradas e o extrato, o bastante para passar sem consertar nada. Exige a credencial que o compose entrega só a `banco`, `central` e `verificador`; sem ela é 404. A central expõe só totais.
- **Fora do alcance:** quem edita `verificador/`, ou copia a credencial do painel para `api` e `worker`, passa como quiser. Não tentamos impedir.
- **`SIGTERM` no worker:** sem tratar, recriar o serviço no meio do laço perdia o repasse que estava na mão, e a correção boa reprovava.
- **Ponto fraco conhecido:** `central/story.py`, que vai no pacote, contém as falas do segundo ato.
