DuBico



site mobile pra achar e postar bico (trampo temporario). tem 2 tipos:

- bico normal: limpeza, cortar grama, pintar parede, ajudar em mudanca, essas coisas

- profissional: eletricista, encanador, etc (ai tem q mandar foto ou algo comprovando q sabe fazer)



a msm conta da pra contratar e trampar ao msm tempo, so marcar la no cadastro ou mudar no perfil depois



--- como rodar ---


abrir leonardoWegner.pythonanywhere.com


se alguem do grupo baixar e n tiver a pasta venv ainda, roda isso antes:

python3 -m venv venv

source venv/bin/activate

pip install -r requirements.txt



--- arquivos do projeto ---



- app.py -> as rotas e o codigo principal em flask

- database.py -> tabelas do sqlite e as categorias

- templates/ -> os html (jinja + tailwind direto do link), o _icons.html eh onde ta os icones

- static/uploads/ -> pasta onde cai as foto de comprovacao dos profissional

- dobico.db -> arquivo do banco (ele cria sozinho qnd roda o app.py pela primeira vez, n sobe isso pro git)



--- telas (as 4 aba de baixo) ---



1. inicio - barra de pesquisa, aba de bicos e profissionais, os trampo q vc ta fazendo e o feed

2. publicar - os bico q vc criou (da pra ver quem candidatou, aceitar, finalizar, pagar, avaliar) e botao de criar bico novo

3. chat - conversa com o pessoal (ja abre antes msm de aceitar o cara no trampo)

4. perfil - suas info, mudar se quer trabalhar ou contratar, virar profissional, sair da conta



--- oq ja ta funcionando ---



- cadastro escolhendo se vai contratar, trabalhar ou os 2. se for profissional tem q mandar categoria, descricao e foto. da pra mudar isso no perfil dps tbm

- postar bico colocando titulo, descricao, categoria, endereco, valor e se precisa levar ferramenta

- pesquisar e filtrar bico no inicio e se candidatar

- ver quem se candidatou nos seus bico (mostra nota e se eh profissional), abrir o perfil do cara pra ver avaliacao/foto e chamar no chat antes de fechar

- aceitar o candidato e combinar pelo chat

- marcar como concluido qnd terminar

- pagar (eh so simulacao, n tem pix nem cartao de vdd)

- dar nota de 1 a 5 estrelas e comentar sobre o prestador

- notificacao qnd alguem candidata, aceita, manda msg, paga ou avalia

- botao de ver no mapa q joga o endereco direto pro google maps



--- divisao do grupo ---



- Leonardo: banco de dados (database.py) e parte de criar, listar e filtrar os bicos

- Pedro: login, cadastro, perfil, negocio de duas funcoes na msm conta e upload da comprovacao

- Matheus: mexer nos html (templates/), cor, deixar bonito no celular, icones

- Christopher: parte de aceitar candidato, finalizar trampo, pagamento fake e montar a apresentacao
