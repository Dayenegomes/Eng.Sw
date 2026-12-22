"""
Camada de Autenticação e Autorização por Papel (RNF-02 / P3 Seção 6 e 7 - ADR 0001).
Garante que 100% das operações restritas sem autenticação sejam bloqueadas
e que cada usuário acesse apenas as rotas permitidas ao seu papel.
"""

from functools import wraps
from flask import abort, flash, g, redirect, session, url_for
from werkzeug.security import check_password_hash
from app.db import get_db


def load_logged_in_user() -> None:
    """Carrega o usuário autenticado a partir da sessão para `g.user`."""
    user_id = session.get("user_id")
    if user_id is None:
        g.user = None
        return

    db = get_db()
    user = db.execute(
        "SELECT id, username, nome, papel, ativo FROM usuarios WHERE id = ?",
        (user_id,),
    ).fetchone()

    if user is None or not user["ativo"]:
        session.clear()
        g.user = None
    else:
        g.user = user


def authenticate_user(username: str, password: str):
    """Valida credenciais de acesso e retorna o registro do usuário ou None."""
    if not username or not password:
        return None
    db = get_db()
    user = db.execute(
        "SELECT * FROM usuarios WHERE username = ? AND ativo = 1",
        (username.strip(),),
    ).fetchone()
    if user is None or not user["senha_hash"]:
        return None
    if not check_password_hash(user["senha_hash"], password):
        return None
    return user


def login_required(view):
    """Bloqueia requisições sem usuário autenticado (RNF-02)."""
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            flash("Acesso restrito. Faça login com suas credenciais.", "warning")
            return redirect(url_for("main.login"))
        return view(**kwargs)
    return wrapped_view


def roles_required(*allowed_roles):
    """Restringe a operação aos papéis autorizados (RNF-02 / ADR 0001)."""
    def decorator(view):
        @wraps(view)
        def wrapped_view(**kwargs):
            if g.user is None:
                flash("Acesso restrito. Faça login com suas credenciais.", "warning")
                return redirect(url_for("main.login"))
            if g.user["papel"] not in allowed_roles:
                abort(403)
            return view(**kwargs)
        return wrapped_view
    return decorator
