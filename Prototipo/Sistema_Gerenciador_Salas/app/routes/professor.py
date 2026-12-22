"""Rotas do Professor: RF-04 / UC-02 / SD-04 / RNF-04 (consulta rápida do cronograma)."""

from flask import Blueprint, render_template, request

from app.auth import roles_required
from app.db import get_db
from app.models import DIAS_SEMANA
from app.services import GerenciadorSalas


bp = Blueprint("professor", __name__, url_prefix="/professor")


@bp.route("/cronograma")
@roles_required("professor")
def cronograma():
    """RF-04: Consulta filtrável do cronograma de salas em poucos passos (RNF-04)."""
    semestre = request.args.get("semestre", "")
    disciplina = request.args.get("disciplina", "")
    sala_id = request.args.get("sala_id", type=int)
    dia_semana = request.args.get("dia_semana", "")
    periodo = request.args.get("periodo", "")

    alocacoes = GerenciadorSalas.consultar_cronograma(
        semestre=semestre,
        disciplina=disciplina,
        sala_id=sala_id,
        dia_semana=dia_semana,
        periodo=periodo,
    )

    db = get_db()
    salas = db.execute("SELECT id, identificador FROM salas ORDER BY identificador").fetchall()
    semestres = db.execute("SELECT DISTINCT semestre FROM cronograma ORDER BY semestre DESC").fetchall()

    return render_template(
        "professor/cronograma.html",
        alocacoes=alocacoes,
        salas=salas,
        semestres=[s["semestre"] for s in semestres],
        dias_semana=DIAS_SEMANA,
        filtros={
            "semestre": semestre,
            "disciplina": disciplina,
            "sala_id": sala_id,
            "dia_semana": dia_semana,
            "periodo": periodo,
        },
    )
