import os
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from database import get_db, init_db, CATEGORIAS, notificar

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-troque-isso-em-producao")
app.config["UPLOAD_FOLDER"] = os.path.join(app.root_path, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "leocwegner@gmail.com")

init_db()


def is_admin(user):
    return bool(user) and user["email"] == ADMIN_EMAIL


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not is_admin(current_user()):
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


MAX_FOTOS_POR_BICO = 8
MAX_FOTOS_POR_COMPROVACAO = 6


def save_photos(file_storages, prefix, limit):
    caminhos = [save_photo(f, prefix) for f in file_storages[:limit]]
    return "|".join(c for c in caminhos if c) or None


def save_photo(file_storage, prefix):
    if not file_storage or not file_storage.filename or not allowed_file(file_storage.filename):
        return None
    filename = secure_filename(f"{prefix}_{file_storage.filename}")
    file_storage.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
    return filename


def pode_editar(bico):
    if bico["status"] != "aberto":
        return False
    criado = datetime.strptime(bico["created_at"], "%Y-%m-%d %H:%M:%S")
    return datetime.utcnow() - criado <= timedelta(minutes=5)


def parse_bico_form():
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    tier = request.form.get("tier", "")
    category = request.form.get("category", "").strip()
    location = request.form.get("location", "").strip()
    needs_materials = 1 if request.form.get("needs_materials") == "on" else 0
    materials_note = request.form.get("materials_note", "").strip()
    prazo = request.form.get("prazo", "").strip() or None

    try:
        price = float(request.form.get("price", ""))
    except ValueError:
        price = -1

    erro = None
    if tier not in ("informal", "profissional"):
        erro = "Escolha o tipo do bico (informal ou profissional)."
    elif not title or not description or not category or not location:
        erro = "Preencha todos os campos obrigatórios."
    elif price <= 0:
        erro = "O preço precisa ser maior que zero."

    dados = {
        "title": title,
        "description": description,
        "tier": tier,
        "category": category,
        "location": location,
        "price": price,
        "needs_materials": needs_materials,
        "materials_note": materials_note,
        "prazo": prazo,
    }
    return dados, erro


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if current_user() is None:
            session.clear()
            flash("Sua sessão expirou. Faça login novamente.")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def prestador_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            return redirect(url_for("login"))
        if not user["is_prestador"]:
            flash("Ative o papel de prestador no seu perfil para continuar.")
            return redirect(url_for("perfil"))
        return view(*args, **kwargs)

    return wrapped


def contratante_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            return redirect(url_for("login"))
        if not user["is_contratante"]:
            flash("Ative o papel de contratante no seu perfil para continuar.")
            return redirect(url_for("perfil"))
        return view(*args, **kwargs)

    return wrapped


def current_user():
    if "user_id" not in session:
        return None
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    db.close()
    return user


@app.context_processor
def inject_user():
    user = current_user()
    unread_count = 0
    if user:
        db = get_db()
        row = db.execute(
            "SELECT COUNT(*) AS n FROM notificacoes WHERE user_id = ? AND read = 0", (user["id"],)
        ).fetchone()
        db.close()
        unread_count = row["n"]
    return {"current_user": user, "unread_count": unread_count, "is_admin": is_admin(user)}


@app.errorhandler(403)
def forbidden(e):
    return render_template("erro.html", code=403, message="Você não tem permissão para acessar essa página."), 403


@app.errorhandler(404)
def not_found(e):
    return render_template("erro.html", code=404, message="Essa página não existe."), 404


@app.route("/")
def index():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return redirect(url_for("inicio"))


