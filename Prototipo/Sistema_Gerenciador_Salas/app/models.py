"""
Modelos de domínio do Sistema Gerenciador de Salas (baseados no P3 - Seção 4).
Representam as entidades do diagrama de classes consolidado e suas constantes de estado.
"""

from dataclasses import dataclass
from typing import Optional


# Papéis de usuário previstos no P2 (RNF-02) e P3 (Seção 1)
PAPEIS_VALIDOS = ("mantenedor", "coordenador", "monitor", "professor")

# Status operacionais de Sala (P3 - Seção 4.2: Glossário -> modelo)
STATUS_SALA = ("livre", "ocupada", "fechada", "com problema")

# Estados da Máquina de Estados de Ocupacao (P3 - Seção 5, Figura 6)
ESTADOS_OCUPACAO = (
    "EmAnalise",
    "RegistradaOcupada",
    "Encerrada",
    "Recusada",
    "Cancelada",
    "FalhaNoRegistro",
)

# Estados de RelatoProblema (P3 - Seção 3.2 e Figura 5)
ESTADOS_RELATO = ("aberto", "encaminhado", "resolvido")

# Tipos e prioridades de problema técnico (RF-15, P-07)
TIPOS_PROBLEMA = (
    "Ar-condicionado",
    "Datashow",
    "Iluminação / Elétrica",
    "Limpeza",
    "Chave / Fechadura",
    "Mobiliário",
    "Outro",
)
PRIORIDADES_PROBLEMA = ("baixa", "media", "alta")

# Dias da semana para o cronograma (RF-01, RF-04)
DIAS_SEMANA = (
    "Segunda",
    "Terça",
    "Quarta",
    "Quinta",
    "Sexta",
    "Sábado",
)


@dataclass
class Usuario:
    id: int
    username: str
    nome: str
    papel: str
    ativo: bool


@dataclass
class Setor:
    id: int
    identificador: str
    blocos: str
    qtd_kits: int
    monitor_id: Optional[int] = None
    monitor_nome: Optional[str] = None


@dataclass
class Sala:
    id: int
    identificador: str
    localizacao: str
    setor_id: int
    status: str


@dataclass
class Turno:
    id: int
    monitor_id: int
    setor_id: int
    data: str
    hora_entrada: str
    hora_saida: Optional[str]
    status: str  # aberto | encerrado | pendente
    chaves_recebidas: str
    chaves_devolvidas: Optional[str]
    contagem_entrada: int
    contagem_saida: Optional[int]
    justificativa_saida: Optional[str] = None
    arquivado: int = 0


@dataclass
class Ocupacao:
    id: int
    sala_id: int
    professor: str
    monitor_id: int
    horario_inicio: str
    horario_fim: Optional[str]
    estado: str
    motivo: Optional[str] = None


@dataclass
class RelatoProblema:
    id: int
    sala_id: int
    monitor_id: int
    tipo: str
    descricao: str
    prioridade: str
    estado: str
    data_hora: str
    conversa_encerrada: int = 0
    arquivado: int = 0


@dataclass
class EmprestimoKit:
    id: int
    turno_id: int
    monitor_id: int
    professor: str
    sala_id: int
    estado: str  # emprestado | devolvido
    data_hora_emprestimo: str
    data_hora_devolucao: Optional[str] = None
    notas: Optional[str] = None
    arquivado: int = 0
