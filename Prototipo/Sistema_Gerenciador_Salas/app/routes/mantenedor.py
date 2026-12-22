"""Rotas do Mantenedor: RF-02, RF-06 e RF-10."""

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from app.auth import roles_required
from app.db import get_db
from app.services import GerenciadorSalas


bp = Blueprint("mantenedor", __name__, url_prefix="/mantenedor")


@bp.route("/", methods=("GET", "POST"))
@roles_required("mantenedor")
def painel():
    if request.method == "POST":
        acao = request.form.get("acao")
        if acao in ("credencial_coordenador", "credencial_professor"):
            papel = "coordenador" if acao == "credencial_coordenador" else "professor"
            res = GerenciadorSalas.atribuir_credencial(
                username=request.form.get("username", ""),
                nome=request.form.get("nome", ""),
                senha=request.form.get("senha", ""),
                papel=papel,
            )
            flash(res.message, "success" if res.ok else "danger")
        elif acao == "qtd_monitores":
            try:
                qtd = int(request.form.get("qtd_monitores", "-1"))
            except ValueError:
                qtd = -1
            res = GerenciadorSalas.definir_qtd_monitores_semestre(
                semestre=request.form.get("semestre", ""),
                qtd_monitores=qtd,
                mantenedor_id=g.user["id"],
            )
            flash(res.message, "success" if res.ok else "danger")
        return redirect(url_for("mantenedor.painel"))

    db = get_db()
    usuarios = db.execute(
        "SELECT id, username, nome, papel, ativo, criado_em FROM usuarios WHERE papel IN ('coordenador', 'professor') ORDER BY papel, nome"
    ).fetchall()
    configs = db.execute(
        """
        SELECT c.*, u.nome AS atualizado_por_nome
        FROM config_semestre c
        LEFT JOIN usuarios u ON u.id = c.atualizado_por
        ORDER BY c.semestre DESC
        """
    ).fetchall()
    total_monitores_ativos = db.execute(
        "SELECT COUNT(*) FROM usuarios WHERE papel = 'monitor' AND ativo = 1"
    ).fetchone()[0]

    return render_template(
        "mantenedor/painel.html",
        usuarios=usuarios,
        configs=configs,
        total_monitores_ativos=total_monitores_ativos,
    )