@app.route("/registrar", methods=["GET", "POST"])
def registrar():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("Preencha nome, email e senha.")
            return redirect(url_for("registrar"))

        is_prestador = 1 if request.form.get("is_prestador") == "on" else 0
        is_contratante = 1 if request.form.get("is_contratante") == "on" else 0

        if not is_prestador and not is_contratante:
            flash("Escolha pelo menos um jeito de usar o DuBico.")
            return redirect(url_for("registrar"))

        db = get_db()
        existing = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            db.close()
            flash("Já existe uma conta com esse email.")
            return redirect(url_for("registrar"))

        is_professional = 1 if (is_prestador and request.form.get("is_professional") == "on") else 0

        cur = db.execute(
            "INSERT INTO users (name, email, password_hash, is_prestador, is_contratante, is_professional) VALUES (?, ?, ?, ?, ?, ?)",
            (name, email, generate_password_hash(password), is_prestador, is_contratante, is_professional),
        )
        user_id = cur.lastrowid

        if is_professional:
            category = request.form.get("proof_category", "").strip()
            description = request.form.get("proof_description", "").strip()
            photo_path = save_photos(request.files.getlist("proof_photo"), f"user{user_id}", MAX_FOTOS_POR_COMPROVACAO)

            db.execute(
                "INSERT INTO professional_proofs (user_id, category, description, photo_path) VALUES (?, ?, ?, ?)",
                (user_id, category, description, photo_path),
            )

        db.commit()
        db.close()

        session["user_id"] = user_id
        session["name"] = name
        flash("Conta criada com sucesso!")
        return redirect(url_for("index"))

    return render_template("registrar.html", categorias=CATEGORIAS)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Preencha email e senha.")
            return redirect(url_for("login"))

        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        db.close()

        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Email ou senha inválidos.")
            return redirect(url_for("login"))

        session["user_id"] = user["id"]
        session["name"] = user["name"]
        return redirect(url_for("index"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/inicio")
@login_required
def inicio():
    user = current_user()
    tier = request.args.get("tier", "informal")
    if tier not in ("informal", "profissional"):
        tier = "informal"
    q = request.args.get("q", "").strip()

    db = get_db()

    em_andamento = []
    avaliadas = set()
    if user["is_prestador"]:
        em_andamento = db.execute(
            """SELECT bicos.*, users.name AS contratante_nome
               FROM bicos JOIN users ON users.id = bicos.contratante_id
               WHERE bicos.prestador_id = ? AND bicos.status IN ('em_andamento', 'concluido', 'pago')
               ORDER BY bicos.created_at DESC""",
            (user["id"],),
        ).fetchall()
        avaliadas = {
            row["bico_id"]
            for row in db.execute("SELECT bico_id FROM avaliacoes WHERE autor_id = ?", (user["id"],)).fetchall()
        }

    query = """SELECT bicos.*, users.name AS contratante_nome
               FROM bicos JOIN users ON users.id = bicos.contratante_id
               WHERE bicos.status = 'aberto' AND bicos.contratante_id != ? AND bicos.tier = ?"""
    params = [user["id"], tier]
    if q:
        like = f"%{q}%"
        query += " AND (bicos.title LIKE ? OR bicos.description LIKE ? OR bicos.category LIKE ? OR bicos.location LIKE ?)"
        params += [like, like, like, like]
    query += " ORDER BY bicos.created_at DESC"
    bicos = db.execute(query, params).fetchall()

    candidatadas = {}
    if user["is_prestador"]:
        rows = db.execute("SELECT bico_id, status FROM candidaturas WHERE prestador_id = ?", (user["id"],)).fetchall()
        candidatadas = {r["bico_id"]: r["status"] for r in rows}
    db.close()

    return render_template(
        "inicio.html",
        bicos=bicos,
        tier=tier,
        q=q,
        em_andamento=em_andamento,
        candidatadas=candidatadas,
        avaliadas=avaliadas,
    )


@app.route("/publicar")
@login_required
def publicar():
    user = current_user()
    bicos = []
    candidaturas_por_bico = {}
    avaliadas = set()
    editaveis = {}

    if user["is_contratante"]:
        db = get_db()
        bicos = db.execute(
            "SELECT * FROM bicos WHERE contratante_id = ? ORDER BY created_at DESC", (user["id"],)
        ).fetchall()

        editaveis = {bico["id"]: pode_editar(bico) for bico in bicos}

        for bico in bicos:
            candidatos = db.execute(
                """SELECT candidaturas.*, users.name, users.is_professional,
                          (SELECT ROUND(AVG(rating), 1) FROM avaliacoes WHERE alvo_id = users.id) AS avg_rating
                   FROM candidaturas JOIN users ON users.id = candidaturas.prestador_id
                   WHERE bico_id = ? ORDER BY candidaturas.created_at ASC""",
                (bico["id"],),
            ).fetchall()
            candidaturas_por_bico[bico["id"]] = candidatos

        avaliadas = {
            row["bico_id"]
            for row in db.execute("SELECT bico_id FROM avaliacoes WHERE autor_id = ?", (user["id"],)).fetchall()
        }
        db.close()

    return render_template(
        "publicar.html",
        bicos=bicos,
        candidaturas_por_bico=candidaturas_por_bico,
        avaliadas=avaliadas,
        editaveis=editaveis,
    )


@app.route("/publicar/novo", methods=["GET", "POST"])
@login_required
@contratante_required
def novo_bico():
    if request.method == "POST":
        dados, erro = parse_bico_form()
        if erro:
            flash(erro)
            return redirect(url_for("novo_bico"))

        db = get_db()
        cur = db.execute(
            """INSERT INTO bicos (contratante_id, title, description, tier, category, location, price, needs_materials, materials_note, prazo)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session["user_id"],
                dados["title"],
                dados["description"],
                dados["tier"],
                dados["category"],
                dados["location"],
                dados["price"],
                dados["needs_materials"],
                dados["materials_note"],
                dados["prazo"],
            ),
        )
        bico_id = cur.lastrowid

        fotos = request.files.getlist("fotos")[:MAX_FOTOS_POR_BICO]
        caminhos = [save_photo(f, f"bico{bico_id}") for f in fotos]
        caminhos = [c for c in caminhos if c]
        if caminhos:
            db.execute("UPDATE bicos SET fotos = ? WHERE id = ?", ("|".join(caminhos), bico_id))

        db.commit()
        db.close()
        flash("Bico publicado!")
        return redirect(url_for("publicar"))

    return render_template("novo_bico.html", categorias=CATEGORIAS, bico=None, max_fotos=MAX_FOTOS_POR_BICO)


@app.route("/bicos/<int:bico_id>/editar", methods=["GET", "POST"])
@login_required
@contratante_required
def editar_bico(bico_id):
    db = get_db()
    bico = db.execute(
        "SELECT * FROM bicos WHERE id = ? AND contratante_id = ?", (bico_id, session["user_id"])
    ).fetchone()
    if bico is None:
        db.close()
        abort(404)
    if not pode_editar(bico):
        db.close()
        flash("Esse bico não pode mais ser editado (passaram-se mais de 5 minutos da publicação, ou ele já não está aberto).")
        return redirect(url_for("publicar"))

    if request.method == "GET":
        db.close()
        return render_template("novo_bico.html", categorias=CATEGORIAS, bico=bico, max_fotos=MAX_FOTOS_POR_BICO)

    dados, erro = parse_bico_form()
    if erro:
        db.close()
        flash(erro)
        return redirect(url_for("editar_bico", bico_id=bico_id))

    fotos_atuais = bico["fotos"].split("|") if bico["fotos"] else []
    vagas = max(0, MAX_FOTOS_POR_BICO - len(fotos_atuais))
    novas = [save_photo(f, f"bico{bico_id}") for f in request.files.getlist("fotos")[:vagas]]
    fotos_atuais += [c for c in novas if c]

    db.execute(
        """UPDATE bicos SET title = ?, description = ?, tier = ?, category = ?, location = ?, price = ?,
           needs_materials = ?, materials_note = ?, prazo = ?, fotos = ? WHERE id = ?""",
        (
            dados["title"],
            dados["description"],
            dados["tier"],
            dados["category"],
            dados["location"],
            dados["price"],
            dados["needs_materials"],
            dados["materials_note"],
            dados["prazo"],
            "|".join(fotos_atuais) if fotos_atuais else None,
            bico_id,
        ),
    )
    db.commit()
    db.close()
    flash("Bico atualizado!")
    return redirect(url_for("publicar"))


@app.route("/bicos/<int:bico_id>/excluir", methods=["POST"])
@login_required
@contratante_required
def excluir_bico(bico_id):
    db = get_db()
    bico = db.execute(
        "SELECT * FROM bicos WHERE id = ? AND contratante_id = ? AND status = 'aberto'",
        (bico_id, session["user_id"]),
    ).fetchone()
    if bico is None:
        db.close()
        abort(404)

    db.execute("DELETE FROM bicos WHERE id = ?", (bico_id,))
    db.commit()
    db.close()
    flash("Bico excluído.")
    return redirect(url_for("publicar"))


@app.route("/bicos/<int:bico_id>/candidatar", methods=["POST"])
@login_required
@prestador_required
def candidatar(bico_id):
    db = get_db()
    bico = db.execute("SELECT * FROM bicos WHERE id = ?", (bico_id,)).fetchone()
    if bico is None or bico["status"] != "aberto":
        db.close()
        flash("Esse bico não está mais disponível.")
        return redirect(url_for("inicio"))
    if bico["contratante_id"] == session["user_id"]:
        db.close()
        flash("Você não pode se candidatar ao próprio bico.")
        return redirect(url_for("inicio"))

    try:
        db.execute(
            "INSERT INTO candidaturas (bico_id, prestador_id) VALUES (?, ?)",
            (bico_id, session["user_id"]),
        )
        notificar(
            db,
            bico["contratante_id"],
            f"{session['name']} se candidatou ao bico \"{bico['title']}\".",
            url_for("publicar"),
        )
        db.commit()
        flash("Candidatura enviada!")
    except db.IntegrityError:
        flash("Você já se candidatou a esse bico.")
    db.close()
    return redirect(url_for("inicio", tier=bico["tier"]))


@app.route("/bicos/<int:bico_id>/aceitar/<int:prestador_id>", methods=["POST"])
@login_required
@contratante_required
def aceitar_candidato(bico_id, prestador_id):
    db = get_db()
    bico = db.execute(
        "SELECT * FROM bicos WHERE id = ? AND contratante_id = ? AND status = 'aberto'",
        (bico_id, session["user_id"]),
    ).fetchone()
    if bico is None:
        db.close()
        abort(404)

    db.execute("UPDATE bicos SET status = 'em_andamento', prestador_id = ? WHERE id = ?", (prestador_id, bico_id))
    db.execute("UPDATE candidaturas SET status = 'aceito' WHERE bico_id = ? AND prestador_id = ?", (bico_id, prestador_id))
    db.execute(
        "UPDATE candidaturas SET status = 'rejeitado' WHERE bico_id = ? AND prestador_id != ?", (bico_id, prestador_id)
    )

    notificar(
        db,
        prestador_id,
        f"Você foi aceito no bico \"{bico['title']}\"!",
        url_for("chat", bico_id=bico_id, candidato_id=prestador_id),
    )
    rejeitados = db.execute(
        "SELECT prestador_id FROM candidaturas WHERE bico_id = ? AND prestador_id != ?", (bico_id, prestador_id)
    ).fetchall()
    for r in rejeitados:
        notificar(db, r["prestador_id"], f"Sua candidatura para \"{bico['title']}\" não foi aceita.")

    db.commit()
    db.close()
    flash("Prestador aceito! O bico agora está em andamento.")
    return redirect(url_for("publicar"))


@app.route("/bicos/<int:bico_id>/concluir", methods=["POST"])
@login_required
@contratante_required
def concluir_bico(bico_id):
    db = get_db()
    bico = db.execute(
        "SELECT * FROM bicos WHERE id = ? AND contratante_id = ? AND status = 'em_andamento'",
        (bico_id, session["user_id"]),
    ).fetchone()
    if bico is None:
        db.close()
        abort(404)

    db.execute("UPDATE bicos SET status = 'concluido' WHERE id = ?", (bico_id,))
    notificar(db, bico["prestador_id"], f"O bico \"{bico['title']}\" foi marcado como concluído.", url_for("inicio"))
    db.commit()
    db.close()
    flash("Bico marcado como concluído. Agora você pode pagar.")
    return redirect(url_for("publicar"))


@app.route("/bicos/<int:bico_id>/pagar", methods=["POST"])
@login_required
@contratante_required
def pagar_bico(bico_id):
    db = get_db()
    bico = db.execute(
        "SELECT * FROM bicos WHERE id = ? AND contratante_id = ? AND status = 'concluido'",
        (bico_id, session["user_id"]),
    ).fetchone()
    if bico is None:
        db.close()
        abort(404)

    db.execute("UPDATE bicos SET status = 'pago' WHERE id = ?", (bico_id,))
    notificar(db, bico["prestador_id"], f"Pagamento do bico \"{bico['title']}\" recebido!", url_for("inicio"))
    db.commit()
    db.close()
    flash("Pagamento simulado realizado com sucesso! Agora você pode avaliar o prestador.")
    return redirect(url_for("publicar"))


@app.route("/bicos/<int:bico_id>/avaliar", methods=["POST"])
@login_required
def avaliar_bico(bico_id):
    db = get_db()
    bico = db.execute("SELECT * FROM bicos WHERE id = ? AND status = 'pago'", (bico_id,)).fetchone()
    if bico is None:
        db.close()
        abort(404)

    user_id = session["user_id"]
    if user_id == bico["contratante_id"]:
        alvo_id = bico["prestador_id"]
        voltar = url_for("publicar")
    elif user_id == bico["prestador_id"]:
        alvo_id = bico["contratante_id"]
        voltar = url_for("inicio")
    else:
        db.close()
        abort(403)

    try:
        rating = int(request.form["rating"])
    except (KeyError, ValueError):
        rating = 0
    comment = request.form.get("comment", "").strip()
    if rating < 1 or rating > 5:
        db.close()
        flash("Nota inválida.")
        return redirect(voltar)

    foto_path = save_photo(request.files.get("foto"), f"avaliacao{bico_id}_{user_id}")

    try:
        db.execute(
            "INSERT INTO avaliacoes (bico_id, autor_id, alvo_id, rating, comment, foto_path) VALUES (?, ?, ?, ?, ?, ?)",
            (bico_id, user_id, alvo_id, rating, comment, foto_path),
        )
        notificar(db, alvo_id, f"Você recebeu uma avaliação de {rating}★ no bico \"{bico['title']}\".")
        db.commit()
        flash("Avaliação enviada!")
    except db.IntegrityError:
        flash("Você já avaliou esse bico.")
    db.close()
    return redirect(voltar)


@app.route("/conversas")
@login_required
def conversas():
    user = current_user()
    db = get_db()
    bicos = db.execute(
        """SELECT bicos.id AS bico_id, candidaturas.prestador_id AS candidato_id, bicos.title, bicos.status AS bico_status,
                  candidaturas.status AS candidatura_status, prestador.name AS outro_nome,
                  (SELECT text FROM mensagens WHERE bico_id = bicos.id AND candidato_id = candidaturas.prestador_id ORDER BY created_at DESC LIMIT 1) AS ultima_mensagem,
                  (SELECT created_at FROM mensagens WHERE bico_id = bicos.id AND candidato_id = candidaturas.prestador_id ORDER BY created_at DESC LIMIT 1) AS ultima_data
           FROM candidaturas
           JOIN bicos ON bicos.id = candidaturas.bico_id
           JOIN users AS prestador ON prestador.id = candidaturas.prestador_id
           WHERE bicos.contratante_id = ?
             AND (candidaturas.status = 'aceito' OR EXISTS (
                   SELECT 1 FROM mensagens WHERE bico_id = bicos.id AND candidato_id = candidaturas.prestador_id
             ))

           UNION ALL

           SELECT bicos.id, candidaturas.prestador_id, bicos.title, bicos.status,
                  candidaturas.status, contratante.name,
                  (SELECT text FROM mensagens WHERE bico_id = bicos.id AND candidato_id = candidaturas.prestador_id ORDER BY created_at DESC LIMIT 1),
                  (SELECT created_at FROM mensagens WHERE bico_id = bicos.id AND candidato_id = candidaturas.prestador_id ORDER BY created_at DESC LIMIT 1)
           FROM candidaturas
           JOIN bicos ON bicos.id = candidaturas.bico_id
           JOIN users AS contratante ON contratante.id = bicos.contratante_id
           WHERE candidaturas.prestador_id = ?
             AND (candidaturas.status = 'aceito' OR EXISTS (
                   SELECT 1 FROM mensagens WHERE bico_id = bicos.id AND candidato_id = candidaturas.prestador_id
             ))

           ORDER BY ultima_data DESC""",
        (user["id"], user["id"]),
    ).fetchall()
    db.close()
    return render_template("conversas.html", bicos=bicos)


@app.route("/bicos/<int:bico_id>/chat/<int:candidato_id>", methods=["GET", "POST"])
@login_required
def chat(bico_id, candidato_id):
    db = get_db()
    bico = db.execute("SELECT * FROM bicos WHERE id = ?", (bico_id,)).fetchone()
    if bico is None:
        db.close()
        abort(404)

    candidatura = db.execute(
        "SELECT * FROM candidaturas WHERE bico_id = ? AND prestador_id = ?", (bico_id, candidato_id)
    ).fetchone()
    if candidatura is None:
        db.close()
        abort(404)

    user_id = session["user_id"]
    if user_id not in (bico["contratante_id"], candidato_id):
        db.close()
        abort(403)

    outro_id = candidato_id if user_id == bico["contratante_id"] else bico["contratante_id"]

    if request.method == "POST":
        text = request.form.get("text", "").strip()
        if text:
            db.execute(
                "INSERT INTO mensagens (bico_id, candidato_id, sender_id, text) VALUES (?, ?, ?, ?)",
                (bico_id, candidato_id, user_id, text),
            )
            notificar(
                db, outro_id, f"Nova mensagem sobre \"{bico['title']}\".", url_for("chat", bico_id=bico_id, candidato_id=candidato_id)
            )
            db.commit()
        db.close()
        return redirect(url_for("chat", bico_id=bico_id, candidato_id=candidato_id))

    outro = db.execute("SELECT * FROM users WHERE id = ?", (outro_id,)).fetchone()
    mensagens = db.execute(
        """SELECT mensagens.*, users.name AS sender_name
           FROM mensagens JOIN users ON users.id = mensagens.sender_id
           WHERE bico_id = ? AND candidato_id = ? ORDER BY mensagens.created_at ASC""",
        (bico_id, candidato_id),
    ).fetchall()
    db.close()
    return render_template("chat.html", bico=bico, outro=outro, mensagens=mensagens, user_id=user_id)


@app.route("/prestadores/<int:user_id>")
@login_required
def ver_perfil(user_id):
    db = get_db()
    pessoa = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if pessoa is None:
        db.close()
        abort(404)

    proofs = []
    bicos_feitos = []
    if pessoa["is_prestador"]:
        proofs = db.execute(
            "SELECT * FROM professional_proofs WHERE user_id = ? ORDER BY id ASC", (user_id,)
        ).fetchall()
        bicos_feitos = db.execute(
            "SELECT * FROM bicos WHERE prestador_id = ? AND status = 'pago' ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()

    rating_info = db.execute(
        "SELECT ROUND(AVG(rating), 1) AS media, COUNT(*) AS total FROM avaliacoes WHERE alvo_id = ?",
        (user_id,),
    ).fetchone()
    avaliacoes = db.execute(
        """SELECT avaliacoes.*, bicos.title FROM avaliacoes JOIN bicos ON bicos.id = avaliacoes.bico_id
           WHERE avaliacoes.alvo_id = ? ORDER BY avaliacoes.created_at DESC""",
        (user_id,),
    ).fetchall()
    db.close()

    membro_desde = datetime.strptime(pessoa["created_at"], "%Y-%m-%d %H:%M:%S").strftime("%m/%Y")
    return render_template(
        "ver_perfil.html",
        pessoa=pessoa,
        proofs=proofs,
        rating_info=rating_info,
        avaliacoes=avaliacoes,
        bicos_feitos=bicos_feitos,
        membro_desde=membro_desde,
    )


@app.route("/notificacoes")
@login_required
def notificacoes():
    db = get_db()
    lista = db.execute(
        "SELECT * FROM notificacoes WHERE user_id = ? ORDER BY created_at DESC LIMIT 50", (session["user_id"],)
    ).fetchall()
    db.execute("UPDATE notificacoes SET read = 1 WHERE user_id = ?", (session["user_id"],))
    db.commit()
    db.close()
    return render_template("notificacoes.html", lista=lista)


@app.route("/perfil")
@login_required
def perfil():
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    proofs = []
    bicos_feitos = []
    if user["is_prestador"]:
        proofs = db.execute(
            "SELECT * FROM professional_proofs WHERE user_id = ? ORDER BY id ASC", (user["id"],)
        ).fetchall()
        bicos_feitos = db.execute(
            "SELECT * FROM bicos WHERE prestador_id = ? ORDER BY created_at DESC", (user["id"],)
        ).fetchall()
    categorias_restantes = [c for c in CATEGORIAS["profissional"] if c not in {p["category"] for p in proofs}]

    rating_info = db.execute(
        "SELECT ROUND(AVG(rating), 1) AS media, COUNT(*) AS total FROM avaliacoes WHERE alvo_id = ?",
        (user["id"],),
    ).fetchone()
    avaliacoes = db.execute(
        """SELECT avaliacoes.*, bicos.title FROM avaliacoes JOIN bicos ON bicos.id = avaliacoes.bico_id
           WHERE avaliacoes.alvo_id = ? ORDER BY avaliacoes.created_at DESC""",
        (user["id"],),
    ).fetchall()
    db.close()
    membro_desde = datetime.strptime(user["created_at"], "%Y-%m-%d %H:%M:%S").strftime("%m/%Y")
    return render_template(
        "perfil.html",
        user=user,
        proofs=proofs,
        categorias_restantes=categorias_restantes,
        bicos_feitos=bicos_feitos,
        rating_info=rating_info,
        avaliacoes=avaliacoes,
        categorias=CATEGORIAS,
        membro_desde=membro_desde,
    )


@app.route("/perfil/editar", methods=["GET", "POST"])
@login_required
def editar_perfil():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        nova_senha = request.form.get("nova_senha", "").strip()
        bio = request.form.get("bio", "").strip()

        if not name or not email:
            flash("Nome e email são obrigatórios.")
            return redirect(url_for("editar_perfil"))

        db = get_db()
        existing = db.execute("SELECT id FROM users WHERE email = ? AND id != ?", (email, session["user_id"])).fetchone()
        if existing:
            db.close()
            flash("Esse email já está em uso por outra conta.")
            return redirect(url_for("editar_perfil"))

        db.execute(
            "UPDATE users SET name = ?, email = ?, bio = ? WHERE id = ?", (name, email, bio, session["user_id"])
        )
        if nova_senha:
            db.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(nova_senha), session["user_id"]),
            )
        avatar_path = save_photo(request.files.get("avatar"), f"avatar{session['user_id']}")
        if avatar_path:
            antigo = db.execute(
                "SELECT avatar_path FROM users WHERE id = ?", (session["user_id"],)
            ).fetchone()["avatar_path"]
            db.execute("UPDATE users SET avatar_path = ? WHERE id = ?", (avatar_path, session["user_id"]))
            if antigo:
                caminho_antigo = os.path.join(app.config["UPLOAD_FOLDER"], antigo)
                if os.path.exists(caminho_antigo):
                    os.remove(caminho_antigo)
        db.commit()
        db.close()

        session["name"] = name
        flash("Perfil atualizado!")
        return redirect(url_for("perfil"))

    return render_template("editar_perfil.html", user=current_user())


@app.route("/perfil/ativar-papel", methods=["POST"])
@login_required
def ativar_papel():
    papel = request.form.get("papel")
    if papel not in ("prestador", "contratante"):
        abort(400)

    db = get_db()
    if papel == "prestador":
        db.execute("UPDATE users SET is_prestador = 1 WHERE id = ?", (session["user_id"],))
    else:
        db.execute("UPDATE users SET is_contratante = 1 WHERE id = ?", (session["user_id"],))
    db.commit()
    db.close()
    flash(f"Agora você também pode usar o DuBico como {papel}!")
    return redirect(url_for("perfil"))


@app.route("/perfil/desativar-papel", methods=["POST"])
@login_required
def desativar_papel():
    papel = request.form.get("papel")
    if papel not in ("prestador", "contratante"):
        abort(400)

    user = current_user()
    if not (user["is_prestador"] and user["is_contratante"]):
        flash("Você só pode desativar um papel se tiver os dois ativos.")
        return redirect(url_for("perfil"))

    db = get_db()
    if papel == "prestador":
        pendente = db.execute(
            "SELECT id FROM bicos WHERE prestador_id = ? AND status IN ('em_andamento', 'concluido')",
            (user["id"],),
        ).fetchone()
        if pendente:
            db.close()
            flash("Você não pode desativar o papel de prestador porque tem um trabalho em andamento. Finalize-o primeiro.")
            return redirect(url_for("perfil"))
        db.execute("UPDATE users SET is_prestador = 0 WHERE id = ?", (user["id"],))
    else:
        pendente = db.execute(
            "SELECT id FROM bicos WHERE contratante_id = ? AND status IN ('aberto', 'em_andamento', 'concluido')",
            (user["id"],),
        ).fetchone()
        if pendente:
            db.close()
            flash("Você não pode desativar o papel de contratante porque tem bicos em aberto ou em andamento. Feche-os primeiro.")
            return redirect(url_for("perfil"))
        db.execute("UPDATE users SET is_contratante = 0 WHERE id = ?", (user["id"],))

    db.commit()
    db.close()
    flash(f"Papel de {papel} desativado.")
    return redirect(url_for("perfil"))


@app.route("/perfil/tornar-profissional", methods=["POST"])
@login_required
@prestador_required
def tornar_profissional():
    category = request.form.get("proof_category", "").strip()
    description = request.form.get("proof_description", "").strip()
    photo_path = save_photos(
        request.files.getlist("proof_photo"), f"user{session['user_id']}", MAX_FOTOS_POR_COMPROVACAO
    )

    db = get_db()
    existing = db.execute(
        "SELECT id FROM professional_proofs WHERE user_id = ? AND category = ?",
        (session["user_id"], category),
    ).fetchone()
    if existing is not None:
        db.close()
        flash(f"Você já tem uma comprovação enviada para {category}.")
        return redirect(url_for("perfil"))

    db.execute("UPDATE users SET is_professional = 1 WHERE id = ?", (session["user_id"],))
    db.execute(
        "INSERT INTO professional_proofs (user_id, category, description, photo_path) VALUES (?, ?, ?, ?)",
        (session["user_id"], category, description, photo_path),
    )
    db.commit()
    db.close()
    flash("Comprovação profissional enviada!")
    return redirect(url_for("perfil"))


@app.route("/admin")
@login_required
@admin_required
def admin():
    db = get_db()
    usuarios = db.execute(
        """SELECT users.*,
                  (SELECT COUNT(*) FROM bicos WHERE contratante_id = users.id) AS n_bicos,
                  (SELECT COUNT(*) FROM candidaturas WHERE prestador_id = users.id) AS n_candidaturas
           FROM users ORDER BY created_at DESC"""
    ).fetchall()
    db.close()
    return render_template("admin.html", usuarios=usuarios)


@app.route("/admin/usuarios/<int:user_id>/excluir", methods=["POST"])
@login_required
@admin_required
def admin_excluir_usuario(user_id):
    if user_id == session["user_id"]:
        flash("Você não pode excluir a própria conta de administrador por aqui.")
        return redirect(url_for("admin"))

    db = get_db()
    alvo = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if alvo is None:
        db.close()
        abort(404)

    arquivos = []
    if alvo["avatar_path"]:
        arquivos.append(alvo["avatar_path"])
    for row in db.execute("SELECT fotos FROM bicos WHERE contratante_id = ? AND fotos IS NOT NULL", (user_id,)):
        arquivos += row["fotos"].split("|")
    for row in db.execute(
        "SELECT photo_path FROM professional_proofs WHERE user_id = ? AND photo_path IS NOT NULL", (user_id,)
    ):
        arquivos += row["photo_path"].split("|")
    for row in db.execute(
        "SELECT foto_path FROM avaliacoes WHERE (autor_id = ? OR alvo_id = ?) AND foto_path IS NOT NULL",
        (user_id, user_id),
    ):
        arquivos.append(row["foto_path"])

    db.execute("UPDATE bicos SET prestador_id = NULL WHERE prestador_id = ?", (user_id,))
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()
    db.close()

    for nome in arquivos:
        caminho = os.path.join(app.config["UPLOAD_FOLDER"], nome)
        if os.path.exists(caminho):
            os.remove(caminho)

    flash(f"Conta de {alvo['name']} excluída.")
    return redirect(url_for("admin"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", debug=True, port=5001, use_reloader=False)
