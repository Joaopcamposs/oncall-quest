"""Provedores de sessão Postgres (primário e réplica de leitura)."""

from sqlalchemy.orm import Session


def get_session() -> Session:
    """Abre sessão no nó primário (Postgres READ COMMITTED).

    Pool de 8 conexões por réplica, `statement_timeout` de 5 s e `lock_timeout`
    de 2 s. Toda escrita e leitura que exige consistência imediata deve usar
    esta sessão.
    """
    raise NotImplementedError("Configurado na aplicação principal.")


def get_read_session() -> Session:
    """Abre sessão na réplica assíncrona de leitura.

    Atraso típico de replicação entre 500 ms e 3 s (picos de até 10 s durante
    lotes noturnos). Indicada para relatórios e telas históricas que toleram
    leitura eventualmente consistente. Credencial configurada como read-only.
    """
    raise NotImplementedError("Configurado na aplicação principal.")
