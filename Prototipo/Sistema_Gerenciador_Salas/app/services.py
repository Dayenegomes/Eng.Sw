"""
Camada de Lógica de Negócio: GerenciadorSalas (P3 - Seção 4 e 6).
Concentra as regras de negócio de:
- Gestão de salas, cronograma e ocupações (RF-01, RF-03, RF-04, RF-05, RF-17, Máquina de Estados)
- Gestão de turnos, kits, fechamento e achados (RF-11, RF-12, RF-13, RF-14, RF-19, T-01, T-02)
- Gestão de relatos e comunicação (RF-08, RF-09, RF-15, RF-16, RNF-01)
- Gestão de credenciais, parâmetros e rotatividade (RF-02, RF-06, RF-07, RF-10, RF-18, RF-20)
"""

import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from werkzeug.security import generate_password_hash

from app.db import get_db
from app.models import DIAS_SEMANA, ESTADOS_RELATO, PAPEIS_VALIDOS, STATUS_SALA


class ServiceResult:
    """Resultado padronizado das operações do GerenciadorSalas."""

    def __init__(self, ok: bool, message: str, data: Optional[Dict[str, Any]] = None):
        self.ok = ok
        self.message = message
        self.data = data or {}


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _time_str() -> str:
    return datetime.now().strftime("%H:%M")


def _intervals_overlap(start_a: str, end_a: str, start_b: str, end_b: str) -> bool:
    """
    Verifica sobreposição de intervalos [inicio, fim) com fim exclusivo.
    Conforme P2 HU-01/CA3, HU-11/CA3 e P3 SD-03: uma aula/ocupação pode começar
    exatamente no horário em que a anterior termina (ex: 08:00-10:00 e 10:00-12:00).
    """
    return start_a < end_b and start_b < end_a


def _dia_semana_atual() -> str:
    """Mapeia o dia atual do sistema para o padrão do cronograma."""
    mapa = {
        0: "Segunda",
        1: "Terça",
        2: "Quarta",
        3: "Quinta",
        4: "Sexta",
        5: "Sábado",
        6: "Domingo",
    }
    return mapa[datetime.now().weekday()]


