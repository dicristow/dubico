# DuBico

App mobile-first para achar e publicar bicos (trabalhos temporários), com duas camadas:
- **Bicos**: limpeza, jardinagem, pintura, mudança, etc.
- **Profissionais**: eletricista, encanador, etc. — exige comprovação (foto/recomendação).

Uma mesma conta pode ser **contratante** (publica bicos) e **prestador** (faz bicos) ao mesmo tempo — dá pra ativar os dois papéis no cadastro ou depois, pelo Perfil.

## Como rodar

```bash
cd "claudinho"
source venv/bin/activate
python3 app.py
```

Abra http://localhost:5001 no navegador (ou no celular, se estiver na mesma rede, trocando `localhost` pelo IP do computador).

Se a pasta `venv` não existir ainda na máquina de outra pessoa do grupo:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Estrutura

- `app.py` — rotas e lógica (Flask)
- `database.py` — schema do banco (SQLite) e categorias
- `templates/` — páginas HTML (Jinja2 + Tailwind via CDN); `_icons.html` tem os ícones reutilizáveis (macro `icon(nome, classe)`)
- `static/uploads/` — fotos de comprovação profissional
- `dobico.db` — banco de dados (criado automaticamente no primeiro `python3 app.py`, não precisa versionar)

## Navegação (4 abas, igual pra todo mundo)

1. **Início** — busca + abas "Bicos" / "Profissionais" + seus trabalhos em andamento (se for prestador) + feed de sugestões
2. **Publicar** — suas publicações como contratante (candidatos, aceitar, concluir, pagar, avaliar) + botão para criar um novo bico
3. **Chat** — lista de conversas, uma por candidatura (já disponível antes do aceite, não só depois)
4. **Perfil** — dados da conta, ativar papel de prestador/contratante, virar profissional, editar informações, sair

## Fluxo implementado

1. Cadastro marcando **contratante**, **prestador**, ou os dois; prestador pode marcar que é profissional e anexar prova (categoria + descrição + foto). Quem só ativou um papel pode ativar o outro depois, pelo Perfil
2. Contratante publica um bico: título, descrição, categoria (informal/profissional), local, preço, e se precisa que o prestador leve material próprio
3. Prestador busca/filtra na aba Início e se candidata
4. Contratante vê os candidatos de cada bico (com nota média, selo de profissional) na aba Publicar; antes de aceitar, pode **ver o perfil público** do candidato (avaliações, comprovação profissional) e **conversar** com ele pelo chat
5. Contratante aceita um candidato e os dois continuam combinando os detalhes pelo chat
6. Contratante marca o bico como concluído
7. Contratante "paga" (pagamento simulado — sem gateway real)
8. Contratante avalia o prestador (1-5 estrelas + comentário)
9. **Notificações** avisam cada usuário nos momentos-chave: nova candidatura, aceite/rejeição, nova mensagem, pagamento recebido, avaliação recebida
10. Local de cada bico tem um link "ver no mapa" que abre o Google Maps com o endereço

## Fora do escopo (ideias para evoluir depois da entrega)

- Chat em tempo real (hoje é por reload de página, sem WebSocket)
- Geolocalização real com coordenadas/mapa embutido (hoje é um link pro Google Maps)
- Verificação de fato do certificado profissional (hoje é só upload de foto/texto, sem validação humana)
- Notificações push de verdade (hoje é só dentro do app)

## Sugestão de divisão de tarefas no grupo

- **Pessoa A — Banco e backend de bicos**: ajustar `database.py`/rotas de publicar, listar e filtrar bicos
- **Pessoa B — Backend de usuários**: cadastro, login, perfil, papéis duplos, comprovação profissional
- **Pessoa C — Frontend/visual**: ajustar `templates/`, cores, responsividade, ícones
- **Pessoa D — Fluxo de candidatura/pagamento + apresentação**: aceitar candidato, concluir, pagar simulado, e preparar o roteiro de demo

Todo mundo trabalha no mesmo `app.py`/`templates`, então recomendo usar Git com branches por pessoa e dar merge ao final de cada etapa, para não sobrescrever o trabalho um do outro.
