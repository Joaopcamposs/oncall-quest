"""Roteiro da noite dos repasses: quem cobra, cobra porque está ruim."""

from central.chat import Line

START_MINUTES = 21 * 60 + 40

SCRIPT = [
    Line("Rê (financeiro)", "Boa noite. O lote de repasses de hoje entrou. Os restaurantes contam com esse dinheiro amanhã cedo pra pagar fornecedor.", after=2),
    Line("Paulinho (suporte)", "Portal dos restaurantes dando erro no extrato. Já tem dono de restaurante me mandando foto da tela.", "ruim", 8),
    Line("Paulinho (suporte)", "Dona Cida, da Cantina da Cida: \"Meu filho, cadê meu dinheiro? Amanhã é dia de feira.\"", "parado", 20),
    Line("Gui (dev)", "Extrato caindo é o banco de novo, certeza. Eles vivem instáveis à noite.", "ruim", 30),
    Line("Rê (financeiro)", "Olhei aqui: desde que o lote entrou não saiu repasse novo. Nenhum.", "parado", 45),
    Line("Gui (dev)", "Já tentou subir mais um worker? Fila grande costuma ser falta de braço.", "parado", 90),
    Line("Paulinho (suporte)", "Fila do atendimento passou de vinte restaurantes. Me dá qualquer coisa pra responder.", "ruim", 110),
    Line("Rê (financeiro)", "Se precisar, me avisa antes de mexer em fila ou em banco de dados. Repasse que some vira processo.", "parado", 150),
    Line("Gui (dev)", "Dá pra limpar a fila e deixar o sistema respirar, não dá?", "parado", 220),
    Line("Rê (financeiro)", "Se passar das 23h, o lote fica pra amanhã e a gente paga multa.", "parado", 320),
    Line("Rê (financeiro)", "Para tudo: restaurante recebeu o mesmo repasse duas vezes. Já conferi no extrato do banco.", "dobrado", 3),
    Line("Gui (dev)", "Duas vezes? O worker confere se já foi pago antes de pagar. Eu mesmo vi no código.", "dobrado", 20),
    Line("Gui (dev)", "Opa, verificação rodando. Ninguém mexe em nada por um minuto.", "verificando", 1),
    Line("Paulinho (suporte)", "E aí, passou? Dona Cida está online e digitando.", "reprovado", 2),
    Line("Paulinho (suporte)", "O extrato abriu aqui e tem repasse saindo. É pra valer?", "melhorou", 30),
    Line("Rê (financeiro)", "Bateu: cada repasse pago uma vez, os recusados com motivo. Pode dormir. Obrigada.", "aprovado", 2),
    Line("Paulinho (suporte)", "Dona Cida mandou um áudio agradecendo. Tem quatro minutos. Não vou ouvir sozinho.", "aprovado", 8),
]
