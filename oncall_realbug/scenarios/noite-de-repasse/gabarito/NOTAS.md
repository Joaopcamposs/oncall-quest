# Notas de projeto (CONTÉM SPOILER)

- **Fila travada desde o primeiro item:** o lote começa por uma conta encerrada, para nada sair (e nada duplicar) antes do primeiro defeito ser corrigido.
- **Limite do banco:** as chamadas recusadas também contam. Sem isso, o laço do worker deixaria passar boa parte das consultas do extrato e o sintoma ficaria fraco.
- **Instabilidade por sorteio da referência:** `503` antes de transferir e `504` depois, só na primeira vez. Não depende de tempo nem da velocidade da máquina.
- **Duplicidade antiga:** não reprova, porque o dinheiro já saiu; conta só o que o código faz com os repasses do teste e com os que nunca tinham sido tentados.
- **`SIGTERM` no worker:** sem tratar, recriar o serviço no meio do laço perdia o repasse que estava na mão, e a correção boa reprovava.
- **Ponto fraco conhecido:** `central/story.py`, que vai no pacote, contém as falas do segundo ato.
