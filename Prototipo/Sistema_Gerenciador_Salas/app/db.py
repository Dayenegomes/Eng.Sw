"""
Camada de Persistência / Repositório de Dados (P3 - Seção 6 e 7).
Usa SQLite interno para centralizar registros de usuários, setores, salas,
cronograma, ocupações, turnos, empréstimos de kits, fechamentos, achados e relatos.
"""

import sqlite3
from datetime import datetime
from flask import current_app, g
from werkzeug.security import generate_password_hash


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    nome TEXT NOT NULL,
    papel TEXT NOT NULL CHECK(papel IN ('mantenedor', 'coordenador', 'monitor', 'professor')),
    senha_hash TEXT,
    ativo INTEGER NOT NULL DEFAULT 1,
    criado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS config_semestre (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    semestre TEXT NOT NULL UNIQUE,
    qtd_monitores INTEGER NOT NULL CHECK(qtd_monitores >= 0),
    atualizado_por INTEGER,
    atualizado_em TEXT NOT NULL,
    FOREIGN KEY (atualizado_por) REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS setores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    identificador TEXT NOT NULL UNIQUE,
    blocos TEXT NOT NULL,
    qtd_kits INTEGER NOT NULL DEFAULT 10 CHECK(qtd_kits >= 0),
    monitor_id INTEGER UNIQUE,
    FOREIGN KEY (monitor_id) REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS rotatividade_monitores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    monitor_id INTEGER NOT NULL,
    setor_id INTEGER NOT NULL,
    data_inicio TEXT NOT NULL,
    data_fim TEXT,
    registrado_por INTEGER NOT NULL,
    FOREIGN KEY (monitor_id) REFERENCES usuarios(id),
    FOREIGN KEY (setor_id) REFERENCES setores(id),
    FOREIGN KEY (registrado_por) REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS salas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    identificador TEXT NOT NULL UNIQUE,
    localizacao TEXT NOT NULL,
    setor_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'livre' CHECK(status IN ('livre', 'ocupada', 'fechada', 'com problema')),
    FOREIGN KEY (setor_id) REFERENCES setores(id)
);

CREATE TABLE IF NOT EXISTS cronograma (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    semestre TEXT NOT NULL,
    disciplina TEXT NOT NULL,
    professor_nome TEXT NOT NULL,
    sala_id INTEGER NOT NULL,
    dia_semana TEXT NOT NULL,
    hora_inicio TEXT NOT NULL,
    hora_fim TEXT NOT NULL,
    criado_por INTEGER,
    criado_em TEXT NOT NULL,
    FOREIGN KEY (sala_id) REFERENCES salas(id),
    FOREIGN KEY (criado_por) REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS turnos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    monitor_id INTEGER NOT NULL,
    setor_id INTEGER NOT NULL,
    data TEXT NOT NULL,
    hora_entrada TEXT NOT NULL,
    hora_saida TEXT,
    status TEXT NOT NULL DEFAULT 'aberto' CHECK(status IN ('aberto', 'encerrado', 'pendente')),
    chaves_recebidas TEXT NOT NULL,
    chaves_devolvidas TEXT,
    contagem_entrada INTEGER NOT NULL CHECK(contagem_entrada >= 0),
    contagem_saida INTEGER,
    justificativa_saida TEXT,
    observacao_entrada TEXT,
    arquivado INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (monitor_id) REFERENCES usuarios(id),
    FOREIGN KEY (setor_id) REFERENCES setores(id)
);

CREATE TABLE IF NOT EXISTS ocupacoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sala_id INTEGER NOT NULL,
    professor TEXT NOT NULL,
    monitor_id INTEGER NOT NULL,
    turno_id INTEGER,
    horario_inicio TEXT NOT NULL,
    horario_fim TEXT,
    estado TEXT NOT NULL CHECK(estado IN (
        'EmAnalise', 'RegistradaOcupada', 'Encerrada',
        'Recusada', 'Cancelada', 'FalhaNoRegistro'
    )),
    motivo TEXT,
    criado_em TEXT NOT NULL,
    encerrado_em TEXT,
    FOREIGN KEY (sala_id) REFERENCES salas(id),
    FOREIGN KEY (monitor_id) REFERENCES usuarios(id),
    FOREIGN KEY (turno_id) REFERENCES turnos(id)
);

