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
            "Condição de corrida, falta de trava ou checar-e-agir em paralelo entre requisições "
            "ou réplicas. Se o foco for atomicidade entre escritas ou chamada externa dentro da "
            "transação, use Transação e consistência."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.TRANSACTION,
        label="Transação e consistência",
        description=(
            "Escrita parcial sem atomicidade, chamada externa segurando a transação aberta ou "
            "efeito externo disparado antes do commit. Se o foco for duas requisições alterando "
            "o mesmo dado ao mesmo tempo, use Concorrência."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.QUERY_PERFORMANCE,
        label="Consulta ineficiente",
        description=(
            "Consulta dentro de laço (N+1), varredura sem filtro ou busca repetida no banco. "
            "Se o problema for paginação sem teto, memória, pool ou falta de timeout, use "
            "Recursos e limites."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.AUTH_AND_LEAK,
        label="Autorização e vazamento de dados",
        description=(
            "Acesso a recurso de outro usuário, checagem de dono ausente ou exposição de campo "
            "interno na resposta. Se o risco vier de entrada maliciosa em query ou comando, use "
            "Injeção e entrada não confiável."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.INJECTION_INPUT,
        label="Injeção e entrada não confiável",
        description=(
            "SQL, comando ou template montado com texto do usuário, ou confiança cega em payload "
            "externo. Se o problema for permissão de acesso ou campo vazado na resposta, use "
            "Autorização e vazamento de dados."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.ERROR_HANDLING,
        label="Tratamento de erro",
        description=(
            "Exceção engolida, resposta 2xx para falha real ou status HTTP que esconde o erro "
            "de quem chama. Se o foco for evento ou requisição repetida gerando efeito duplo, "
            "use Idempotência e repetição."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.IDEMPOTENCY,
        label="Idempotência e repetição",
        description=(
            "Reenvio do cliente ou webhook duplicado gerando pedido, cobrança ou crédito "
            "repetido. Se o erro estiver em engolir falha ou responder sucesso no erro, use "
            "Tratamento de erro."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.RESOURCES_LIMITS,
        label="Recursos e limites",
        description=(
            "Paginação sem teto, leitura sem limite de tamanho, conexão sem fechamento ou "
            "chamada externa sem timeout. Se o problema for excesso de consultas equivalentes "
            "num laço, use Consulta ineficiente."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.DATE_TIMEZONE,
        label="Data e fuso",
        description=(
            "Data sem fuso (naive), corte de dia em UTC quando a regra exige horário local ou "
            "conversão errada de fuso. Se o erro estiver em centavos ou arredondamento, use "
            "Dinheiro e arredondamento."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.MONEY_ROUNDING,
        label="Dinheiro e arredondamento",
        description=(
            "Cálculo monetário em float, perda de centavos ou regra de arredondamento "
            "incorreta. Se o valor estiver exato mas a regra do negócio for aplicada errada "
            "(como estorno total no lugar de parcial), use Lógica de negócio."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.STALE_CACHE,
        label="Cache desatualizado",
        description=(
            "Invalidação antes do commit, chave sem escopo ou leitura repovoando cache com "
            "estado antigo. Se não houver cache envolvido no trecho, use Transação e "
            "consistência ou Concorrência."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.CONTRACT_COMPAT,
        label="Contrato e compatibilidade",
        description=(
            "Remoção ou renomeação de campo JSON, troca de tipo ou mudança de formato que "
            "quebra clientes antigos em produção. Se o contrato externo continuar igual, use "
            "Lógica de negócio."
        ),
    ),
    CategoryDefinition(
        id=CategoryId.BUSINESS_LOGIC,
        label="Lógica de negócio",
        description=(
            "Regra do domínio aplicada errado, caso de borda omitido ou cálculo que viola a "
            "especificação. Se o erro vier de float/arredondamento ou quebra de formato da API, "
            "use a categoria específica."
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
