"""Roteiro da sexta-feira: quem cobra, cobra porque está ruim."""

from central.chat import Line

START_MINUTES = 11 * 60 + 58

SCRIPT = [
    Line("Marcinho (operações)", "Bom dia! Sexta, hora do almoço. Em duas horas a gente vende o que vende na semana inteira.", after=2),
    Line("Bia (produto)", "A campanha de almoço saiu agora. Vai encher.", after=12),
    Line("Marcinho (operações)", "Cliente reclamando que o pedido não fecha. Três restaurantes já ligaram perguntando se a gente caiu.", "ruim", 6),
    Line("Bia (produto)", "Aqui nem a lista de restaurantes abre. Só a lista! Nem pedir eu tô tentando.", "ruim", 18),
    Line("Dani (dev)", "Deve ser o banco que não aguenta sexta. Já pensou em dar mais recurso pra ele?", "ruim", 35),
    Line("Seu Osvaldo (financeiro)", "Osvaldo, do financeiro. O banco é nosso também. Se a Entregaí pegar tudo, o fechamento para junto. Combinado é combinado.", "ruim", 55),
    Line("Marcinho (operações)", "Preciso dizer alguma coisa pros restaurantes. Tem previsão?", "ruim", 90),
    Line("Dani (dev)", "O frete tá demorando hoje, né? Se for o fornecedor, não tem o que fazer. É terceiro.", "ruim", 150),
    Line("Bia (produto)", "Reclamação em rede social começou. Com print.", "ruim", 210),
    Line("Marcinho (operações)", "Se passar das 13h assim, o almoço acabou. Sem pressão. Mentira, toda a pressão.", "ruim", 300),
    Line("Dani (dev)", "Vi que reiniciaram. Voltou! Era só isso?", "reiniciou", 1),
    Line("Marcinho (operações)", "Voltou a dar erro. Durou o tempo de eu pegar um café.", "recaiu", 4),
    Line("Dani (dev)", "Opa, verificação rodando. Ninguém mexe em nada por um minuto.", "verificando", 1),
    Line("Marcinho (operações)", "E aí? Ainda não? Tudo bem. Não está tudo bem, mas tudo bem.", "reprovado", 2),
    Line("Bia (produto)", "Aqui parou de dar erro. Confirma que é pra valer antes de eu comemorar?", "melhorou", 30),
    Line("Marcinho (operações)", "Os telefones pararam. Restaurante recebendo pedido normal. Obrigado, de verdade.", "aprovado", 2),
    Line("Bia (produto)", "Anota o que aconteceu antes de dormir, por favor. Sexta que vem tem outra.", "aprovado", 8),
]
