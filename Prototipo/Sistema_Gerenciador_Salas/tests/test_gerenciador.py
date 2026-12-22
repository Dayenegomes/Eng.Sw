"""
Testes automatizados do protótipo Sistema Gerenciador de Salas.
Verificam os requisitos do P2 (RFs, RNFs, Tabelas T-01/T-02, HUs) e modelos do P3.
"""

import pytest

from app import create_app
from app.db import get_db
from app.services import GerenciadorSalas


@pytest.fixture
def app(tmp_path):
    db_file = tmp_path / "test_salas.db"
    application = create_app({"TESTING": True, "DATABASE": str(db_file)})
    return application


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, username, password="1234"):
    return client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=True,
    )


def test_rnf02_bloqueio_sem_autenticacao_e_por_papel(client):
    """RNF-02: 100% das rotas restritas bloqueiam acesso anônimo e papéis não autorizados."""
    rotas_restritas = [
        "/dashboard",
        "/mantenedor/",
        "/coordenador/cronograma",
        "/coordenador/salas-setores",
        "/coordenador/monitores",
        "/coordenador/problemas",
        "/monitor/setor",
        "/monitor/turno",
        "/monitor/ocupacoes",
        "/monitor/problemas",
        "/professor/cronograma",
    ]
    for rota in rotas_restritas:
        resp = client.get(rota, follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    # Professor não acessa rotas do coordenador nem do monitor
    login(client, "prof.carlos")
    assert client.get("/professor/cronograma").status_code == 200
    assert client.get("/coordenador/cronograma").status_code == 403
    assert client.get("/monitor/setor").status_code == 403
    assert client.get("/mantenedor/").status_code == 403


def test_hu01_alocacao_cronograma_conflito_e_fim_exclusivo(app):
    """HU-01 (CA1, CA2, CA3) / RF-01 / SD-03: intervalo [inicio, fim) com fim exclusivo."""
    with app.app_context():
        db = get_db()
        ap03 = db.execute("SELECT id FROM salas WHERE identificador = 'AP-03'").fetchone()["id"]
        coord = db.execute("SELECT id FROM usuarios WHERE username = 'coord.victor'").fetchone()["id"]

        # CA2: AP-03 já tem Física I na Quarta 08:00-10:00 -> deve recusar conflito
        res_conflito = GerenciadorSalas.registrar_alocacao(
            "2026.4", "Cálculo I", "Prof. João", ap03, "Quarta", "08:00", "10:00", coord
        )
        assert not res_conflito.ok
        assert "Física I" in res_conflito.message

        # CA3 / CA1: Quarta 10:00-12:00 (fim exclusivo às 10:00) -> deve aceitar
        res_ok = GerenciadorSalas.registrar_alocacao(
            "2026.4", "Cálculo I", "Prof. João", ap03, "Quarta", "10:00", "12:00", coord
        )
        assert res_ok.ok


def test_maquina_estados_ocupacao_e_rf17(app):
    """P3 Seção 5 (Figura 6) + RF-17 + HU-05/CA1-CA3."""
    with app.app_context():
        db = get_db()
        mon = db.execute("SELECT id FROM usuarios WHERE username = 'monitor.ana'").fetchone()["id"]
        ap03 = db.execute("SELECT id FROM salas WHERE identificador = 'AP-03'").fetchone()["id"]
        ap05 = db.execute("SELECT id FROM salas WHERE identificador = 'AP-05'").fetchone()["id"]

        assert GerenciadorSalas.registrar_entrada_turno(mon, "Chaves Setor 01", 10).ok

        # 1. Falha de gravação -> Nova tentativa -> Confirmar em AP-05 (livre 14:00-16:00)
        res_sol, oc_id = GerenciadorSalas.solicitar_ocupacao(
            mon, ap05, "Prof. X", "14:00", "16:00", "Quarta"
        )
        assert res_sol.ok
        res_falha = GerenciadorSalas.confirmar_ocupacao(oc_id, mon, simular_falha_gravacao=True)
        assert not res_falha.ok
        assert db.execute("SELECT estado FROM ocupacoes WHERE id = ?", (oc_id,)).fetchone()["estado"] == "FalhaNoRegistro"

        assert GerenciadorSalas.nova_tentativa_ocupacao(oc_id, mon).ok
        assert GerenciadorSalas.confirmar_ocupacao(oc_id, mon, dia_semana="Quarta").ok
        assert db.execute("SELECT estado FROM ocupacoes WHERE id = ?", (oc_id,)).fetchone()["estado"] == "RegistradaOcupada"
        assert db.execute("SELECT status FROM salas WHERE id = ?", (ap05,)).fetchone()["status"] == "ocupada"

        # Encerrar ocupação -> volta sala para livre
        assert GerenciadorSalas.encerrar_ocupacao(oc_id, mon).ok
        assert db.execute("SELECT status FROM salas WHERE id = ?", (ap05,)).fetchone()["status"] == "livre"

        # 2. Cancelamento antes da confirmação (EmAnalise -> Cancelada)
        _, oc_cancel = GerenciadorSalas.solicitar_ocupacao(mon, ap05, "Prof. Y", "16:00", "18:00", "Quarta")
        assert GerenciadorSalas.cancelar_ocupacao(oc_cancel, mon).ok
        assert db.execute("SELECT estado FROM ocupacoes WHERE id = ?", (oc_cancel,)).fetchone()["estado"] == "Cancelada"

        # 3. Conflito com cronograma (AP-03 Quarta 08:00-10:00) -> Recusada
        _, oc_conf = GerenciadorSalas.solicitar_ocupacao(mon, ap03, "Prof. Z", "08:30", "09:30", "Quarta")
        res_rec = GerenciadorSalas.confirmar_ocupacao(oc_conf, mon, dia_semana="Quarta")
        assert not res_rec.ok
        assert db.execute("SELECT estado FROM ocupacoes WHERE id = ?", (oc_conf,)).fetchone()["estado"] == "Recusada"


def test_hu21_emprestimo_kits_limite_bloco(app):
    """HU-21 (CA1, CA2, CA3) / RF-12: limite máximo de kits do setor (10 kits)."""
    with app.app_context():
        db = get_db()
        mon = db.execute("SELECT id FROM usuarios WHERE username = 'monitor.ana'").fetchone()["id"]
        ap03 = db.execute("SELECT id FROM salas WHERE identificador = 'AP-03'").fetchone()["id"]
        assert GerenciadorSalas.registrar_entrada_turno(mon, "Chaves Setor 01", 10).ok

        for i in range(10):
            res = GerenciadorSalas.registrar_emprestimo_kit(mon, f"Prof. {i}", ap03)
            assert res.ok

        # 11º empréstimo deve ser recusado
        res_11 = GerenciadorSalas.registrar_emprestimo_kit(mon, "Prof. 11", ap03)
        assert not res_11.ok
        assert "Não há kit livre" in res_11.message

        # Devolvendo um kit libera nova vaga
        emp_id = db.execute("SELECT id FROM emprestimos_kits LIMIT 1").fetchone()["id"]
        assert GerenciadorSalas.registrar_devolucao_kit(mon, emp_id).ok
        assert GerenciadorSalas.registrar_emprestimo_kit(mon, "Prof. 11", ap03).ok


def test_t02_fechamento_sala_e_t01_saida_turno(app):
    """Tabelas de Decisão T-01 (RF-11) e T-02 (RF-13)."""
    with app.app_context():
        db = get_db()
        mon = db.execute("SELECT id FROM usuarios WHERE username = 'monitor.ana'").fetchone()["id"]
        setor = GerenciadorSalas.obter_setor_do_monitor(mon)
        salas = db.execute("SELECT id FROM salas WHERE setor_id = ?", (setor["id"],)).fetchall()
        ap03 = salas[2]["id"]

        assert GerenciadorSalas.registrar_entrada_turno(mon, "Molho 01", 10).ok

        # T-02: Professor na sala -> recusa
        res_prof = GerenciadorSalas.registrar_fechamento_sala(mon, ap03, True, False, False)
        assert not res_prof.ok

        # T-02: Ar ou Datashow ligado -> recusa
        res_equip = GerenciadorSalas.registrar_fechamento_sala(mon, ap03, False, True, False)
        assert not res_equip.ok

        # T-01: Enquanto houver salas abertas, não encerra turno
        res_saida_abertas = GerenciadorSalas.registrar_saida_turno(mon, "Molho 01", 10)
        assert not res_saida_abertas.ok
        assert "salas abertas" in res_saida_abertas.message

        # Fecha todas as salas do setor conforme T-02
        for s in salas:
            assert GerenciadorSalas.registrar_fechamento_sala(mon, s["id"], False, False, False).ok

        # T-01: Kit faltante (esperado 10, informado 9) sem justificativa -> recusa
        res_sem_just = GerenciadorSalas.registrar_saida_turno(mon, "Molho 01", 9, "")
        assert not res_sem_just.ok

        # Com justificativa -> encerra
        res_com_just = GerenciadorSalas.registrar_saida_turno(
            mon, "Molho 01", 9, "Professor esqueceu de devolver 1 kit na AP-03"
        )
        assert res_com_just.ok


def test_hu20_relato_setor_comunicacao_e_rnf01(app):
    """HU-20 (CA1, CA2) + RF-15 + RF-16 + RNF-01 + RF-19."""
    with app.app_context():
        db = get_db()
        mon = db.execute("SELECT id FROM usuarios WHERE username = 'monitor.ana'").fetchone()["id"]
        coord = db.execute("SELECT id FROM usuarios WHERE username = 'coord.victor'").fetchone()["id"]
        ap03 = db.execute("SELECT id FROM salas WHERE identificador = 'AP-03'").fetchone()["id"]
        ap20 = db.execute("SELECT id FROM salas WHERE identificador = 'AP-20'").fetchone()["id"]

        assert GerenciadorSalas.registrar_entrada_turno(mon, "Molho 01", 10).ok

        # HU-20 CA2: sala AP-20 pertence ao Setor 02 -> recusado
        res_outro = GerenciadorSalas.registrar_relato_problema(
            mon, ap20, "Datashow", "Não liga"
        )
        assert not res_outro.ok

        # HU-20 CA1: sala AP-03 pertence ao Setor 01 -> aceito e gera pendência RNF-01
        res_ok = GerenciadorSalas.registrar_relato_problema(
            mon, ap03, "Ar-condicionado", "Ar-condicionado vazando", "alta", True
        )
        assert res_ok.ok
        relato_id = res_ok.data["relato_id"]
        assert GerenciadorSalas.contar_pendencias_monitor(mon) == 1

        # RF-16 / SD-02: Coordenação encaminha, responde e monitor responde
        assert GerenciadorSalas.atualizar_estado_relato(relato_id, "encaminhado", False).ok
        assert GerenciadorSalas.adicionar_mensagem_relato(relato_id, coord, "coordenador", "Manutenção acionada.").ok
        assert GerenciadorSalas.adicionar_mensagem_relato(relato_id, mon, "monitor", "Obrigado, aguardando.").ok

        # Encerrar e resolver remove pendência do monitor (RNF-01)
        assert GerenciadorSalas.atualizar_estado_relato(relato_id, "resolvido", True).ok
        assert GerenciadorSalas.contar_pendencias_monitor(mon) == 0

        # RF-19: Arquivar dia marca turno aberto como pendente
        res_arq = GerenciadorSalas.arquivar_relatorios_do_dia()
        assert res_arq.ok
        turno = db.execute("SELECT status, arquivado FROM turnos WHERE monitor_id = ?", (mon,)).fetchone()
        assert turno["status"] == "pendente"
        assert turno["arquivado"] == 1
