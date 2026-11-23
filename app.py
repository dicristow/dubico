import os
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from database import get_db, init_db, CATEGORIAS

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
    return {"current_user": current_user()}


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
        tier = request.form["tier"]
        category = request.form["category"]
        location = request.form["location"].strip()
        price = request.form["price"]
        needs_materials = 1 if request.form.get("needs_materials") == "on" else 0
        materials_note = request.form.get("materials_note", "").strip()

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
            """SELECT candidaturas.*, users.name, users.is_professional
               FROM candidaturas JOIN users ON users.id = candidaturas.prestador_id
               WHERE bico_id = ? ORDER BY candidaturas.created_at ASC""",
            (bico["id"],),
        ).fetchall()
        candidaturas_por_bico[bico["id"]] = candidatos
    db.close()

    return render_template("meus_bicos.html", bicos=bicos, candidaturas_por_bico=candidaturas_por_bico)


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
    db.commit()
    db.close()
    flash("Prestador aceito! O bico agora está em andamento.")
    return redirect(url_for("meus_bicos"))


@app.route("/bicos/<int:bico_id>/concluir", methods=["POST"])
@login_required
@role_required("contratante")
def concluir_bico(bico_id):
    db = get_db()
    db.execute(
        "UPDATE bicos SET status = 'concluido' WHERE id = ? AND contratante_id = ? AND status = 'em_andamento'",
        (bico_id, session["user_id"]),
    )
    db.commit()
    db.close()
    flash("Bico marcado como concluído. Agora você pode pagar.")
    return redirect(url_for("meus_bicos"))


@app.route("/bicos/<int:bico_id>/pagar", methods=["POST"])
@login_required
@role_required("contratante")
def pagar_bico(bico_id):
    db = get_db()
    db.execute(
        "UPDATE bicos SET status = 'pago' WHERE id = ? AND contratante_id = ? AND status = 'concluido'",
        (bico_id, session["user_id"]),
    )
    db.commit()
    db.close()
    flash("Pagamento simulado realizado com sucesso!")
    return redirect(url_for("meus_bicos"))


@app.route("/perfil")
@login_required
def perfil():
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    proof = None
    bicos_feitos = []
    if user["role"] == "prestador":
        if user["is_professional"]:
            proof = db.execute("SELECT * FROM professional_proofs WHERE user_id = ?", (user["id"],)).fetchone()
        bicos_feitos = db.execute(
            "SELECT * FROM bicos WHERE prestador_id = ? ORDER BY created_at DESC", (user["id"],)
        ).fetchall()
    db.close()
    return render_template("perfil.html", user=user, proof=proof, bicos_feitos=bicos_feitos)


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5001)