CREATE TABLE IF NOT EXISTS emprestimos_kits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    turno_id INTEGER NOT NULL,
    monitor_id INTEGER NOT NULL,
    professor TEXT NOT NULL,
    sala_id INTEGER NOT NULL,
    estado TEXT NOT NULL DEFAULT 'emprestado' CHECK(estado IN ('emprestado', 'devolvido')),
    data_hora_emprestimo TEXT NOT NULL,
    data_hora_devolucao TEXT,
    notas TEXT,
    arquivado INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (turno_id) REFERENCES turnos(id),
    FOREIGN KEY (monitor_id) REFERENCES usuarios(id),
    FOREIGN KEY (sala_id) REFERENCES salas(id)
);

CREATE TABLE IF NOT EXISTS fechamentos_sala (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    turno_id INTEGER NOT NULL,
    sala_id INTEGER NOT NULL,
    monitor_id INTEGER NOT NULL,
    professor_na_sala INTEGER NOT NULL,
    ar_ligado INTEGER NOT NULL,
    datashow_ligado INTEGER NOT NULL,
    alunos_sem_professor INTEGER NOT NULL DEFAULT 0,
    observacao TEXT,
    data_hora TEXT NOT NULL,
    arquivado INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (turno_id) REFERENCES turnos(id),
    FOREIGN KEY (sala_id) REFERENCES salas(id),
    FOREIGN KEY (monitor_id) REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS achados_perdidos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    turno_id INTEGER NOT NULL,
    sala_id INTEGER NOT NULL,
    monitor_id INTEGER NOT NULL,
    descricao TEXT NOT NULL,
    objeto_valor INTEGER NOT NULL DEFAULT 0,
    estado TEXT NOT NULL DEFAULT 'guardado' CHECK(estado IN ('guardado', 'devolvido')),
    data_hora TEXT NOT NULL,
    arquivado INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (turno_id) REFERENCES turnos(id),
    FOREIGN KEY (sala_id) REFERENCES salas(id),
    FOREIGN KEY (monitor_id) REFERENCES usuarios(id)
);

CREATE TABLE IF NOT EXISTS relatos_problemas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sala_id INTEGER NOT NULL,
    monitor_id INTEGER NOT NULL,
    turno_id INTEGER,
    tipo TEXT NOT NULL,
    descricao TEXT NOT NULL,
    prioridade TEXT NOT NULL DEFAULT 'media' CHECK(prioridade IN ('baixa', 'media', 'alta')),
    estado TEXT NOT NULL DEFAULT 'aberto' CHECK(estado IN ('aberto', 'encaminhado', 'resolvido')),
    conversa_encerrada INTEGER NOT NULL DEFAULT 0,
    data_hora TEXT NOT NULL,
    arquivado INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (sala_id) REFERENCES salas(id),
    FOREIGN KEY (monitor_id) REFERENCES usuarios(id),
    FOREIGN KEY (turno_id) REFERENCES turnos(id)
);

CREATE TABLE IF NOT EXISTS mensagens_relato (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    relato_id INTEGER NOT NULL,
    autor_id INTEGER NOT NULL,
    autor_papel TEXT NOT NULL,
    texto TEXT NOT NULL,
    data_hora TEXT NOT NULL,
    FOREIGN KEY (relato_id) REFERENCES relatos_problemas(id),
    FOREIGN KEY (autor_id) REFERENCES usuarios(id)
);
"""


def get_db() -> sqlite3.Connection:
    """Retorna a conexão SQLite vinculada ao contexto da requisição atual."""
    if "db" not in g:
        db = sqlite3.connect(
            current_app.config["DATABASE"],
            detect_types=sqlite3.PARSE_DECLTYPES,
        )
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        g.db = db
    return g.db


def close_db(e=None) -> None:
    """Fecha a conexão SQLite ao final da requisição."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(seed: bool = True) -> None:
    """Cria as tabelas do banco e opcionalmente insere dados iniciais de demonstração."""
    db = get_db()
    db.executescript(SCHEMA_SQL)
    if seed:
        _seed_initial_data(db)
    db.commit()


