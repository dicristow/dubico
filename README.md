# Do Bico

App web para achar e publicar bicos (trabalhos temporários), com duas camadas:
- **Informal**: limpeza, jardinagem, pintura, mudança, etc.
- **Profissional**: eletricista, encanador, etc. — exige comprovação (foto/recomendação).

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
- `templates/` — páginas HTML (Jinja2 + Tailwind via CDN)
- `static/uploads/` — fotos de comprovação profissional
- `dobico.db` — banco de dados (criado automaticamente no primeiro `python3 app.py`, não precisa versionar)

## Fluxo implementado

1. Cadastro como **prestador** ou **contratante**; prestador pode marcar que é profissional e anexar prova (categoria + descrição + foto)
2. Contratante publica um bico: título, descrição, categoria (informal/profissional), local, preço, e se precisa que o prestador leve material próprio
3. Prestador vê o feed de bicos abertos, filtra por tipo, e se candidata
4. Contratante vê os candidatos de cada bico (com a nota média de cada um) e aceita um
5. Contratante e prestador combinam os detalhes pelo **chat** do bico
6. Contratante marca o bico como concluído
7. Contratante "paga" (pagamento simulado — sem gateway real)
8. Contratante avalia o prestador (1-5 estrelas + comentário)
9. **Notificações** avisam cada usuário nos momentos-chave: nova candidatura, aceite/rejeição, nova mensagem, pagamento recebido, avaliação recebida
10. Local de cada bico tem um link "ver no mapa" que abre o Google Maps com o endereço
11. Perfil mostra dados do usuário, comprovação profissional, nota média e avaliações recebidas

## Fora do escopo (ideias para evoluir depois da entrega)

- Chat em tempo real (hoje é por reload de página, sem WebSocket)
- Geolocalização real com coordenadas/mapa embutido (hoje é um link pro Google Maps)
- Verificação de fato do certificado profissional (hoje é só upload de foto/texto, sem validação humana)
- Notificações push de verdade (hoje é só dentro do app)

## Sugestão de divisão de tarefas no grupo

- **Pessoa A — Banco e backend de bicos**: ajustar `database.py`/rotas de publicar, listar e filtrar bicos
- **Pessoa B — Backend de usuários**: cadastro, login, perfil, comprovação profissional
- **Pessoa C — Frontend/visual**: ajustar `templates/`, cores, responsividade, ícones
- **Pessoa D — Fluxo de candidatura/pagamento + apresentação**: aceitar candidato, concluir, pagar simulado, e preparar o roteiro de demo

Todo mundo trabalha no mesmo `app.py`/`templates`, então recomendo usar Git com branches por pessoa e dar merge ao final de cada etapa, para não sobrescrever o trabalho um do outro.
