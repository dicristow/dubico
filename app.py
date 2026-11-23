import os
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from database import get_db, init_db, CATEGORIAS, notificar

app = Flask(__name__)
app.secret_key = "dev-secret-troque-isso-em-producao"
app.config["UPLOAD_FOLDER"] = os.path.join(app.root_path, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if session.get("role") != role:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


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
    return {"current_user": user, "unread_count": unread_count}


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
    if session.get("role") == "prestador":
        return redirect(url_for("feed"))
    return redirect(url_for("meus_bicos"))


@app.route("/registrar", methods=["GET", "POST"])
def registrar():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        role = request.form["role"]

        if role not in ("prestador", "contratante"):
            flash("Escolha um tipo de conta válido.")
            return redirect(url_for("registrar"))

        db = get_db()
        existing = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            db.close()
            flash("Já existe uma conta com esse email.")
            return redirect(url_for("registrar"))

        is_professional = 1 if (role == "prestador" and request.form.get("is_professional") == "on") else 0

        cur = db.execute(
            "INSERT INTO users (name, email, password_hash, role, is_professional) VALUES (?, ?, ?, ?, ?)",
            (name, email, generate_password_hash(password), role, is_professional),
        )
        user_id = cur.lastrowid

        if is_professional:
            category = request.form.get("proof_category", "").strip()
            description = request.form.get("proof_description", "").strip()
            photo_path = None

            photo = request.files.get("proof_photo")
            if photo and photo.filename and allowed_file(photo.filename):
                filename = secure_filename(f"user{user_id}_{photo.filename}")
                photo.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
                photo_path = filename

            db.execute(
                "INSERT INTO professional_proofs (user_id, category, description, photo_path) VALUES (?, ?, ?, ?)",
                (user_id, category, description, photo_path),
            )

        db.commit()
        db.close()

        session["user_id"] = user_id
        session["role"] = role
        session["name"] = name
        flash("Conta criada com sucesso!")
        return redirect(url_for("index"))

    return render_template("registrar.html", categorias=CATEGORIAS)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        db.close()

        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Email ou senha inválidos.")
            return redirect(url_for("login"))

        session["user_id"] = user["id"]
        session["role"] = user["role"]
        session["name"] = user["name"]
        return redirect(url_for("index"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/feed")
@login_required
@role_required("prestador")
def feed():
    tier = request.args.get("tier", "")
    db = get_db()
    query = "SELECT bicos.*, users.name AS contratante_nome FROM bicos JOIN users ON users.id = bicos.contratante_id WHERE bicos.status = 'aberto'"
    params = []
    if tier in ("informal", "profissional"):
        query += " AND bicos.tier = ?"
        params.append(tier)
    query += " ORDER BY bicos.created_at DESC"
    bicos = db.execute(query, params).fetchall()

    minhas_candidaturas = db.execute(
        "SELECT bico_id, status FROM candidaturas WHERE prestador_id = ?", (session["user_id"],)
    ).fetchall()
    db.close()

    candidatadas = {c["bico_id"]: c["status"] for c in minhas_candidaturas}
    return render_template("feed.html", bicos=bicos, tier=tier, candidatadas=candidatadas)


@app.route("/bicos/novo", methods=["GET", "POST"])
@login_required
@role_required("contratante")
def novo_bico():
    if request.method == "POST":
        title = request.form["title"].strip()
        description = request.form["description"].strip()
        tier = request.form.get("tier", "")
        category = request.form.get("category", "").strip()
        location = request.form["location"].strip()
        needs_materials = 1 if request.form.get("needs_materials") == "on" else 0
        materials_note = request.form.get("materials_note", "").strip()

        try:
            price = float(request.form["price"])
        except ValueError:
            price = -1

        if tier not in ("informal", "profissional"):
            flash("Escolha o tipo do bico (informal ou profissional).")
            return redirect(url_for("novo_bico"))
        if not title or not description or not category or not location:
            flash("Preencha todos os campos obrigatórios.")
            return redirect(url_for("novo_bico"))
        if price <= 0:
            flash("O preço precisa ser maior que zero.")
            return redirect(url_for("novo_bico"))

        db = get_db()
        db.execute(
            """INSERT INTO bicos (contratante_id, title, description, tier, category, location, price, needs_materials, materials_note)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (session["user_id"], title, description, tier, category, location, price, needs_materials, materials_note),
        )
        db.commit()
        db.close()
        flash("Bico publicado!")
        return redirect(url_for("meus_bicos"))

    return render_template("novo_bico.html", categorias=CATEGORIAS)


@app.route("/meus-bicos")
@login_required
@role_required("contratante")
def meus_bicos():
    db = get_db()
    bicos = db.execute(
        "SELECT * FROM bicos WHERE contratante_id = ? ORDER BY created_at DESC", (session["user_id"],)
    ).fetchall()

    candidaturas_por_bico = {}
    for bico in bicos:
        candidatos = db.execute(
            """SELECT candidaturas.*, users.name, users.is_professional,
                      (SELECT ROUND(AVG(rating), 1) FROM avaliacoes WHERE prestador_id = users.id) AS avg_rating
               FROM candidaturas JOIN users ON users.id = candidaturas.prestador_id
               WHERE bico_id = ? ORDER BY candidaturas.created_at ASC""",
            (bico["id"],),
        ).fetchall()
        candidaturas_por_bico[bico["id"]] = candidatos

    avaliadas = {
        row["bico_id"]
        for row in db.execute(
            "SELECT bico_id FROM avaliacoes WHERE contratante_id = ?", (session["user_id"],)
        ).fetchall()
    }
    db.close()

    return render_template(
        "meus_bicos.html", bicos=bicos, candidaturas_por_bico=candidaturas_por_bico, avaliadas=avaliadas
    )


@app.route("/bicos/<int:bico_id>/candidatar", methods=["POST"])
@login_required
@role_required("prestador")
def candidatar(bico_id):
    db = get_db()
    bico = db.execute("SELECT * FROM bicos WHERE id = ?", (bico_id,)).fetchone()
    if bico is None or bico["status"] != "aberto":
        db.close()
        flash("Esse bico não está mais disponível.")
        return redirect(url_for("feed"))

    try:
        db.execute(
            "INSERT INTO candidaturas (bico_id, prestador_id) VALUES (?, ?)",
            (bico_id, session["user_id"]),
        )
        notificar(
            db,
            bico["contratante_id"],
            f"{session['name']} se candidatou ao bico \"{bico['title']}\".",
            url_for("meus_bicos"),
        )
        db.commit()
        flash("Candidatura enviada!")
    except db.IntegrityError:
        flash("Você já se candidatou a esse bico.")
    db.close()
    return redirect(url_for("feed"))


@app.route("/bicos/<int:bico_id>/aceitar/<int:prestador_id>", methods=["POST"])
@login_required
@role_required("contratante")
def aceitar_candidato(bico_id, prestador_id):
    db = get_db()
    bico = db.execute("SELECT * FROM bicos WHERE id = ? AND contratante_id = ?", (bico_id, session["user_id"])).fetchone()
    if bico is None:
        db.close()
        abort(404)

    db.execute("UPDATE bicos SET status = 'em_andamento', prestador_id = ? WHERE id = ?", (prestador_id, bico_id))
    db.execute("UPDATE candidaturas SET status = 'aceito' WHERE bico_id = ? AND prestador_id = ?", (bico_id, prestador_id))
    db.execute(
        "UPDATE candidaturas SET status = 'rejeitado' WHERE bico_id = ? AND prestador_id != ?", (bico_id, prestador_id)
    )

    notificar(db, prestador_id, f"Você foi aceito no bico \"{bico['title']}\"!", url_for("chat", bico_id=bico_id))
    rejeitados = db.execute(
        "SELECT prestador_id FROM candidaturas WHERE bico_id = ? AND prestador_id != ?", (bico_id, prestador_id)
    ).fetchall()
    for r in rejeitados:
        notificar(db, r["prestador_id"], f"Sua candidatura para \"{bico['title']}\" não foi aceita.")

    db.commit()
    db.close()
    flash("Prestador aceito! O bico agora está em andamento.")
    return redirect(url_for("meus_bicos"))


@app.route("/bicos/<int:bico_id>/concluir", methods=["POST"])
@login_required
@role_required("contratante")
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
    notificar(db, bico["prestador_id"], f"O bico \"{bico['title']}\" foi marcado como concluído.", url_for("meus_trabalhos"))
    db.commit()
    db.close()
    flash("Bico marcado como concluído. Agora você pode pagar.")
    return redirect(url_for("meus_bicos"))


@app.route("/bicos/<int:bico_id>/pagar", methods=["POST"])
@login_required
@role_required("contratante")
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
    notificar(db, bico["prestador_id"], f"Pagamento do bico \"{bico['title']}\" recebido!", url_for("meus_trabalhos"))
    db.commit()
    db.close()
    flash("Pagamento simulado realizado com sucesso! Agora você pode avaliar o prestador.")
    return redirect(url_for("meus_bicos"))


@app.route("/bicos/<int:bico_id>/avaliar", methods=["POST"])
@login_required
@role_required("contratante")
def avaliar_bico(bico_id):
    rating = int(request.form["rating"])
    comment = request.form.get("comment", "").strip()

    db = get_db()
    bico = db.execute(
        "SELECT * FROM bicos WHERE id = ? AND contratante_id = ? AND status = 'pago'",
        (bico_id, session["user_id"]),
    ).fetchone()
    if bico is None:
        db.close()
        abort(404)

    if rating < 1 or rating > 5:
        db.close()
        flash("Nota inválida.")
        return redirect(url_for("meus_bicos"))

    try:
        db.execute(
            "INSERT INTO avaliacoes (bico_id, prestador_id, contratante_id, rating, comment) VALUES (?, ?, ?, ?, ?)",
            (bico_id, bico["prestador_id"], session["user_id"], rating, comment),
        )
        notificar(db, bico["prestador_id"], f"Você recebeu uma avaliação de {rating}★ no bico \"{bico['title']}\".")
        db.commit()
        flash("Avaliação enviada!")
    except db.IntegrityError:
        flash("Você já avaliou esse bico.")
    db.close()
    return redirect(url_for("meus_bicos"))


@app.route("/meus-trabalhos")
@login_required
@role_required("prestador")
def meus_trabalhos():
    db = get_db()
    bicos = db.execute(
        """SELECT bicos.*, users.name AS contratante_nome
           FROM bicos JOIN users ON users.id = bicos.contratante_id
           WHERE bicos.prestador_id = ? ORDER BY bicos.created_at DESC""",
        (session["user_id"],),
    ).fetchall()
    db.close()
    return render_template("meus_trabalhos.html", bicos=bicos)


@app.route("/bicos/<int:bico_id>/chat", methods=["GET", "POST"])
@login_required
def chat(bico_id):
    db = get_db()
    bico = db.execute("SELECT * FROM bicos WHERE id = ?", (bico_id,)).fetchone()
    if bico is None:
        db.close()
        abort(404)

    user_id = session["user_id"]
    if user_id not in (bico["contratante_id"], bico["prestador_id"]):
        db.close()
        abort(403)

    if request.method == "POST":
        text = request.form.get("text", "").strip()
        if text:
            db.execute(
                "INSERT INTO mensagens (bico_id, sender_id, text) VALUES (?, ?, ?)",
                (bico_id, user_id, text),
            )
            outro_id = bico["prestador_id"] if user_id == bico["contratante_id"] else bico["contratante_id"]
            notificar(db, outro_id, f"Nova mensagem sobre \"{bico['title']}\".", url_for("chat", bico_id=bico_id))
            db.commit()
        db.close()
        return redirect(url_for("chat", bico_id=bico_id))

    mensagens = db.execute(
        """SELECT mensagens.*, users.name AS sender_name
           FROM mensagens JOIN users ON users.id = mensagens.sender_id
           WHERE bico_id = ? ORDER BY mensagens.created_at ASC""",
        (bico_id,),
    ).fetchall()
    db.close()
    return render_template("chat.html", bico=bico, mensagens=mensagens, user_id=user_id)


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
    proof = None
    bicos_feitos = []
    avaliacoes = []
    rating_info = None
    if user["role"] == "prestador":
        if user["is_professional"]:
            proof = db.execute("SELECT * FROM professional_proofs WHERE user_id = ?", (user["id"],)).fetchone()
        bicos_feitos = db.execute(
            "SELECT * FROM bicos WHERE prestador_id = ? ORDER BY created_at DESC", (user["id"],)
        ).fetchall()
        rating_info = db.execute(
            "SELECT ROUND(AVG(rating), 1) AS media, COUNT(*) AS total FROM avaliacoes WHERE prestador_id = ?",
            (user["id"],),
        ).fetchone()
        avaliacoes = db.execute(
            """SELECT avaliacoes.*, bicos.title FROM avaliacoes JOIN bicos ON bicos.id = avaliacoes.bico_id
               WHERE avaliacoes.prestador_id = ? ORDER BY avaliacoes.created_at DESC""",
            (user["id"],),
        ).fetchall()
    db.close()
    return render_template(
        "perfil.html",
        user=user,
        proof=proof,
        bicos_feitos=bicos_feitos,
        rating_info=rating_info,
        avaliacoes=avaliacoes,
    )


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5001, use_reloader=False)
