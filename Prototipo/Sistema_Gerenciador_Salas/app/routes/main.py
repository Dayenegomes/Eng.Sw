"""Rotas principais: Login, Logout, Dashboard por papel e detalhe compartilhado de relato (RF-16)."""

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from app.auth import authenticate_user, login_required, roles_required
from app.db import get_db
from app.models import ESTADOS_RELATO
from app.services import GerenciadorSalas


bp = Blueprint("main", __name__)


@bp.route("/")
def index():
    if g.user is None:
        return redirect(url_for("main.login"))
    return redirect(url_for("main.dashboard"))


@bp.route("/login", methods=("GET", "POST"))
def login():
    if g.user is not None:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        user = authenticate_user(username, password)
        if user is None:
            flash("Credenciais inválidas ou usuário inativo.", "danger")
        else:
            session.clear()
            session["user_id"] = user["id"]
            flash(f"Bem-vindo(a), {user['nome']}!", "success")
            return redirect(url_for("main.dashboard"))

    return render_template("login.html")


@bp.route("/logout", methods=("POST",))
def logout():
    session.clear()
    flash("Sessão encerrada com segurança.", "info")
    return redirect(url_for("main.login"))


@bp.route("/dashboard")
@login_required
def dashboard():
    papel = g.user["papel"]
    if papel == "mantenedor":
        return redirect(url_for("mantenedor.painel"))
    if papel == "coordenador":
        return redirect(url_for("coordenador.cronograma"))
    if papel == "monitor":
        return redirect(url_for("monitor.setor"))
    if papel == "professor":
        return redirect(url_for("professor.cronograma"))
    return redirect(url_for("main.login"))


@bp.route("/relatos/<int:relato_id>", methods=("GET", "POST"))
@roles_required("coordenador", "monitor")
def relato_detalhe(relato_id: int):
    """Tela de comunicação de relatório (RF-16 / SD-02)."""
    db = get_db()
    relato = db.execute(
        """
        SELECT r.*, s.identificador AS sala_identificador, st.identificador AS setor_identificador,
               u.nome AS monitor_nome, u.username AS monitor_username
        FROM relatos_problemas r
        JOIN salas s ON s.id = r.sala_id
        JOIN setores st ON st.id = s.setor_id
        JOIN usuarios u ON u.id = r.monitor_id
        WHERE r.id = ?
        """,
        (relato_id,),
    ).fetchone()

    if not relato:
        flash("Relatório inexistente.", "danger")
        return redirect(url_for("main.dashboard"))

    if g.user["papel"] == "monitor" and relato["monitor_id"] != g.user["id"]:
        flash("Você só pode visualizar a conversa dos seus próprios relatos.", "danger")
        return redirect(url_for("monitor.problemas"))

    if request.method == "POST":
        acao = request.form.get("acao")
        if acao == "mensagem":
            res = GerenciadorSalas.adicionar_mensagem_relato(
                relato_id, g.user["id"], g.user["papel"], request.form.get("texto", "")
            )
            flash(res.message, "success" if res.ok else "danger")
        elif acao == "atualizar_estado" and g.user["papel"] == "coordenador":
            novo_estado = request.form.get("estado") or None
            encerrar = request.form.get("encerrar_conversa") == "1"
            res = GerenciadorSalas.atualizar_estado_relato(relato_id, novo_estado, encerrar)
            flash(res.message, "success" if res.ok else "danger")
        return redirect(url_for("main.relato_detalhe", relato_id=relato_id))

    mensagens = db.execute(
        """
        SELECT m.*, u.nome AS autor_nome
        FROM mensagens_relato m
        JOIN usuarios u ON u.id = m.autor_id
        WHERE m.relato_id = ?
        ORDER BY m.id ASC
        """,
        (relato_id,),
    ).fetchall()

    return render_template(
        "relato_detalhe.html",
        relato=relato,
        mensagens=mensagens,
        estados_relato=ESTADOS_RELATO,
    )
