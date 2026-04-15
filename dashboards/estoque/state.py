"""Estado em memória do dashboard de estoque."""

from dataclasses import dataclass, field
from threading import Lock
from typing import Any

from dashboards.time_utils import format_datetime_recife, now_recife


@dataclass
class EstadoDashboard:
    lock: Lock = field(default_factory=Lock)
    itens: list[dict[str, Any]] = field(default_factory=list)
    total_produtos: int = 0
    total_bloqueados: int = 0
    data_posicao: str = ""
    ultima_atualizacao: str | None = None
    atualizando: bool = False
    erro: str | None = None

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {
                "itens": self.itens,
                "total_produtos": self.total_produtos,
                "total_bloqueados": self.total_bloqueados,
                "data_posicao": self.data_posicao,
                "ultima_atualizacao": self.ultima_atualizacao,
                "atualizando": self.atualizando,
                "erro": self.erro,
            }

    def tentar_iniciar_atualizacao(self) -> bool:
        with self.lock:
            if self.atualizando:
                return False
            self.atualizando = True
            return True

    def finalizar_atualizacao_sucesso(self, dados: dict[str, Any]) -> None:
        with self.lock:
            self.itens = dados["itens"]
            self.total_produtos = dados["total_produtos"]
            self.total_bloqueados = dados["total_bloqueados"]
            self.data_posicao = dados["data_posicao"]
            self.ultima_atualizacao = format_datetime_recife(now_recife())
            self.atualizando = False
            self.erro = None

    def finalizar_atualizacao_erro(self, erro: str) -> None:
        with self.lock:
            self.atualizando = False
            self.erro = erro
