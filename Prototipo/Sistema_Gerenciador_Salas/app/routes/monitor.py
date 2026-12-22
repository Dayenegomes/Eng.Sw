"""Rotas do Monitor: RF-05, RF-11, RF-12, RF-13, RF-14, RF-15, RF-16, RF-17."""

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from app.auth import roles_required
from app.db import get_db
from app.models import DIAS_SEMANA, PRIORIDADES_PROBLEMA, TIPOS_PROBLEMA
from app.services import GerenciadorSalas


bp = Blueprint("monitor", __name__, url_prefix="/monitor")


@bp.route("/setor", methods=("GET", "POST"))
@roles_required("monitor")
def setor():
    """RF-05 (status das salas), RF-13 (fechamento T-02), RF-17 (ocupação rápida)."""
    setor_atual = GerenciadorSalas.obter_setor_do_monitor(g.user["id"])
    turno_aberto = GerenciadorSalas.obter_turno_aberto(g.user["id"])

    if request.method == "POST":
        acao = request.form.get("acao")
        if acao == "abrir_sala":
            res = GerenciadorSalas.abrir_sala(g.user["id"], request.form.get("sala_id", type=int))
            flash(res.message, "success" if res.ok else "danger")
        elif acao == "fechar_sala":
            res = GerenciadorSalas.registrar_fechamento_sala(
                monitor_id=g.user["id"],
                sala_id=request.form.get("sala_id", type=int),
                professor_na_sala=request.form.get("professor_na_sala") == "sim",
                ar_ligado=request.form.get("ar_ligado") == "sim",
                datashow_ligado=request.form.get("datashow_ligado") == "sim",
                alunos_sem_professor=request.form.get("alunos_sem_professor") == "sim",
                observacao=request.form.get("observacao", ""),
            )
            flash(res.message, "success" if res.ok else "danger")
        return redirect(url_for("monitor.setor"))

    salas = (
        GerenciadorSalas.listar_salas_setor_com_status(setor_atual["id"])
        if setor_atual
        else []
    )
    return render_template(
        "monitor/setor.html",
        setor=setor_atual,
        turno_aberto=turno_aberto,
        salas=salas,
    )