def _seed_initial_data(db: sqlite3.Connection) -> None:
    """Popula o banco apenas se ainda não houver usuários cadastrados."""
    count = db.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]
    if count > 0:
        return

    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    hoje = datetime.now().strftime("%Y-%m-%d")

    # 1. Usuários iniciais para os 4 papéis (RNF-02)
    usuarios = [
        ("mantenedor", "Admin Mantenedor PROAD", "mantenedor", generate_password_hash("1234"), 1, agora),
        ("coord.victor", "Coord. Victor (Coordenação)", "coordenador", generate_password_hash("1234"), 1, agora),
        ("monitor.ana", "Ana Paula (Monitora Setor 01)", "monitor", generate_password_hash("1234"), 1, agora),
        ("monitor.lucas", "Lucas Silva (Monitor Setor 02)", "monitor", generate_password_hash("1234"), 1, agora),
        ("prof.carlos", "Prof. Carlos Alberto", "professor", generate_password_hash("1234"), 1, agora),
    ]
    db.executemany(
        "INSERT INTO usuarios (username, nome, papel, senha_hash, ativo, criado_em) VALUES (?, ?, ?, ?, ?, ?)",
        usuarios,
    )

    mant_id = db.execute("SELECT id FROM usuarios WHERE username = 'mantenedor'").fetchone()["id"]
    coord_id = db.execute("SELECT id FROM usuarios WHERE username = 'coord.victor'").fetchone()["id"]
    mon_ana_id = db.execute("SELECT id FROM usuarios WHERE username = 'monitor.ana'").fetchone()["id"]
    mon_lucas_id = db.execute("SELECT id FROM usuarios WHERE username = 'monitor.lucas'").fetchone()["id"]

    # 2. Configuração de monitores por semestre (RF-10)
    db.execute(
        "INSERT INTO config_semestre (semestre, qtd_monitores, atualizado_por, atualizado_em) VALUES (?, ?, ?, ?)",
        ("2026.4", 6, mant_id, agora),
    )

    # 3. Setores (cada setor agrupa 10 a 12 salas, em até 2 blocos - P3 Seção 4.1)
    db.execute(
        "INSERT INTO setores (identificador, blocos, qtd_kits, monitor_id) VALUES (?, ?, ?, ?)",
        ("Setor 01", "Bloco AP / Bloco ITEC-A", 10, mon_ana_id),
    )
    db.execute(
        "INSERT INTO setores (identificador, blocos, qtd_kits, monitor_id) VALUES (?, ?, ?, ?)",
        ("Setor 02", "Bloco ITEC-B", 8, mon_lucas_id),
    )

    setor1_id = db.execute("SELECT id FROM setores WHERE identificador = 'Setor 01'").fetchone()["id"]
    setor2_id = db.execute("SELECT id FROM setores WHERE identificador = 'Setor 02'").fetchone()["id"]

    db.execute(
        "INSERT INTO rotatividade_monitores (monitor_id, setor_id, data_inicio, registrado_por) VALUES (?, ?, ?, ?)",
        (mon_ana_id, setor1_id, hoje, coord_id),
    )
    db.execute(
        "INSERT INTO rotatividade_monitores (monitor_id, setor_id, data_inicio, registrado_por) VALUES (?, ?, ?, ?)",
        (mon_lucas_id, setor2_id, hoje, coord_id),
    )

    # 4. Salas (Setor 01 com 10 salas AP-01..AP-10; Setor 02 com AP-19..AP-22)
    salas_setor1 = [
        (f"AP-{i:02d}", "Bloco AP - Térreo" if i <= 5 else "Bloco ITEC-A - 1º Andar", setor1_id, "livre")
        for i in range(1, 11)
    ]
    salas_setor2 = [
        (f"AP-{i:02d}", "Bloco ITEC-B - Térreo", setor2_id, "livre")
        for i in range(19, 23)
    ]
    db.executemany(
        "INSERT INTO salas (identificador, localizacao, setor_id, status) VALUES (?, ?, ?, ?)",
        salas_setor1 + salas_setor2,
    )

    ap03_id = db.execute("SELECT id FROM salas WHERE identificador = 'AP-03'").fetchone()["id"]
    ap05_id = db.execute("SELECT id FROM salas WHERE identificador = 'AP-05'").fetchone()["id"]
    ap20_id = db.execute("SELECT id FROM salas WHERE identificador = 'AP-20'").fetchone()["id"]

    # 5. Cronograma inicial (RF-01 / HU-01)
    alocacoes = [
        ("2026.4", "Física I", "Prof. Carlos Alberto", ap03_id, "Quarta", "08:00", "10:00", coord_id, agora),
        ("2026.4", "Engenharia de Software", "Prof. Victor Ferreira", ap05_id, "Terça", "10:00", "12:00", coord_id, agora),
        ("2026.4", "Algoritmos e Programação", "Prof. Mariana Costa", ap20_id, "Segunda", "14:00", "16:00", coord_id, agora),
    ]
    db.executemany(
        """
        INSERT INTO cronograma
            (semestre, disciplina, professor_nome, sala_id, dia_semana, hora_inicio, hora_fim, criado_por, criado_em)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        alocacoes,
    )
