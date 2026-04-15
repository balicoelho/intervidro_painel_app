"""
Classificação de bairros de Recife por zona geográfica.

Fonte oficial: Prefeitura do Recife — Regiões Político-Administrativas (RPAs).
Portal de Dados Abertos: dados.recife.pe.gov.br

Mapeamento:
  Zona Norte → RPA 2 (Norte) + RPA 3 (Noroeste)
  Zona Sul   → RPA 1 (Centro) + RPA 4 (Oeste) + RPA 5 (Sudoeste) + RPA 6 (Sul)
  Fora da RMR → cidade diferente de Recife / não identificada

Cidades da RMR classificadas por proximidade geográfica:
  Zona Norte → Olinda, Paulista, Abreu e Lima, Araçoiaba,
               Ilha de Itamaracá, Itapissuma, Camaragibe
  Zona Sul   → Jaboatão dos Guararapes, São Lourenço da Mata, Moreno
  Fora da RMR → demais municípios
"""

import unicodedata

ZONA_NORTE = "Zona Norte"
ZONA_SUL = "Zona Sul"
FORA_RMR = "Fora da RMR"


def _normalizar(texto: str) -> str:
    """
    Normaliza texto para comparação:
    - Remove acentos / diacríticos
    - Converte para minúsculas
    - Colapsa espaços múltiplos e remove bordas
    """
    sem_acentos = "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )
    return " ".join(sem_acentos.lower().split())


# ---------------------------------------------------------------------------
# As entradas abaixo são grafadas com acentos para facilitar leitura.
# _normalizar() é aplicado a TODAS elas ao construir o dicionário de lookup,
# portanto a comparação é sempre feita sem acentos e sem distinção de maiúsculas.
# ---------------------------------------------------------------------------

# RPA 2 — Norte  →  Zona Norte
_BAIRROS_RPA2 = {
    "Água Fria", "Alto do Mandu", "Arruda", "Beberibe",
    "Bomba do Hemetério", "Brejo da Guabiraba", "Brejo de Beberibe",
    "Campina do Barreto", "Casa Amarela", "Dois Unidos", "Fundão",
    "Graciliano Ramos", "Guabiraba", "Hipódromo",
    "Jardim São Paulo", "Linha do Tiro", "Mangabeira",
    "Morro da Conceição", "Morro Doce", "Nova Descoberta",
    "Passarinho", "Pau Figueira", "Porto da Madeira", "Prata",
    "Santos Dumont", "Terezinha", "Torreão",
    "Vasco da Gama", "Vaz Ginkel", "Zumbi",
}

# RPA 3 — Noroeste  →  Zona Norte
_BAIRROS_RPA3 = {
    "Aflitos", "Apipucos", "Campo Grande", "Casa Forte",
    "Derby", "Dois Irmãos", "Encruzilhada", "Espinheiro",
    "Graças", "Jaqueira", "Macaxeira", "Monteiro",
    "Parnamirim", "Poço da Panela", "Rosarinho", "Santana",
    "Tamarineira",
}

# RPA 1 — Centro  →  Zona Sul
_BAIRROS_RPA1 = {
    "Boa Vista", "Cabanga", "Coelhos", "Ilha Joana Bezerra",
    "Paissandu", "Recife",
    "Santo Amaro", "Santo Antônio", "São José", "Soledade",
}

# RPA 4 — Oeste  →  Zona Sul
_BAIRROS_RPA4 = {
    "Afogados", "Areias", "Barro", "Bongi", "Caçote",
    "Caxangá", "Córrego do Jenipapo",
    "Engenho do Meio", "Estância", "Iputinga",
    "Madalena", "Mustardinha", "Prado", "Roda de Fogo",
    "San Martin", "Sancho", "Tejipió", "Torre", "Torrões", "Totó",
}

# RPA 5 — Sudoeste  →  Zona Sul
_BAIRROS_RPA5 = {
    "Cohab", "Ibura", "Jordão",
}

# RPA 6 — Sul  →  Zona Sul
_BAIRROS_RPA6 = {
    "Boa Viagem", "Brasília Teimosa",
    "Cidade Universitária", "Ilha do Leite", "Ilha do Retiro",
    "Imbiribeira", "Ipsep", "Pina", "Poço", "Setúbal",
    "Universitário",
}

# ---------------------------------------------------------------------------
# Lookup bairro → zona  (chaves normalizadas em tempo de importação)
# ---------------------------------------------------------------------------
_MAPA_BAIRRO: dict[str, str] = {}

for _b in _BAIRROS_RPA2 | _BAIRROS_RPA3:
    _MAPA_BAIRRO[_normalizar(_b)] = ZONA_NORTE

for _b in _BAIRROS_RPA1 | _BAIRROS_RPA4 | _BAIRROS_RPA5 | _BAIRROS_RPA6:
    _MAPA_BAIRRO[_normalizar(_b)] = ZONA_SUL

# ---------------------------------------------------------------------------
# Cidades da RMR (exceto Recife) classificadas por proximidade
# ---------------------------------------------------------------------------
_CIDADES_RMR_NORTE = {
    "Olinda", "Paulista", "Abreu e Lima", "Araçoiaba",
    "Ilha de Itamaracá", "Itapissuma", "Camaragibe",
}

_CIDADES_RMR_SUL = {
    "Jaboatão dos Guararapes",
    "São Lourenço da Mata",
    "Moreno",
}

_MAPA_CIDADE_RMR: dict[str, str] = {}
for _c in _CIDADES_RMR_NORTE:
    _MAPA_CIDADE_RMR[_normalizar(_c)] = ZONA_NORTE
for _c in _CIDADES_RMR_SUL:
    _MAPA_CIDADE_RMR[_normalizar(_c)] = ZONA_SUL


# ---------------------------------------------------------------------------
# Função pública
# ---------------------------------------------------------------------------

def classificar_zona(bairro: str | None, cidade: str | None) -> str:
    """
    Classifica um endereço em Zona Norte, Zona Sul ou Fora da RMR.

    A comparação é sempre feita sem distinção de maiúsculas/minúsculas
    e sem acentos — independentemente de como o texto chega da API.

    Regras (por ordem de prioridade):
    1. Se a cidade for Recife → classifica pelo bairro.
    2. Se a cidade for outro município da RMR → classifica pela cidade.
    3. Caso contrário → Fora da RMR.
    """
    cidade_norm = _normalizar(cidade or "")
    bairro_norm = _normalizar(bairro or "")

    # Prioridade 1: bairro explícito sempre vence.
    zona_bairro = _MAPA_BAIRRO.get(bairro_norm)
    if zona_bairro:
        return zona_bairro

    # Fallback importante: alguns cadastros chegam com o bairro no campo cidade
    # (ex.: cidade="CASA AMARELA"). Nesses casos, classifica pelo mapa de bairros.
    zona_cidade_como_bairro = _MAPA_BAIRRO.get(cidade_norm)
    if zona_cidade_como_bairro:
        return zona_cidade_como_bairro

    if cidade_norm == "recife":
        return FORA_RMR

    zona_rmr = _MAPA_CIDADE_RMR.get(cidade_norm)
    if zona_rmr:
        return zona_rmr

    return FORA_RMR