@bp.route("/turno", methods=("GET", "POST"))
@roles_required("monitor")
def turno():
    """RF-11 (turno + T-01), RF-12 (kits), RF-14 (achados e perdidos) - SD-05."""
    setor_atual = GerenciadorSalas.obter_setor_do_monitor(g.user["id"])
    turno_aberto = GerenciadorSalas.obter_turno_aberto(g.user["id"])

    if request.method == "POST":
        acao = request.form.get("acao")
        if acao == "entrada_turno":
            contagem = request.form.get("contagem_entrada", type=int)
            res = GerenciadorSalas.registrar_entrada_turno(
                monitor_id=g.user["id"],
                chaves_recebidas=request.form.get("chaves_recebidas", ""),
                contagem_entrada=contagem if contagem is not None else -1,
                confirmar_divergencia=request.form.get("confirmar_divergencia") == "1",
            )
            flash(res.message, "success" if res.ok else "warning" if res.data.get("requer_confirmacao") else "danger")
        elif acao == "saida_turno":
            contagem = request.form.get("contagem_saida", type=int)
            res = GerenciadorSalas.registrar_saida_turno(
                monitor_id=g.user["id"],
                chaves_devolvidas=request.form.get("chaves_devolvidas", ""),
                contagem_saida=contagem if contagem is not None else -1,
                justificativa=request.form.get("justificativa_saida", ""),
            )
            flash(res.message, "success" if res.ok else "danger")
        elif acao == "emprestar_kit":
            res = GerenciadorSalas.registrar_emprestimo_kit(
                monitor_id=g.user["id"],
                professor=request.form.get("professor", ""),
                sala_id=request.form.get("sala_id", type=int),
                notas=request.form.get("notas", ""),
            )
            flash(res.message, "success" if res.ok else "danger")
        elif acao == "devolver_kit":
            res = GerenciadorSalas.registrar_devolucao_kit(
                monitor_id=g.user["id"],
                emprestimo_id=request.form.get("emprestimo_id", type=int),
            )
            flash(res.message, "success" if res.ok else "danger")
        elif acao == "achado_perdido":
            res = GerenciadorSalas.registrar_achado_perdido(
                monitor_id=g.user["id"],
                sala_id=request.form.get("sala_id", type=int),
                descricao=request.form.get("descricao", ""),
                objeto_valor=request.form.get("objeto_valor") == "sim",
            )
            flash(res.message, "success" if res.ok else "danger")
        return redirect(url_for("monitor.turno"))

    db = get_db()
    salas = (
        db.execute(
            "SELECT * FROM salas WHERE setor_id = ? ORDER BY identificador",
            (setor_atual["id"],),
        ).fetchall()
        if setor_atual
        else []
    )
    emprestimos = []
    achados = []
    kits_em_aberto = 0
    if turno_aberto:
        emprestimos = db.execute(
            """
            SELECT e.*, s.identificador AS sala_identificador
            FROM emprestimos_kits e JOIN salas s ON s.id = e.sala_id
            WHERE e.turno_id = ? AND e.arquivado = 0
            ORDER BY e.estado ASC, e.id DESC
            """,
            (turno_aberto["id"],),
        ).fetchall()
        kits_em_aberto = sum(1 for e in emprestimos if e["estado"] == "emprestado")
        achados = db.execute(
            """
            SELECT a.*, s.identificador AS sala_identificador
            FROM achados_perdidos a JOIN salas s ON s.id = a.sala_id
            WHERE a.turno_id = ? AND a.arquivado = 0
            ORDER BY a.id DESC
            """,
            (turno_aberto["id"],),
        ).fetchall()

    ultimo_turno = (
        db.execute(
            """
            SELECT * FROM turnos
            WHERE setor_id = ? AND status IN ('encerrado', 'pendente') AND contagem_saida IS NOT NULL
            ORDER BY id DESC LIMIT 1
            """,
            (setor_atual["id"],),
        ).fetchone()
        if setor_atual
        else None
    )

    return render_template(
        "monitor/turno.html",
        setor=setor_atual,
        turno_aberto=turno_aberto,
        ultimo_turno=ultimo_turno,
        salas=salas,
        emprestimos=emprestimos,
        kits_em_aberto=kits_em_aberto,
        achados=achados,
    )


@bp.route("/ocupacoes", methods=("GET", "POST"))
@roles_required("monitor")
def ocupacoes():
    """RF-17 / SD-01 / Máquina de Estados de Ocupacao (P3 Seção 5)."""
    setor_atual = GerenciadorSalas.obter_setor_do_monitor(g.user["id"])
    turno_aberto = GerenciadorSalas.obter_turno_aberto(g.user["id"])

    if request.method == "POST":
        acao = request.form.get("acao")
        if acao == "solicitar":
            res, oc_id = GerenciadorSalas.solicitar_ocupacao(
                monitor_id=g.user["id"],
                sala_id=request.form.get("sala_id", type=int),
                professor=request.form.get("professor", ""),
                horario_inicio=request.form.get("horario_inicio", ""),
                horario_fim=request.form.get("horario_fim", ""),
                dia_semana=request.form.get("dia_semana", ""),
            )
            if res.ok and request.form.get("modo") == "imediato" and oc_id:
                res = GerenciadorSalas.confirmar_ocupacao(
                    oc_id,
                    g.user["id"],
                    simular_falha_gravacao=request.form.get("simular_falha") == "1",
                    dia_semana=request.form.get("dia_semana") or None,
                )
            flash(res.message, "success" if res.ok else "danger")
        elif acao == "confirmar":
            res = GerenciadorSalas.confirmar_ocupacao(
                ocupacao_id=request.form.get("ocupacao_id", type=int),
                monitor_id=g.user["id"],
                simular_falha_gravacao=request.form.get("simular_falha") == "1",
            )
            flash(res.message, "success" if res.ok else "danger")
        elif acao == "cancelar":
            res = GerenciadorSalas.cancelar_ocupacao(
                ocupacao_id=request.form.get("ocupacao_id", type=int),
                monitor_id=g.user["id"],
            )
            flash(res.message, "info" if res.ok else "danger")
        elif acao == "nova_tentativa":
            res = GerenciadorSalas.nova_tentativa_ocupacao(
                ocupacao_id=request.form.get("ocupacao_id", type=int),
                monitor_id=g.user["id"],
            )
            flash(res.message, "info" if res.ok else "danger")
        elif acao == "encerrar":
            res = GerenciadorSalas.encerrar_ocupacao(
                ocupacao_id=request.form.get("ocupacao_id", type=int),
                monitor_id=g.user["id"],
            )
            flash(res.message, "success" if res.ok else "danger")
        return redirect(url_for("monitor.ocupacoes"))

    db = get_db()
    salas = (
        db.execute(
            "SELECT * FROM salas WHERE setor_id = ? ORDER BY identificador",
            (setor_atual["id"],),
        ).fetchall()
        if setor_atual
        else []
    )
    lista_ocupacoes = db.execute(
        """
        SELECT o.*, s.identificador AS sala_identificador
        FROM ocupacoes o
        JOIN salas s ON s.id = o.sala_id
        WHERE o.monitor_id = ?
        ORDER BY o.id DESC LIMIT 25
        """,
        (g.user["id"],),
    ).fetchall()

    return render_template(
        "monitor/ocupacoes.html",
        setor=setor_atual,
        turno_aberto=turno_aberto,
        salas=salas,
        ocupacoes=lista_ocupacoes,
        dias_semana=DIAS_SEMANA,
    )


