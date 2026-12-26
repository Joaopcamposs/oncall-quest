"""Categorias fixas de revisão e constantes da regra de pontuação."""

from dataclasses import dataclass
from enum import StrEnum


class CategoryId(StrEnum):
    """Identificadores estáveis das categorias aceitas em qualquer PR."""

    CONCURRENCY = "concurrency"
    TRANSACTION = "transaction"
    QUERY_PERFORMANCE = "query_performance"
    AUTH_AND_LEAK = "auth_and_leak"
    INJECTION_INPUT = "injection_input"
    ERROR_HANDLING = "error_handling"
    IDEMPOTENCY = "idempotency"
    RESOURCES_LIMITS = "resources_limits"
    DATE_TIMEZONE = "date_timezone"
    MONEY_ROUNDING = "money_rounding"
    STALE_CACHE = "stale_cache"
    CONTRACT_COMPAT = "contract_compat"
    BUSINESS_LOGIC = "business_logic"


@dataclass(frozen=True, slots=True)
class CategoryDefinition:
    """Rótulo e explicação (incluindo fronteiras com vizinhas) de uma categoria."""

    id: CategoryId
    label: str
    description: str


@dataclass(frozen=True, slots=True)
class GradeThreshold:
    """Faixa mínima de pontos para cada conceito final."""

    grade: str
    min_score: int


@dataclass(frozen=True, slots=True)
class ScoringRules:
    """Parâmetros públicos da pontuação, exibidos ao jogador antes do envio."""

    total_issue_points: int = 100
    wrong_category_factor: float = 0.5
    false_positive_penalty: int = 10
    duplicate_wrong_after_hit_penalty: int = 10
    approve_with_severe_penalty: int = 20
    min_score: int = 0
    max_comments: int = 20
    line_tolerance: int = 3
    grades: tuple[GradeThreshold, ...] = (
        GradeThreshold(grade="S", min_score=90),
        GradeThreshold(grade="A", min_score=75),
        GradeThreshold(grade="B", min_score=55),
        GradeThreshold(grade="C", min_score=0),
    )


DEFAULT_SCORING_RULES = ScoringRules()

CATEGORIES: tuple[CategoryDefinition, ...] = (
    CategoryDefinition(
        id=CategoryId.CONCURRENCY,
        label="Concorrência",
        description=(
            "Execução paralela interferindo no mesmo estado compartilhado, como duas "
            "reservas pegando o mesmo assento de show ou edição simultânea de um mesmo "
            "rascunho sobrescrevendo alterações. Se o problema for atomicidade ou ordem "
            "com I/O externo, use Transação e consistência."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.TRANSACTION,
        label="Transação e consistência",
        description=(
            "Escopo ou fronteira transacional inadequados, como transferência interna "
            "gravada pela metade, status atualizado sem o registro de auditoria "
            "correspondente ou lock retido durante geração de PDF. Se o foco for "
            "disputa paralela no mesmo registro, use Concorrência."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.QUERY_PERFORMANCE,
        label="Consulta ineficiente",
        description=(
            "Acesso ao banco mais caro que o necessário, como filtro em coluna sem índice "
            "na auditoria ou leitura repetida de métricas para montar um painel. Se o "
            "risco for memória, conexões ou tamanho de resposta, use Recursos e limites."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.AUTH_AND_LEAK,
        label="Autorização e vazamento de dados",
        description=(
            "Falha no controle de acesso ou exposição indevida de informação, como "
            "exportação de relatório sem conferir tenant ou credencial devolvida em JSON. "
            "Se o problema vier de entrada maliciosa em comando ou parser, use Injeção."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.INJECTION_INPUT,
        label="Injeção e entrada não confiável",
        description=(
            "Dados externos usados sem validação ou escape, como comando shell montado "
            "com nome de arquivo ou template HTML renderizado cru. Se o foco for "
            "permissão de leitura ou campo confidencial na resposta, use Autorização e "
            "vazamento de dados."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.ERROR_HANDLING,
        label="Tratamento de erro",
        description=(
            "Falha mascarada ou propagada de forma errada, como bloco catch devolvendo "
            "lista vazia na queda de um serviço ou retry infinito em erro 400. Se o "
            "foco for operação repetida gerando efeito duplo, use Idempotência."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.IDEMPOTENCY,
        label="Idempotência e repetição",
        description=(
            "Execução duplicada de uma mesma solicitação ou mensagem, como reenvio de "
            "matrícula criando duas inscrições ou fila somando pontos de fidelidade "
            "duas vezes. Se o erro estiver em esconder falhas, use Tratamento de erro."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.RESOURCES_LIMITS,
        label="Recursos e limites",
        description=(
            "Consumo sem cota ou ciclo de vida aberto, como upload de anexo sem tamanho "
            "máximo, CSV inteiro carregado em RAM ou cliente HTTP sem timeout. Se o "
            "gargalo for SQL caro ou repetitivo, use Consulta ineficiente."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.DATE_TIMEZONE,
        label="Data e fuso",
        description=(
            "Manipulação temporal inconsistente, como vencimento de boleto mudando de dia "
            "por fuso ou janela mensal ignorando horário de verão. Se a divergência for "
            "numérica em valores monetários, use Dinheiro e arredondamento."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.MONEY_ROUNDING,
        label="Dinheiro e arredondamento",
        description=(
            "Representação ou precisão incorreta de valores monetários, como imposto em "
            "ponto flutuante na folha de pagamento ou parcelas de anuidade perdendo "
            "centavos. Se o erro estiver na regra do domínio em si, use Lógica de negócio."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.STALE_CACHE,
        label="Cache desatualizado",
        description=(
            "Dados em cache divergindo da fonte principal, como permissão de usuário "
            "desligado mantida em memória ou chave sem escopo misturando catálogos. Se "
            "não houver camada de cache envolvida, use Transação ou Concorrência."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.CONTRACT_COMPAT,
        label="Contrato e compatibilidade",
        description=(
            "Mudança incompatível na interface pública, como troca de string para inteiro "
            "em SDK ou remoção de campo lido por consumidores de um tópico. Se a "
            "interface externa não mudou, use Lógica de negócio."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.BUSINESS_LOGIC,
        label="Lógica de negócio",
        description=(
            "Especificação do domínio aplicada de modo incorreto, como carência de multa "
            "invertida ou benefício liberado para conta suspensa. Se o defeito vier de "
            "arredondamento ou mudança de formato público, use a categoria específica."
        ),
    ),
)

CATEGORY_MAP: dict[CategoryId, CategoryDefinition] = {item.id: item for item in CATEGORIES}


class CategoryCatalog:
    """Acesso somente leitura às categorias fixas e às regras de pontuação."""

    @staticmethod
    def all() -> tuple[CategoryDefinition, ...]:
        """Lista ordenada das categorias disponíveis."""
        return CATEGORIES

    @staticmethod
    def label(category_id: CategoryId) -> str:
        """Rótulo em português da categoria."""
        return CATEGORY_MAP[category_id].label

    @staticmethod
    def exists(raw_value: str) -> bool:
        """Indica se o identificador corresponde a uma categoria conhecida."""
        return raw_value in {item.value for item in CategoryId}

    @staticmethod
    def rules() -> ScoringRules:
        """Regras de pontuação vigentes."""
        return DEFAULT_SCORING_RULES