class GerenciadorSalas:
    """Classe de controle principal do domínio (P3 - Figura 5)."""

    # =========================================================================
    # 1. CREDENCIAIS E PARÂMETROS (MANTENEDOR & COORDENADOR)
    # =========================================================================

    @staticmethod
    def atribuir_credencial(
        username: str, nome: str, senha: str, papel: str
    ) -> ServiceResult:
        """
        RF-02 (coordenador), RF-06 (professor), RF-07 (monitor).
        Cria usuário ou atualiza credencial conforme o papel solicitado.
        """
        username = (username or "").strip()
        nome = (nome or "").strip()
        senha = (senha or "").strip()

        if papel not in PAPEIS_VALIDOS:
            return ServiceResult(False, "Papel de usuário inválido.")
        if not username or not nome or not senha:
            return ServiceResult(False, "Preencha nome de usuário, nome completo e senha.")
        if not re.fullmatch(r"[A-Za-z0-9._-]+", username):
            return ServiceResult(
                False,
                "Nome de usuário deve conter apenas caracteres alfanuméricos (e '.' '_' '-').",
            )

        db = get_db()
        existente = db.execute(
            "SELECT * FROM usuarios WHERE username = ?", (username,)
        ).fetchone()

        if existente:
            if papel == "monitor":
                # RF-07: Se já existir usuário com esse nome, recusa o registro.
                return ServiceResult(
                    False,
                    f"Já existe um usuário cadastrado com o login '{username}'. Registro recusado (RF-07).",
                )
            # Para coordenador/professor (RF-02/RF-06), atualiza a credencial vinculada.
            db.execute(
                "UPDATE usuarios SET nome = ?, papel = ?, senha_hash = ?, ativo = 1 WHERE id = ?",
                (nome, papel, generate_password_hash(senha), existente["id"]),
            )
            db.commit()
            return ServiceResult(
                True, f"Credencial de {papel} atualizada para '{username}'."
            )

        db.execute(
            """
            INSERT INTO usuarios (username, nome, papel, senha_hash, ativo, criado_em)
            VALUES (?, ?, ?, ?, 1, ?)
            """,
            (username, nome, papel, generate_password_hash(senha), _now_str()),
        )
        db.commit()
        return ServiceResult(True, f"Usuário '{username}' criado com perfil de {papel}.")

    @staticmethod
    def retirar_acesso_monitor(monitor_id: int) -> ServiceResult:
        """
        RF-18: Retira o acesso de um monitor ao sistema.
        Apaga a senha associada e inativa o usuário, preservando histórico.
        """
        db = get_db()
        monitor = db.execute(
            "SELECT * FROM usuarios WHERE id = ? AND papel = 'monitor'", (monitor_id,)
        ).fetchone()
        if not monitor:
            return ServiceResult(False, "Monitor não encontrado.")
        if not monitor["ativo"]:
            return ServiceResult(False, f"O monitor '{monitor['username']}' já está inativo.")

        # Desvincula do setor atual e encerra histórico de rotatividade
        setor = db.execute(
            "SELECT id FROM setores WHERE monitor_id = ?", (monitor_id,)
        ).fetchone()
        if setor:
            db.execute("UPDATE setores SET monitor_id = NULL WHERE id = ?", (setor["id"],))
            db.execute(
                """
                UPDATE rotatividade_monitores
                SET data_fim = ?
                WHERE monitor_id = ? AND setor_id = ? AND data_fim IS NULL
                """,
                (_today_str(), monitor_id, setor["id"]),
            )

        db.execute(
            "UPDATE usuarios SET senha_hash = NULL, ativo = 0 WHERE id = ?",
            (monitor_id,),
        )
        db.commit()
        return ServiceResult(
            True,
            f"Acesso do monitor '{monitor['username']}' retirado. Registros históricos preservados (RF-18).",
        )

    @staticmethod
    def definir_qtd_monitores_semestre(
        semestre: str, qtd_monitores: int, mantenedor_id: int
    ) -> ServiceResult:
        """RF-10: Mantenedor define quantidade de monitores necessária por semestre."""
        semestre = (semestre or "").strip()
        if not semestre:
            return ServiceResult(False, "Informe o identificador do semestre (ex.: 2026.4).")
        if qtd_monitores is None or qtd_monitores < 0:
            return ServiceResult(False, "A quantidade de monitores deve ser um inteiro não negativo.")

        db = get_db()
        existente = db.execute(
            "SELECT id FROM config_semestre WHERE semestre = ?", (semestre,)
        ).fetchone()
        agora = _now_str()
        if existente:
            db.execute(
                """
                UPDATE config_semestre
                SET qtd_monitores = ?, atualizado_por = ?, atualizado_em = ?
                WHERE id = ?
                """,
                (qtd_monitores, mantenedor_id, agora, existente["id"]),
            )
        else:
            db.execute(
                """
                INSERT INTO config_semestre (semestre, qtd_monitores, atualizado_por, atualizado_em)
                VALUES (?, ?, ?, ?)
                """,
                (semestre, qtd_monitores, mantenedor_id, agora),
            )
        db.commit()
        return ServiceResult(
            True,
            f"Quantidade de monitores para o semestre {semestre} registrada: {qtd_monitores}.",
        )

    # =========================================================================
    # 2. SETORES, SALAS, RODÍZIO E CRONOGRAMA (COORDENADOR & PROFESSOR)
    # =========================================================================

    @staticmethod
    def salvar_setor(identificador: str, blocos: str, qtd_kits: int) -> ServiceResult:
        """RF-03: Cadastra ou atualiza um setor (até dois blocos e contagem de kits)."""
        identificador = (identificador or "").strip()
        blocos = (blocos or "").strip()
        if not identificador or not blocos:
            return ServiceResult(False, "Informe identificador e blocos do setor.")
        if qtd_kits < 0:
            return ServiceResult(False, "Quantidade de kits deve ser não negativa.")

        db = get_db()
        existente = db.execute(
            "SELECT id FROM setores WHERE identificador = ?", (identificador,)
        ).fetchone()
        if existente:
            db.execute(
                "UPDATE setores SET blocos = ?, qtd_kits = ? WHERE id = ?",
                (blocos, qtd_kits, existente["id"]),
            )
            db.commit()
            return ServiceResult(True, f"Setor '{identificador}' atualizado com sucesso.")

        db.execute(
            "INSERT INTO setores (identificador, blocos, qtd_kits) VALUES (?, ?, ?)",
            (identificador, blocos, qtd_kits),
        )
        db.commit()
        return ServiceResult(True, f"Setor '{identificador}' cadastrado com sucesso.")

    @staticmethod
    def salvar_sala(
        identificador: str, localizacao: str, setor_id: int, status: str = "livre"
    ) -> ServiceResult:
        """RF-03: Cadastra ou edita uma sala associada a um setor."""
        identificador = (identificador or "").strip().upper()
        localizacao = (localizacao or "").strip()
        if not identificador or not localizacao:
            return ServiceResult(False, "Informe o identificador da sala (ex.: AP-03) e a localização.")
        if status not in STATUS_SALA:
            return ServiceResult(False, "Status operacional de sala inválido.")

        db = get_db()
        setor = db.execute("SELECT id FROM setores WHERE id = ?", (setor_id,)).fetchone()
        if not setor:
            return ServiceResult(False, "Setor selecionado não existe.")

        existente = db.execute(
            "SELECT id FROM salas WHERE identificador = ?", (identificador,)
        ).fetchone()
        if existente:
            db.execute(
                "UPDATE salas SET localizacao = ?, setor_id = ?, status = ? WHERE id = ?",
                (localizacao, setor_id, status, existente["id"]),
            )
            db.commit()
            return ServiceResult(True, f"Sala '{identificador}' atualizada.")

        db.execute(
            "INSERT INTO salas (identificador, localizacao, setor_id, status) VALUES (?, ?, ?, ?)",
            (identificador, localizacao, setor_id, status),
        )
        db.commit()
        return ServiceResult(True, f"Sala '{identificador}' cadastrada no setor.")

    @staticmethod
    def trocar_monitor_setor(
        monitor_id: int, setor_destino_id: int, data_inicio: str, coordenador_id: int
    ) -> ServiceResult:
        """
        RF-20: Trocar monitor de bloco/setor (rodízio).
        Cada setor possui no máximo um monitor responsável por vez (P3 Seção 4.1).
        """
        data_inicio = (data_inicio or _today_str()).strip()
        db = get_db()

        monitor = db.execute(
            "SELECT * FROM usuarios WHERE id = ? AND papel = 'monitor' AND ativo = 1",
            (monitor_id,),
        ).fetchone()
        if not monitor:
            return ServiceResult(False, "Monitor ativo não encontrado.")

        setor = db.execute(
            "SELECT * FROM setores WHERE id = ?", (setor_destino_id,)
        ).fetchone()
        if not setor:
            return ServiceResult(False, "Setor de destino não encontrado.")

        # Verifica se monitor já possui turno aberto em outro setor
        turno_aberto = db.execute(
            "SELECT id FROM turnos WHERE monitor_id = ? AND status = 'aberto'",
            (monitor_id,),
        ).fetchone()
        if turno_aberto:
            return ServiceResult(
                False,
                "O monitor possui um turno aberto no momento. Encerre o turno antes de trocar de setor.",
            )

        # Encerra associação anterior do monitor (se houver)
        setor_anterior = db.execute(
            "SELECT id FROM setores WHERE monitor_id = ?", (monitor_id,)
        ).fetchone()
        if setor_anterior:
            db.execute(
                "UPDATE setores SET monitor_id = NULL WHERE id = ?",
                (setor_anterior["id"],),
            )
            db.execute(
                """
                UPDATE rotatividade_monitores
                SET data_fim = ?
                WHERE monitor_id = ? AND setor_id = ? AND data_fim IS NULL
                """,
                (data_inicio, monitor_id, setor_anterior["id"]),
            )

        # Se o setor de destino tinha outro monitor, encerra o vínculo dele também
        if setor["monitor_id"] and setor["monitor_id"] != monitor_id:
            db.execute(
                """
                UPDATE rotatividade_monitores
                SET data_fim = ?
                WHERE monitor_id = ? AND setor_id = ? AND data_fim IS NULL
                """,
                (data_inicio, setor["monitor_id"], setor_destino_id),
            )

        db.execute(
            "UPDATE setores SET monitor_id = ? WHERE id = ?",
            (monitor_id, setor_destino_id),
        )
        db.execute(
            """
            INSERT INTO rotatividade_monitores (monitor_id, setor_id, data_inicio, registrado_por)
            VALUES (?, ?, ?, ?)
            """,
            (monitor_id, setor_destino_id, data_inicio, coordenador_id),
        )
        db.commit()
        return ServiceResult(
            True,
            f"Monitor '{monitor['nome']}' associado ao {setor['identificador']} a partir de {data_inicio} (RF-20).",
        )

    @staticmethod
    def registrar_alocacao(
        semestre: str,
        disciplina: str,
        professor_nome: str,
        sala_id: int,
        dia_semana: str,
        hora_inicio: str,
        hora_fim: str,
        coordenador_id: Optional[int] = None,
    ) -> ServiceResult:
        """
        RF-01 / UC-01 / SD-03: Aloca disciplina em sala no cronograma semestral.
        Valida conflitos usando intervalo [inicio, fim) com fim exclusivo (HU-01/CA3).
        """
        semestre = (semestre or "").strip()
        disciplina = (disciplina or "").strip()
        professor_nome = (professor_nome or "").strip()
        dia_semana = (dia_semana or "").strip()
        hora_inicio = (hora_inicio or "").strip()
        hora_fim = (hora_fim or "").strip()

        if not all([semestre, disciplina, professor_nome, sala_id, dia_semana, hora_inicio, hora_fim]):
            return ServiceResult(False, "Dados incompletos: informe semestre, disciplina, professor, sala, dia e horários.")
        if dia_semana not in DIAS_SEMANA:
            return ServiceResult(False, "Dia da semana inválido.")
        if hora_inicio >= hora_fim:
            return ServiceResult(False, "O horário de início deve ser anterior ao horário de fim.")

        db = get_db()
        sala = db.execute("SELECT * FROM salas WHERE id = ?", (sala_id,)).fetchone()
        if not sala:
            return ServiceResult(False, "Sala selecionada não existe.")

        existentes = db.execute(
            """
            SELECT * FROM cronograma
            WHERE semestre = ? AND sala_id = ? AND dia_semana = ?
            """,
            (semestre, sala_id, dia_semana),
        ).fetchall()

        for aloc in existentes:
            if _intervals_overlap(hora_inicio, hora_fim, aloc["hora_inicio"], aloc["hora_fim"]):
                return ServiceResult(
                    False,
                    (
                        f"Conflito de horário: a sala {sala['identificador']} já está alocada para "
                        f"'{aloc['disciplina']}' ({aloc['hora_inicio']}–{aloc['hora_fim']}) na {dia_semana}."
                    ),
                )

        db.execute(
            """
            INSERT INTO cronograma
                (semestre, disciplina, professor_nome, sala_id, dia_semana, hora_inicio, hora_fim, criado_por, criado_em)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                semestre,
                disciplina,
                professor_nome,
                sala_id,
                dia_semana,
                hora_inicio,
                hora_fim,
                coordenador_id,
                _now_str(),
            ),
        )
        db.commit()
        return ServiceResult(
            True,
            f"Alocação registrada: {disciplina} na sala {sala['identificador']} ({dia_semana}, {hora_inicio}–{hora_fim}).",
        )

    @staticmethod
    def consultar_cronograma(
        semestre: str = "",
        disciplina: str = "",
        sala_id: Optional[int] = None,
        dia_semana: str = "",
        periodo: str = "",
    ) -> List[Any]:
        """RF-04 / UC-02 / SD-04: Consulta alocações do cronograma com filtros."""
        db = get_db()
        query = """
            SELECT c.*, s.identificador AS sala_identificador, s.localizacao, st.identificador AS setor_identificador
            FROM cronograma c
            JOIN salas s ON s.id = c.sala_id
            JOIN setores st ON st.id = s.setor_id
            WHERE 1 = 1
        """
        params: List[Any] = []

        if semestre:
            query += " AND c.semestre = ?"
            params.append(semestre.strip())
        if disciplina:
            query += " AND LOWER(c.disciplina) LIKE ?"
            params.append(f"%{disciplina.strip().lower()}%")
        if sala_id:
            query += " AND c.sala_id = ?"
            params.append(sala_id)
        if dia_semana:
            query += " AND c.dia_semana = ?"
            params.append(dia_semana)
        if periodo == "manha":
            query += " AND c.hora_inicio < '12:00'"
        elif periodo == "tarde":
            query += " AND c.hora_inicio >= '12:00' AND c.hora_inicio < '18:00'"
        elif periodo == "noite":
            query += " AND c.hora_inicio >= '18:00'"

        query += " ORDER BY c.semestre DESC, c.dia_semana, c.hora_inicio, s.identificador"
        return db.execute(query, params).fetchall()

    # =========================================================================
    # 3. SETOR E STATUS DAS SALAS DO MONITOR (RF-05)
    # =========================================================================

    @staticmethod
    def obter_setor_do_monitor(monitor_id: int):
        db = get_db()
        return db.execute(
            "SELECT * FROM setores WHERE monitor_id = ?", (monitor_id,)
        ).fetchone()

    @staticmethod
    def listar_salas_setor_com_status(setor_id: int) -> List[Dict[str, Any]]:
        """
        RF-05: Retorna as salas do setor com seu status atual e o professor
        presente em cada uma (por ocupação ativa ou cronograma).
        """
        db = get_db()
        salas = db.execute(
            "SELECT * FROM salas WHERE setor_id = ? ORDER BY identificador",
            (setor_id,),
        ).fetchall()

        resultado = []
        for sala in salas:
            ocupacao_ativa = db.execute(
                """
                SELECT * FROM ocupacoes
                WHERE sala_id = ? AND estado = 'RegistradaOcupada'
                ORDER BY id DESC LIMIT 1
                """,
                (sala["id"],),
            ).fetchone()

            relato_aberto = db.execute(
                """
                SELECT id, tipo, estado, prioridade FROM relatos_problemas
                WHERE sala_id = ? AND estado != 'resolvido'
                ORDER BY id DESC LIMIT 1
                """,
                (sala["id"],),
            ).fetchone()

            resultado.append(
                {
                    "id": sala["id"],
                    "identificador": sala["identificador"],
                    "localizacao": sala["localizacao"],
                    "status": sala["status"],
                    "professor_presente": ocupacao_ativa["professor"] if ocupacao_ativa else None,
                    "ocupacao_id": ocupacao_ativa["id"] if ocupacao_ativa else None,
                    "horario_inicio": ocupacao_ativa["horario_inicio"] if ocupacao_ativa else None,
                    "relato_aberto": relato_aberto,
                }
            )
        return resultado

    @staticmethod
    def abrir_sala(monitor_id: int, sala_id: int) -> ServiceResult:
        """Permite ao monitor abrir uma sala fechada para deixá-la disponível (livre)."""
        db = get_db()
        setor = GerenciadorSalas.obter_setor_do_monitor(monitor_id)
        if not setor:
            return ServiceResult(False, "Monitor não está associado a nenhum setor.")
        turno = GerenciadorSalas.obter_turno_aberto(monitor_id)
        if not turno:
            return ServiceResult(False, "Abra o seu turno antes de operar as salas (RF-11).")

        sala = db.execute(
            "SELECT * FROM salas WHERE id = ? AND setor_id = ?", (sala_id, setor["id"])
        ).fetchone()
        if not sala:
            return ServiceResult(False, "Sala não pertence ao seu setor.")
        if sala["status"] == "ocupada":
            return ServiceResult(False, "A sala já está ocupada no momento.")

        db.execute("UPDATE salas SET status = 'livre' WHERE id = ?", (sala_id,))
        db.commit()
        return ServiceResult(True, f"Sala {sala['identificador']} aberta (status: livre).")

    # =========================================================================
    # 4. TURNO, KITS, FECHAMENTO E ACHADOS (RF-11, RF-12, RF-13, RF-14, T-01, T-02)
    # =========================================================================

    @staticmethod
    def obter_turno_aberto(monitor_id: int):
        db = get_db()
        return db.execute(
            "SELECT * FROM turnos WHERE monitor_id = ? AND status = 'aberto' ORDER BY id DESC LIMIT 1",
            (monitor_id,),
        ).fetchone()

    @staticmethod
    def registrar_entrada_turno(
        monitor_id: int,
        chaves_recebidas: str,
        contagem_entrada: int,
        confirmar_divergencia: bool = False,
    ) -> ServiceResult:
        """
        RF-11 / SD-05: Registra a entrada do monitor no turno.
        Compara contagem de kits com a saída do turno anterior do setor.
        """
        chaves_recebidas = (chaves_recebidas or "").strip()
        if not chaves_recebidas:
            return ServiceResult(False, "Informe as chaves e controles recebidos.")
        if contagem_entrada < 0:
            return ServiceResult(False, "A contagem de kits não pode ser negativa.")

        setor = GerenciadorSalas.obter_setor_do_monitor(monitor_id)
        if not setor:
            return ServiceResult(False, "Monitor não está associado a nenhum setor.")

        if GerenciadorSalas.obter_turno_aberto(monitor_id):
            return ServiceResult(False, "Já existe um turno aberto para este monitor.")

        db = get_db()
        ultimo_turno = db.execute(
            """
            SELECT * FROM turnos
            WHERE setor_id = ? AND status IN ('encerrado', 'pendente') AND contagem_saida IS NOT NULL
            ORDER BY id DESC LIMIT 1
            """,
            (setor["id"],),
        ).fetchone()

        observacao = None
        if ultimo_turno and contagem_entrada != ultimo_turno["contagem_saida"]:
            diff_msg = (
                f"Divergência na entrada: turno anterior encerrou com {ultimo_turno['contagem_saida']} "
                f"kit(s), mas você informou {contagem_entrada}."
            )
            if not confirmar_divergencia:
                return ServiceResult(
                    False,
                    diff_msg + " Confirme a divergência para prosseguir.",
                    {"requer_confirmacao": True},
                )
            observacao = diff_msg

        db.execute(
            """
            INSERT INTO turnos
                (monitor_id, setor_id, data, hora_entrada, status, chaves_recebidas, contagem_entrada, observacao_entrada)
            VALUES (?, ?, ?, ?, 'aberto', ?, ?, ?)
            """,
            (
                monitor_id,
                setor["id"],
                _today_str(),
                _time_str(),
                chaves_recebidas,
                contagem_entrada,
                observacao,
            ),
        )
        db.commit()
        return ServiceResult(
            True,
            f"Turno aberto no {setor['identificador']} com {contagem_entrada} kit(s) de aula.",
        )

    @staticmethod
    def registrar_saida_turno(
        monitor_id: int,
        chaves_devolvidas: str,
        contagem_saida: int,
        justificativa: str = "",
    ) -> ServiceResult:
        """
        RF-11 + Tabela de Decisão T-01:
        Compara contagem_saida com esperada (entrada - empréstimos em aberto)
        e verifica se há salas ainda abertas no setor.
        """
        chaves_devolvidas = (chaves_devolvidas or "").strip()
        justificativa = (justificativa or "").strip()
        if not chaves_devolvidas:
            return ServiceResult(False, "Informe as chaves e controles devolvidos.")
        if contagem_saida < 0:
            return ServiceResult(False, "A contagem de saída não pode ser negativa.")

        turno = GerenciadorSalas.obter_turno_aberto(monitor_id)
        if not turno:
            return ServiceResult(False, "Não há turno aberto para encerrar.")

        db = get_db()
        emprestimos_abertos = db.execute(
            "SELECT COUNT(*) FROM emprestimos_kits WHERE turno_id = ? AND estado = 'emprestado'",
            (turno["id"],),
        ).fetchone()[0]

        esperada = max(0, turno["contagem_entrada"] - emprestimos_abertos)

        salas_abertas = db.execute(
            """
            SELECT identificador, status FROM salas
            WHERE setor_id = ? AND status IN ('livre', 'ocupada')
            ORDER BY identificador
            """,
            (turno["setor_id"],),
        ).fetchall()

        nomes_abertas = [s["identificador"] for s in salas_abertas]
        avisos = []

        if contagem_saida < esperada:
            avisos.append(
                f"T-01 Alerta de kit faltante: esperado {esperada} kit(s) "
                f"(entrada {turno['contagem_entrada']} − {emprestimos_abertos} em aberto), "
                f"informado {contagem_saida}."
            )
        elif contagem_saida > esperada:
            avisos.append(
                f"T-01 Aviso de excesso de kits (P-03): esperado {esperada} kit(s), "
                f"informado {contagem_saida}."
            )

        if nomes_abertas:
            # T-01: Uma ou mais salas abertas -> não encerra; lista as salas abertas para fechar (RF-13)
            msg = (
                f"Saída recusada (T-01): ainda existem salas abertas no setor: "
                f"{', '.join(nomes_abertas)}. Feche todas as salas (RF-13) antes de encerrar o turno."
            )
            if avisos:
                msg = " ".join(avisos) + " " + msg
            return ServiceResult(False, msg, {"salas_abertas": nomes_abertas})

        if contagem_saida != esperada and not justificativa:
            return ServiceResult(
                False,
                " ".join(avisos) + " Informe uma justificativa obrigatória para encerrar o turno (T-01).",
                {"requer_justificativa": True},
            )

        db.execute(
            """
            UPDATE turnos
            SET hora_saida = ?, status = 'encerrado', chaves_devolvidas = ?,
                contagem_saida = ?, justificativa_saida = ?
            WHERE id = ?
            """,
            (
                _time_str(),
                chaves_devolvidas,
                contagem_saida,
                justificativa or None,
                turno["id"],
            ),
        )
        db.commit()
        resumo_extra = f" ({' '.join(avisos)})" if avisos else ""
        return ServiceResult(True, f"Turno encerrado e registrado com sucesso.{resumo_extra}")

    @staticmethod
    def registrar_emprestimo_kit(
        monitor_id: int, professor: str, sala_id: int, notas: str = ""
    ) -> ServiceResult:
        """
        RF-12 / HU-21: Registra empréstimo de kit de aula a um professor.
        Recusa se empréstimos em aberto >= quantidade de kits do setor (HU-21/CA2).
        """
        professor = (professor or "").strip()
        notas = (notas or "").strip()
        if not professor:
            return ServiceResult(False, "Informe o nome do professor.")

        turno = GerenciadorSalas.obter_turno_aberto(monitor_id)
        if not turno:
            return ServiceResult(False, "Abra um turno antes de emprestar kits (RF-11).")

        setor = GerenciadorSalas.obter_setor_do_monitor(monitor_id)
        db = get_db()
        sala = db.execute(
            "SELECT * FROM salas WHERE id = ? AND setor_id = ?", (sala_id, setor["id"])
        ).fetchone()
        if not sala:
            return ServiceResult(False, "A sala informada não pertence ao seu setor.")

        abertos = db.execute(
            "SELECT COUNT(*) FROM emprestimos_kits WHERE turno_id = ? AND estado = 'emprestado'",
            (turno["id"],),
        ).fetchone()[0]

        if abertos >= setor["qtd_kits"]:
            return ServiceResult(
                False,
                f"Não há kit livre disponível no {setor['identificador']} ({abertos}/{setor['qtd_kits']} em aberto - HU-21).",
            )

        db.execute(
            """
            INSERT INTO emprestimos_kits
                (turno_id, monitor_id, professor, sala_id, estado, data_hora_emprestimo, notas)
            VALUES (?, ?, ?, ?, 'emprestado', ?, ?)
            """,
            (turno["id"], monitor_id, professor, sala_id, _now_str(), notas or None),
        )
        db.commit()
        return ServiceResult(
            True,
            f"Kit emprestado para {professor} na sala {sala['identificador']} ({abertos + 1}/{setor['qtd_kits']} em aberto).",
        )

    @staticmethod
    def registrar_devolucao_kit(monitor_id: int, emprestimo_id: int) -> ServiceResult:
        """RF-12: Marca um kit emprestado como devolvido com data e hora."""
        db = get_db()
        emp = db.execute(
            "SELECT * FROM emprestimos_kits WHERE id = ? AND monitor_id = ?",
            (emprestimo_id, monitor_id),
        ).fetchone()
        if not emp:
            return ServiceResult(False, "Registro de empréstimo não encontrado.")
        if emp["estado"] == "devolvido":
            return ServiceResult(False, "Este kit já foi marcado como devolvido.")

        db.execute(
            "UPDATE emprestimos_kits SET estado = 'devolvido', data_hora_devolucao = ? WHERE id = ?",
            (_now_str(), emprestimo_id),
        )
        db.commit()
        return ServiceResult(True, f"Devolução do kit de '{emp['professor']}' registrada.")

    @staticmethod
    def registrar_fechamento_sala(
        monitor_id: int,
        sala_id: int,
        professor_na_sala: bool,
        ar_ligado: bool,
        datashow_ligado: bool,
        alunos_sem_professor: bool = False,
        observacao: str = "",
    ) -> ServiceResult:
        """
        RF-13 + Tabela de Decisão T-02:
        - Professor na sala = Sim -> Sala em uso: não fecha.
        - Professor = Não & (Ar ou Datashow ligado) -> Pede para desligar antes.
        - Professor = Não & Ar = Não & Datashow = Não -> Fecha a sala com hora.
        """
        turno = GerenciadorSalas.obter_turno_aberto(monitor_id)
        if not turno:
            return ServiceResult(False, "É necessário ter um turno aberto para fechar salas.")

        setor = GerenciadorSalas.obter_setor_do_monitor(monitor_id)
        db = get_db()
        sala = db.execute(
            "SELECT * FROM salas WHERE id = ? AND setor_id = ?", (sala_id, setor["id"])
        ).fetchone()
        if not sala:
            return ServiceResult(False, "Sala não pertence ao seu setor.")

        if professor_na_sala:
            return ServiceResult(
                False,
                f"Sala {sala['identificador']} em uso (T-02): professor ainda está na sala. Fechamento não registrado.",
            )

        if ar_ligado or datashow_ligado:
            itens = []
            if ar_ligado:
                itens.append("ar-condicionado")
            if datashow_ligado:
                itens.append("datashow")
            return ServiceResult(
                False,
                f"Fechamento não confirmado (T-02): desligue {' e '.join(itens)} da sala {sala['identificador']} antes de fechar.",
            )

        # Se havia ocupação ativa registrada sem professor, encerra-a junto ou avisa?
        # P3: encerrarOcupacao() pode ser chamada explicitamente, mas se o monitor confirmou que não há professor,
        # encerramos qualquer ocupação ainda aberta naquela sala para manter consistência.
        agora = _now_str()
        db.execute(
            """
            UPDATE ocupacoes
            SET estado = 'Encerrada', encerrado_em = ?, motivo = 'Encerrada no fechamento da sala (RF-13)'
            WHERE sala_id = ? AND estado = 'RegistradaOcupada'
            """,
            (agora, sala_id),
        )

        db.execute(
            """
            INSERT INTO fechamentos_sala
                (turno_id, sala_id, monitor_id, professor_na_sala, ar_ligado, datashow_ligado, alunos_sem_professor, observacao, data_hora)
            VALUES (?, ?, ?, 0, 0, 0, ?, ?, ?)
            """,
            (
                turno["id"],
                sala_id,
                monitor_id,
                1 if alunos_sem_professor else 0,
                (observacao or "").strip() or None,
                agora,
            ),
        )
        db.execute("UPDATE salas SET status = 'fechada' WHERE id = ?", (sala_id,))
        db.commit()
        extra = " (Observação: alunos sem professor registrada para acompanhamento - P-09)" if alunos_sem_professor else ""
        return ServiceResult(True, f"Sala {sala['identificador']} registrada como fechada às {_time_str()}.{extra}")

    @staticmethod
    def registrar_achado_perdido(
        monitor_id: int, sala_id: int, descricao: str, objeto_valor: bool
    ) -> ServiceResult:
        """RF-14: Registra objeto esquecido encontrado em sala do setor."""
        descricao = (descricao or "").strip()
        if not descricao:
            return ServiceResult(False, "A descrição do objeto é obrigatória (RF-14).")

        turno = GerenciadorSalas.obter_turno_aberto(monitor_id)
        if not turno:
            return ServiceResult(False, "Abra o turno antes de registrar achados e perdidos.")

        setor = GerenciadorSalas.obter_setor_do_monitor(monitor_id)
        db = get_db()
        sala = db.execute(
            "SELECT * FROM salas WHERE id = ? AND setor_id = ?", (sala_id, setor["id"])
        ).fetchone()
        if not sala:
            return ServiceResult(False, "Sala não pertence ao seu setor.")

        db.execute(
            """
            INSERT INTO achados_perdidos (turno_id, sala_id, monitor_id, descricao, objeto_valor, estado, data_hora)
            VALUES (?, ?, ?, ?, ?, 'guardado', ?)
            """,
            (turno["id"], sala_id, monitor_id, descricao, 1 if objeto_valor else 0, _now_str()),
        )
        db.commit()
        return ServiceResult(
            True,
            f"Achado registrado como 'guardado' na sala {sala['identificador']}.",
        )

    @staticmethod
    def marcar_achado_devolvido(achado_id: int) -> ServiceResult:
        db = get_db()
        achado = db.execute("SELECT * FROM achados_perdidos WHERE id = ?", (achado_id,)).fetchone()
        if not achado:
            return ServiceResult(False, "Item não encontrado.")
        db.execute("UPDATE achados_perdidos SET estado = 'devolvido' WHERE id = ?", (achado_id,))
        db.commit()
        return ServiceResult(True, "Objeto marcado como devolvido ao dono.")

    # =========================================================================
    # 5. OCUPAÇÃO EXTRA E MÁQUINA DE ESTADOS (RF-17, SD-01, P3 Seção 5)
    # =========================================================================

    @staticmethod
    def solicitar_ocupacao(
        monitor_id: int,
        sala_id: int,
        professor: str,
        horario_inicio: str,
        horario_fim: str = "",
        dia_semana: str = "",
    ) -> Tuple[ServiceResult, Optional[int]]:
        """
        Evento `solicitarSala()` da Máquina de Estados de Ocupacao (P3 Figura 6):
        Cria o registro inicial no estado `EmAnalise`.
        """
        professor = (professor or "").strip()
        horario_inicio = (horario_inicio or "").strip()
        horario_fim = (horario_fim or "").strip()

        if not professor or not horario_inicio:
            return ServiceResult(False, "Informe o nome do professor e o horário de início."), None

        turno = GerenciadorSalas.obter_turno_aberto(monitor_id)
        if not turno:
            return ServiceResult(False, "É necessário ter um turno aberto para registrar ocupação (RF-17)."), None

        setor = GerenciadorSalas.obter_setor_do_monitor(monitor_id)
        db = get_db()
        sala = db.execute(
            "SELECT * FROM salas WHERE id = ? AND setor_id = ?", (sala_id, setor["id"])
        ).fetchone()
        if not sala:
            return ServiceResult(False, "A sala selecionada não pertence ao seu setor."), None

        # Se horario_fim não informado, assume janela de 2h apenas para verificação de conflito
        if not horario_fim:
            hh, mm = horario_inicio.split(":")
            fim_hh = min(23, int(hh) + 2)
            horario_fim = f"{fim_hh:02d}:{mm}"

        if horario_inicio >= horario_fim:
            return ServiceResult(False, "O horário de fim deve ser posterior ao início."), None

        cur = db.execute(
            """
            INSERT INTO ocupacoes (sala_id, professor, monitor_id, turno_id, horario_inicio, horario_fim, estado, motivo, criado_em)
            VALUES (?, ?, ?, ?, ?, ?, 'EmAnalise', ?, ?)
            """,
            (
                sala_id,
                professor,
                monitor_id,
                turno["id"],
                horario_inicio,
                horario_fim,
                dia_semana or _dia_semana_atual(),
                _now_str(),
            ),
        )
        db.commit()
        return (
            ServiceResult(
                True,
                f"Solicitação criada no estado 'EmAnalise' para a sala {sala['identificador']}.",
            ),
            cur.lastrowid,
        )

    @staticmethod
    def confirmar_ocupacao(
        ocupacao_id: int,
        monitor_id: int,
        simular_falha_gravacao: bool = False,
        dia_semana: Optional[str] = None,
    ) -> ServiceResult:
        """
        Transições a partir de `EmAnalise` (P3 Figura 6):
        - `falhaDeGravacao()` -> `FalhaNoRegistro`
        - `conflitoDetectado` -> `Recusada` (informa salas desocupadas do setor - RF-17)
        - `confirmarRegistro()` -> `RegistradaOcupada` (atualiza sala.status = 'ocupada')
        """
        db = get_db()
        oc = db.execute(
            "SELECT * FROM ocupacoes WHERE id = ? AND monitor_id = ?",
            (ocupacao_id, monitor_id),
        ).fetchone()
        if not oc:
            return ServiceResult(False, "Solicitação de ocupação não encontrada.")
        if oc["estado"] != "EmAnalise":
            return ServiceResult(
                False,
                f"A ocupação está no estado '{oc['estado']}' e não pode ser confirmada diretamente.",
            )

        if simular_falha_gravacao:
            db.execute(
                "UPDATE ocupacoes SET estado = 'FalhaNoRegistro', motivo = 'Falha simulada ao gravar no repositório' WHERE id = ?",
                (ocupacao_id,),
            )
            db.commit()
            return ServiceResult(
                False,
                "Falha no registro (falhaDeGravacao): não foi possível gravar a ocupação. Você pode acionar 'Nova Tentativa'.",
            )

        sala = db.execute("SELECT * FROM salas WHERE id = ?", (oc["sala_id"],)).fetchone()
        dia = dia_semana or oc["motivo"] or _dia_semana_atual()

        # 1. Verifica conflito com ocupação já ativa na sala
        ocup_ativa = db.execute(
            """
            SELECT * FROM ocupacoes
            WHERE sala_id = ? AND estado = 'RegistradaOcupada' AND id != ?
            """,
            (oc["sala_id"], ocupacao_id),
        ).fetchone()

        conflito_msg = None
        if ocup_ativa:
            conflito_msg = f"Sala {sala['identificador']} já está ocupada por {ocup_ativa['professor']}."

        # 2. Verifica conflito no cronograma semestral (fim exclusivo [inicio, fim))
        if not conflito_msg:
            alocacoes = db.execute(
                "SELECT * FROM cronograma WHERE sala_id = ? AND dia_semana = ?",
                (oc["sala_id"], dia),
            ).fetchall()
            for aloc in alocacoes:
                if _intervals_overlap(
                    oc["horario_inicio"],
                    oc["horario_fim"],
                    aloc["hora_inicio"],
                    aloc["hora_fim"],
                ):
                    conflito_msg = (
                        f"Conflito no cronograma ({dia}): sala {sala['identificador']} alocada para "
                        f"'{aloc['disciplina']}' ({aloc['hora_inicio']}–{aloc['hora_fim']})."
                    )
                    break

        if conflito_msg:
            livres = db.execute(
                "SELECT identificador FROM salas WHERE setor_id = ? AND status = 'livre' AND id != ? ORDER BY identificador",
                (sala["setor_id"], sala["id"]),
            ).fetchall()
            sugestao = ", ".join(r["identificador"] for r in livres) or "nenhuma sala livre no momento"
            motivo_full = f"{conflito_msg} Salas desocupadas do setor: {sugestao}."
            db.execute(
                "UPDATE ocupacoes SET estado = 'Recusada', motivo = ? WHERE id = ?",
                (motivo_full, ocupacao_id),
            )
            db.commit()
            return ServiceResult(False, f"Ocupação Recusada (conflitoDetectado): {motivo_full}")

        db.execute(
            "UPDATE ocupacoes SET estado = 'RegistradaOcupada', motivo = NULL WHERE id = ?",
            (ocupacao_id,),
        )
        db.execute("UPDATE salas SET status = 'ocupada' WHERE id = ?", (sala["id"],))
        db.commit()
        return ServiceResult(
            True,
            f"Ocupação confirmada (RegistradaOcupada): {oc['professor']} na sala {sala['identificador']}.",
        )

    @staticmethod
    def cancelar_ocupacao(ocupacao_id: int, monitor_id: int) -> ServiceResult:
        """Evento `cancelarRegistro()`: Professor desistiu antes da confirmação (`EmAnalise -> Cancelada`)."""
        db = get_db()
        oc = db.execute(
            "SELECT * FROM ocupacoes WHERE id = ? AND monitor_id = ?",
            (ocupacao_id, monitor_id),
        ).fetchone()
        if not oc:
            return ServiceResult(False, "Ocupação não encontrada.")
        if oc["estado"] != "EmAnalise":
            return ServiceResult(False, "Só é possível cancelar uma ocupação enquanto estiver em 'EmAnalise'.")

        db.execute(
            "UPDATE ocupacoes SET estado = 'Cancelada', motivo = 'Professor desistiu antes da confirmação' WHERE id = ?",
            (ocupacao_id,),
        )
        db.commit()
        return ServiceResult(True, "Solicitação de ocupação cancelada (estado: Cancelada).")

    @staticmethod
    def nova_tentativa_ocupacao(ocupacao_id: int, monitor_id: int) -> ServiceResult:
        """Evento `novaTentativa()`: Retorna de `FalhaNoRegistro` para `EmAnalise`."""
        db = get_db()
        oc = db.execute(
            "SELECT * FROM ocupacoes WHERE id = ? AND monitor_id = ?",
            (ocupacao_id, monitor_id),
        ).fetchone()
        if not oc:
            return ServiceResult(False, "Ocupação não encontrada.")
        if oc["estado"] != "FalhaNoRegistro":
            return ServiceResult(False, "Ação disponível apenas para ocupações em 'FalhaNoRegistro'.")

        db.execute(
            "UPDATE ocupacoes SET estado = 'EmAnalise', motivo = NULL WHERE id = ?",
            (ocupacao_id,),
        )
        db.commit()
        return ServiceResult(True, "Ocupação retornada ao estado 'EmAnalise' para nova tentativa.")

    @staticmethod
    def encerrar_ocupacao(ocupacao_id: int, monitor_id: int) -> ServiceResult:
        """Evento `encerrarOcupacao()`: `RegistradaOcupada -> Encerrada` e libera a sala para `livre`."""
        db = get_db()
        oc = db.execute(
            "SELECT * FROM ocupacoes WHERE id = ? AND monitor_id = ?",
            (ocupacao_id, monitor_id),
        ).fetchone()
        if not oc:
            return ServiceResult(False, "Ocupação não encontrada.")
        if oc["estado"] != "RegistradaOcupada":
            return ServiceResult(False, "Apenas ocupações em 'RegistradaOcupada' podem ser encerradas.")

        db.execute(
            "UPDATE ocupacoes SET estado = 'Encerrada', encerrado_em = ? WHERE id = ?",
            (_now_str(), ocupacao_id),
        )
        db.execute("UPDATE salas SET status = 'livre' WHERE id = ?", (oc["sala_id"],))
        db.commit()
        return ServiceResult(True, "Ocupação encerrada (estado: Encerrada). A sala voltou para 'livre'.")

    # =========================================================================
    # 6. RELATOS DE PROBLEMAS, COMUNICAÇÃO E HISTÓRICO (RF-08, RF-09, RF-15, RF-16, RF-19)
    # =========================================================================

    @staticmethod
    def registrar_relato_problema(
        monitor_id: int,
        sala_id: int,
        tipo: str,
        descricao: str,
        prioridade: str = "media",
        marcar_sala_com_problema: bool = False,
    ) -> ServiceResult:
        """
        RF-15 / SD-02 / HU-20: Registra problema técnico em sala do setor do monitor.
        """
        tipo = (tipo or "").strip()
        descricao = (descricao or "").strip()
        prioridade = (prioridade or "media").strip()

        if not tipo or not descricao:
            return ServiceResult(False, "Campos obrigatórios ausentes: informe tipo e descrição do problema.")
        if prioridade not in ("baixa", "media", "alta"):
            return ServiceResult(False, "Prioridade inválida.")

        turno = GerenciadorSalas.obter_turno_aberto(monitor_id)
        if not turno:
            return ServiceResult(False, "Abra o seu turno antes de relatar problemas técnicos.")

        setor = GerenciadorSalas.obter_setor_do_monitor(monitor_id)
        if not setor:
            return ServiceResult(False, "Monitor não está associado a um setor.")

        db = get_db()
        sala = db.execute(
            "SELECT * FROM salas WHERE id = ? AND setor_id = ?", (sala_id, setor["id"])
        ).fetchone()
        if not sala:
            return ServiceResult(
                False,
                "A sala informada não existe no seu setor. Nenhum relatório foi criado (HU-20/CA2).",
            )

        cur = db.execute(
            """
            INSERT INTO relatos_problemas
                (sala_id, monitor_id, turno_id, tipo, descricao, prioridade, estado, conversa_encerrada, data_hora)
            VALUES (?, ?, ?, ?, ?, ?, 'aberto', 0, ?)
            """,
            (sala_id, monitor_id, turno["id"], tipo, descricao, prioridade, _now_str()),
        )
        if marcar_sala_com_problema:
            db.execute("UPDATE salas SET status = 'com problema' WHERE id = ?", (sala_id,))
        db.commit()
        return ServiceResult(
            True,
            f"Relato #{cur.lastrowid} registrado para a sala {sala['identificador']} (estado: aberto).",
            {"relato_id": cur.lastrowid},
        )

    @staticmethod
    def adicionar_mensagem_relato(
        relato_id: int, autor_id: int, autor_papel: str, texto: str
    ) -> ServiceResult:
        """RF-16: Permite à coordenação e ao monitor trocarem mensagens no relato."""
        texto = (texto or "").strip()
        if not texto:
            return ServiceResult(False, "Digite uma mensagem antes de enviar.")

        db = get_db()
        relato = db.execute(
            "SELECT * FROM relatos_problemas WHERE id = ?", (relato_id,)
        ).fetchone()
        if not relato:
            return ServiceResult(False, "Relatório inexistente.")
        if relato["conversa_encerrada"]:
            return ServiceResult(False, "Esta conversa já foi encerrada pela coordenação.")
        if autor_papel == "monitor" and relato["monitor_id"] != autor_id:
            return ServiceResult(False, "Você só pode responder aos relatos do seu usuário.")

        db.execute(
            """
            INSERT INTO mensagens_relato (relato_id, autor_id, autor_papel, texto, data_hora)
            VALUES (?, ?, ?, ?, ?)
            """,
            (relato_id, autor_id, autor_papel, texto, _now_str()),
        )
        db.commit()
        return ServiceResult(True, "Mensagem registrada na conversa do relatório.")

    @staticmethod
    def atualizar_estado_relato(
        relato_id: int, novo_estado: Optional[str] = None, encerrar_conversa: bool = False
    ) -> ServiceResult:
        """SD-02 e RF-16: Coordenação encaminha/resolve relato e/ou encerra conversa."""
        db = get_db()
        relato = db.execute(
            "SELECT * FROM relatos_problemas WHERE id = ?", (relato_id,)
        ).fetchone()
        if not relato:
            return ServiceResult(False, "Relatório não encontrado.")

        if novo_estado:
            if novo_estado not in ESTADOS_RELATO:
                return ServiceResult(False, "Estado de relato inválido.")
            db.execute(
                "UPDATE relatos_problemas SET estado = ? WHERE id = ?",
                (novo_estado, relato_id),
            )
            if novo_estado == "resolvido":
                # Se a sala estava marcada como 'com problema' e não há outro relato aberto, volta para 'fechada' ou 'livre'
                outros = db.execute(
                    "SELECT COUNT(*) FROM relatos_problemas WHERE sala_id = ? AND id != ? AND estado != 'resolvido'",
                    (relato["sala_id"], relato_id),
                ).fetchone()[0]
                if outros == 0:
                    db.execute(
                        "UPDATE salas SET status = 'livre' WHERE id = ? AND status = 'com problema'",
                        (relato["sala_id"],),
                    )

        if encerrar_conversa:
            db.execute(
                "UPDATE relatos_problemas SET conversa_encerrada = 1 WHERE id = ?",
                (relato_id,),
            )

        db.commit()
        return ServiceResult(True, f"Relato #{relato_id} atualizado com sucesso.")

    @staticmethod
    def contar_pendencias_monitor(monitor_id: int) -> int:
        """
        RNF-01: Conta relatos em andamento (não resolvidos) ou com conversa em aberto
        para exibir aviso visível ao monitor nas telas de relatório, comunicação e histórico.
        """
        db = get_db()
        return db.execute(
            """
            SELECT COUNT(*) FROM relatos_problemas
            WHERE monitor_id = ? AND (estado != 'resolvido' OR conversa_encerrada = 0)
            """,
            (monitor_id,),
        ).fetchone()[0]

    @staticmethod
    def arquivar_relatorios_do_dia() -> ServiceResult:
        """
        RF-19: Limpa a tela de relatório do dia, transferindo os dados para o histórico.
        Turnos ainda abertos ficam marcados como 'pendente' (P3 Figura 5).
        """
        db = get_db()
        # Turnos abertos viram pendentes ao arquivar
        res_turnos_pendentes = db.execute(
            "UPDATE turnos SET status = 'pendente', arquivado = 1 WHERE status = 'aberto' AND arquivado = 0"
        )
        res_turnos_enc = db.execute(
            "UPDATE turnos SET arquivado = 1 WHERE status IN ('encerrado', 'pendente') AND arquivado = 0"
        )
        db.execute("UPDATE emprestimos_kits SET arquivado = 1 WHERE arquivado = 0")
        db.execute("UPDATE fechamentos_sala SET arquivado = 1 WHERE arquivado = 0")
        db.execute("UPDATE achados_perdidos SET arquivado = 1 WHERE arquivado = 0")
        db.execute("UPDATE relatos_problemas SET arquivado = 1 WHERE arquivado = 0")
        db.commit()

        pendentes = res_turnos_pendentes.rowcount
        total_turnos = pendentes + res_turnos_enc.rowcount
        return ServiceResult(
            True,
            f"Arquivamento diário concluído (RF-19): {total_turnos} turno(s) movido(s) ao histórico ({pendentes} pendente(s) sem saída).",
        )
