import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "dobico.db"

CATEGORIAS = {
    "informal": ["Limpeza", "Jardinagem", "Pintura", "Mudança", "Montagem de móveis", "Cuidar de pet", "Outros"],
    "profissional": ["Eletricista", "Encanador", "Marceneiro", "Pedreiro", "Técnico em informática", "Outro profissional"],
}


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            is_prestador INTEGER NOT NULL DEFAULT 0,
            is_contratante INTEGER NOT NULL DEFAULT 0,
            is_professional INTEGER NOT NULL DEFAULT 0,
            bio TEXT,
            avatar_path TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            CHECK (is_prestador = 1 OR is_contratante = 1)
        );

        CREATE TABLE IF NOT EXISTS professional_proofs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            category TEXT NOT NULL,
            description TEXT,
            photo_path TEXT
        );

        CREATE TABLE IF NOT EXISTS bicos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            contratante_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            tier TEXT NOT NULL CHECK (tier IN ('informal', 'profissional')),
            category TEXT NOT NULL,
            location TEXT NOT NULL,
            price REAL NOT NULL,
            needs_materials INTEGER NOT NULL DEFAULT 0,
            materials_note TEXT,
            prazo TEXT,
            fotos TEXT,
            status TEXT NOT NULL DEFAULT 'aberto' CHECK (status IN ('aberto', 'em_andamento', 'concluido', 'pago')),
            prestador_id INTEGER REFERENCES users(id),
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS candidaturas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bico_id INTEGER NOT NULL REFERENCES bicos(id) ON DELETE CASCADE,
            prestador_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            status TEXT NOT NULL DEFAULT 'pendente' CHECK (status IN ('pendente', 'aceito', 'rejeitado')),
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (bico_id, prestador_id)
        );

        CREATE TABLE IF NOT EXISTS avaliacoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bico_id INTEGER NOT NULL REFERENCES bicos(id) ON DELETE CASCADE,
            autor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            alvo_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
            comment TEXT,
            foto_path TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (bico_id, autor_id)
        );

        CREATE TABLE IF NOT EXISTS mensagens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bico_id INTEGER NOT NULL REFERENCES bicos(id) ON DELETE CASCADE,
            candidato_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            text TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS notificacoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            text TEXT NOT NULL,
            link TEXT,
            read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        """
    )
    _add_column_if_missing(conn, "users", "bio", "TEXT")
    _add_column_if_missing(conn, "users", "avatar_path", "TEXT")
    _add_column_if_missing(conn, "bicos", "prazo", "TEXT")
    _add_column_if_missing(conn, "bicos", "fotos", "TEXT")
    _migrate_avaliacoes(conn)
    conn.commit()
    conn.close()


def _add_column_if_missing(conn, table, column, coldef):
    cols = [row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {coldef}")


def _migrate_avaliacoes(conn):
    cols = [row["name"] for row in conn.execute("PRAGMA table_info(avaliacoes)").fetchall()]
    if "autor_id" in cols:
        return

    conn.execute(
        """
        CREATE TABLE avaliacoes_novo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bico_id INTEGER NOT NULL REFERENCES bicos(id) ON DELETE CASCADE,
            autor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            alvo_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
            comment TEXT,
            foto_path TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (bico_id, autor_id)
        )
        """
    )
    conn.execute(
        """INSERT INTO avaliacoes_novo (id, bico_id, autor_id, alvo_id, rating, comment, created_at)
           SELECT id, bico_id, contratante_id, prestador_id, rating, comment, created_at FROM avaliacoes"""
    )
    conn.execute("DROP TABLE avaliacoes")
    conn.execute("ALTER TABLE avaliacoes_novo RENAME TO avaliacoes")


def notificar(db, user_id, text, link=None):
    db.execute(
        "INSERT INTO notificacoes (user_id, text, link) VALUES (?, ?, ?)",
        (user_id, text, link),
    )
