"""Rotas do Coordenador: RF-01, RF-03, RF-07, RF-08, RF-09, RF-16, RF-18, RF-19, RF-20."""

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from app.auth import roles_required
from app.db import get_db
from app.models import DIAS_SEMANA, ESTADOS_RELATO, STATUS_SALA
from app.services import GerenciadorSalas


bp = Blueprint("coordenador", __name__, url_prefix="/coordenador")


@bp.route("/cronograma", methods=("GET", "POST"))
@roles_required("coordenador")
def cronograma():
    """RF-01 / UC-01 / SD-03: Alocar disciplinas em sala no cronograma semestral."""
    if request.method == "POST":
        sala_id = request.form.get("sala_id", type=int)
        res = GerenciadorSalas.registrar_alocacao(
            semestre=request.form.get("semestre", ""),
            disciplina=request.form.get("disciplina", ""),
            professor_nome=request.form.get("professor_nome", ""),
            sala_id=sala_id,
            dia_semana=request.form.get("dia_semana", ""),
            hora_inicio=request.form.get("hora_inicio", ""),
            hora_fim=request.form.get("hora_fim", ""),
            coordenador_id=g.user["id"],
        )
        flash(res.message, "success" if res.ok else "danger")
        return redirect(url_for("coordenador.cronograma"))

    db = get_db()
    salas = db.execute(
        """
        SELECT s.*, st.identificador AS setor_identificador
        FROM salas s JOIN setores st ON st.id = s.setor_id
        ORDER BY s.identificador
        """
    ).fetchall()
    alocacoes = GerenciadorSalas.consultar_cronograma()
    return render_template(
        "coordenador/cronograma.html",
        salas=salas,
        alocacoes=alocacoes,
        dias_semana=DIAS_SEMANA,
    )


@bp.route("/salas-setores", methods=("GET", "POST"))
@roles_required("coordenador")
def salas_setores():
    """RF-03: Cadastrar e editar setores e salas."""
    if request.method == "POST":
        acao = request.form.get("acao")
        if acao == "salvar_setor":
            qtd_kits = request.form.get("qtd_kits", type=int)
            res = GerenciadorSalas.salvar_setor(
                identificador=request.form.get("identificador", ""),
                blocos=request.form.get("blocos", ""),
                qtd_kits=qtd_kits if qtd_kits is not None else -1,
            )
            flash(res.message, "success" if res.ok else "danger")
        elif acao == "salvar_sala":
            res = GerenciadorSalas.salvar_sala(
                identificador=request.form.get("identificador", ""),
                localizacao=request.form.get("localizacao", ""),
                setor_id=request.form.get("setor_id", type=int),
                status=request.form.get("status", "livre"),
            )
            flash(res.message, "success" if res.ok else "danger")
        return redirect(url_for("coordenador.salas_setores"))

    db = get_db()
    setores = db.execute(
        """
        SELECT st.*, u.nome AS monitor_nome,
               (SELECT COUNT(*) FROM salas s WHERE s.setor_id = st.id) AS total_salas
        FROM setores st
        LEFT JOIN usuarios u ON u.id = st.monitor_id
        ORDER BY st.identificador
        """
    ).fetchall()
    salas = db.execute(
        """
        SELECT s.*, st.identificador AS setor_identificador
        FROM salas s JOIN setores st ON st.id = s.setor_id
        ORDER BY st.identificador, s.identificador
        """
    ).fetchall()
    return render_template(
        "coordenador/salas_setores.html",
        setores=setores,
        salas=salas,
        status_sala=STATUS_SALA,
    )