@bp.route("/problemas", methods=("GET", "POST"))
@roles_required("monitor")
def problemas():
    """RF-15 / SD-02 / HU-20: Relatar problemas técnicos e acessar conversa (RF-16)."""
    setor_atual = GerenciadorSalas.obter_setor_do_monitor(g.user["id"])
    turno_aberto = GerenciadorSalas.obter_turno_aberto(g.user["id"])

    if request.method == "POST":
        res = GerenciadorSalas.registrar_relato_problema(
            monitor_id=g.user["id"],
            sala_id=request.form.get("sala_id", type=int),
            tipo=request.form.get("tipo", ""),
            descricao=request.form.get("descricao", ""),
            prioridade=request.form.get("prioridade", "media"),
            marcar_sala_com_problema=request.form.get("marcar_sala") == "1",
        )
        flash(res.message, "success" if res.ok else "danger")
        return redirect(url_for("monitor.problemas"))

    db = get_db()
    salas = (
        db.execute(
            "SELECT * FROM salas WHERE setor_id = ? ORDER BY identificador",
            (setor_atual["id"],),
        ).fetchall()
        if setor_atual
        else []
    )
    relatos = db.execute(
        """
        SELECT r.*, s.identificador AS sala_identificador,
               (SELECT COUNT(*) FROM mensagens_relato m WHERE m.relato_id = r.id) AS qtd_mensagens
        FROM relatos_problemas r
        JOIN salas s ON s.id = r.sala_id
        WHERE r.monitor_id = ?
        ORDER BY r.id DESC
        """,
        (g.user["id"],),
    ).fetchall()

    return render_template(
        "monitor/problemas.html",
        setor=setor_atual,
        turno_aberto=turno_aberto,
        salas=salas,
        relatos=relatos,
        tipos_problema=TIPOS_PROBLEMA,
        prioridades=PRIORIDADES_PROBLEMA,
    )


@bp.route("/historico")
@roles_required("monitor")
def historico():
    """Histórico de turnos e registros arquivados do monitor (RF-19 / RNF-01)."""
    db = get_db()
    turnos = db.execute(
        """
        SELECT t.*, st.identificador AS setor_identificador
        FROM turnos t JOIN setores st ON st.id = t.setor_id
        WHERE t.monitor_id = ?
        ORDER BY t.id DESC LIMIT 30
        """,
        (g.user["id"],),
    ).fetchall()
    relatos = db.execute(
        """
        SELECT r.*, s.identificador AS sala_identificador
        FROM relatos_problemas r JOIN salas s ON s.id = r.sala_id
        WHERE r.monitor_id = ?
        ORDER BY r.id DESC LIMIT 30
        """,
        (g.user["id"],),
    ).fetchall()
    return render_template("monitor/historico.html", turnos=turnos, relatos=relatos)