@bp.route("/monitores", methods=("GET", "POST"))
@roles_required("coordenador")
def monitores():
    """RF-07 (criar monitor), RF-18 (retirar acesso), RF-20 (trocar de bloco/setor)."""
    if request.method == "POST":
        acao = request.form.get("acao")
        if acao == "criar_monitor":
            res = GerenciadorSalas.atribuir_credencial(
                username=request.form.get("username", ""),
                nome=request.form.get("nome", ""),
                senha=request.form.get("senha", ""),
                papel="monitor",
            )
            flash(res.message, "success" if res.ok else "danger")
        elif acao == "retirar_acesso":
            monitor_id = request.form.get("monitor_id", type=int)
            res = GerenciadorSalas.retirar_acesso_monitor(monitor_id)
            flash(res.message, "success" if res.ok else "danger")
        elif acao == "trocar_setor":
            res = GerenciadorSalas.trocar_monitor_setor(
                monitor_id=request.form.get("monitor_id", type=int),
                setor_destino_id=request.form.get("setor_id", type=int),
                data_inicio=request.form.get("data_inicio", ""),
                coordenador_id=g.user["id"],
            )
            flash(res.message, "success" if res.ok else "danger")
        return redirect(url_for("coordenador.monitores"))

    db = get_db()
    lista_monitores = db.execute(
        """
        SELECT u.*, st.identificador AS setor_atual, st.id AS setor_id
        FROM usuarios u
        LEFT JOIN setores st ON st.monitor_id = u.id
        WHERE u.papel = 'monitor'
        ORDER BY u.ativo DESC, u.nome
        """
    ).fetchall()
    setores = db.execute("SELECT * FROM setores ORDER BY identificador").fetchall()
    rotatividade = db.execute(
        """
        SELECT r.*, u.nome AS monitor_nome, st.identificador AS setor_identificador
        FROM rotatividade_monitores r
        JOIN usuarios u ON u.id = r.monitor_id
        JOIN setores st ON st.id = r.setor_id
        ORDER BY r.id DESC LIMIT 20
        """
    ).fetchall()
    return render_template(
        "coordenador/monitores.html",
        monitores=lista_monitores,
        setores=setores,
        rotatividade=rotatividade,
    )


@bp.route("/problemas", methods=("GET", "POST"))
@roles_required("coordenador")
def problemas():
    """RF-08 (espaços com problemas técnicos) e RF-09 (histórico filtrável)."""
    if request.method == "POST":
        acao = request.form.get("acao")
        if acao == "arquivar_dia":
            res = GerenciadorSalas.arquivar_relatorios_do_dia()
            flash(res.message, "success" if res.ok else "danger")
        elif acao == "devolver_achado":
            res = GerenciadorSalas.marcar_achado_devolvido(request.form.get("achado_id", type=int))
            flash(res.message, "success" if res.ok else "danger")
        return redirect(url_for("coordenador.problemas"))

    estado_filtro = request.args.get("estado", "")
    setor_filtro = request.args.get("setor_id", type=int)

    db = get_db()
    query = """
        SELECT r.*, s.identificador AS sala_identificador, st.identificador AS setor_identificador,
               u.nome AS monitor_nome,
               (SELECT COUNT(*) FROM mensagens_relato m WHERE m.relato_id = r.id) AS qtd_mensagens
        FROM relatos_problemas r
        JOIN salas s ON s.id = r.sala_id
        JOIN setores st ON st.id = s.setor_id
        JOIN usuarios u ON u.id = r.monitor_id
        WHERE 1 = 1
    """
    params = []
    if estado_filtro:
        query += " AND r.estado = ?"
        params.append(estado_filtro)
    if setor_filtro:
        query += " AND st.id = ?"
        params.append(setor_filtro)
    query += " ORDER BY CASE r.estado WHEN 'aberto' THEN 1 WHEN 'encaminhado' THEN 2 ELSE 3 END, r.id DESC"
    relatos = db.execute(query, params).fetchall()

    setores = db.execute("SELECT * FROM setores ORDER BY identificador").fetchall()
    turnos = db.execute(
        """
        SELECT t.*, u.nome AS monitor_nome, st.identificador AS setor_identificador,
               (SELECT COUNT(*) FROM emprestimos_kits e WHERE e.turno_id = t.id AND e.estado = 'emprestado') AS kits_abertos
        FROM turnos t
        JOIN usuarios u ON u.id = t.monitor_id
        JOIN setores st ON st.id = t.setor_id
        ORDER BY t.id DESC LIMIT 30
        """
    ).fetchall()
    achados = db.execute(
        """
        SELECT a.*, s.identificador AS sala_identificador, u.nome AS monitor_nome
        FROM achados_perdidos a
        JOIN salas s ON s.id = a.sala_id
        JOIN usuarios u ON u.id = a.monitor_id
        ORDER BY a.id DESC LIMIT 30
        """
    ).fetchall()

    return render_template(
        "coordenador/problemas.html",
        relatos=relatos,
        setores=setores,
        turnos=turnos,
        achados=achados,
        estados_relato=ESTADOS_RELATO,
        estado_filtro=estado_filtro,
        setor_filtro=setor_filtro,
    )
