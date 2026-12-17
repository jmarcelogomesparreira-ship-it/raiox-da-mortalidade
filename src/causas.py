"""Agrupamento das causas de morte (CID-10) usado em todo o projeto.

Cada óbito do SIM traz a causa básica (CAUSABAS), ex.: "I219" = infarto.
Aqui a gente transforma milhares de códigos em ~24 grupos que qualquer
pessoa entende, e junta os grupos em 9 grandes categorias para os gráficos.
"""

# (id, nome curto, categoria, regra)
# regra = lista de faixas (letra, de, até) sobre as 3 primeiras posições do código
GRUPOS = [
    ("infarto",      "Infarto e doenças do coração",   "circ",  [("I", 20, 25)]),
    ("avc",          "AVC (derrame)",                  "circ",  [("I", 60, 69)]),
    ("hipertensao",  "Pressão alta",                   "circ",  [("I", 10, 15)]),
    ("circ_outras",  "Outras do coração e circulação", "circ",  [("I", 0, 99)]),
    ("pulmao",       "Câncer de pulmão",               "cancer", [("C", 33, 34)]),
    ("mama",         "Câncer de mama",                 "cancer", [("C", 50, 50)]),
    ("prostata",     "Câncer de próstata",             "cancer", [("C", 61, 61)]),
    ("intestino",    "Câncer de intestino",            "cancer", [("C", 18, 21)]),
    ("estomago",     "Câncer de estômago",             "cancer", [("C", 16, 16)]),
    ("cancer_outros", "Outros cânceres",               "cancer", [("C", 0, 99), ("D", 0, 9), ("D", 37, 48)]),  # D10–D36 são tumores benignos: não entram
    ("pneumonia",    "Pneumonia e gripe",              "resp",  [("J", 9, 18)]),
    ("resp_outras",  "Enfisema, bronquite e outras respiratórias", "resp", [("J", 0, 99)]),
    ("covid",        "Covid-19",                       "infec", [("U", 7, 7), ("U", 9, 10)]),
    ("aids",         "HIV/aids",                       "infec", [("B", 20, 24)]),
    ("infec_outras", "Outras infecciosas",             "infec", [("A", 0, 99), ("B", 0, 99)]),
    ("diabetes",     "Diabetes",                       "metab", [("E", 10, 14)]),
    ("demencia",     "Alzheimer e demências",          "mente", [("F", 0, 3), ("G", 30, 30)]),
    ("alcool_drogas", "Álcool e drogas",               "mente", [("F", 10, 19), ("X", 40, 45)]),
    ("figado",       "Doenças do fígado",              "digest", [("K", 70, 77)]),
    ("rins",         "Doenças dos rins",               "outras", [("N", 0, 39)]),
    ("transito",     "Acidentes de trânsito",          "extern", [("V", 1, 89)]),
    ("homicidio",    "Homicídios",                     "extern", [("X", 85, 99), ("Y", 0, 9)]),
    ("suicidio",     "Suicídio",                       "extern", [("X", 60, 84)]),
    ("quedas",       "Quedas",                         "extern", [("W", 0, 19)]),
    ("afogamento",   "Afogamento",                     "extern", [("W", 65, 74)]),
    ("extern_outras", "Outros acidentes e violências", "extern", [("V", 0, 99), ("W", 0, 99), ("X", 0, 99), ("Y", 0, 99)]),
    ("digest_outras", "Outras do aparelho digestivo",  "digest", [("K", 0, 99)]),
    ("bebes",        "Bebês: parto, prematuridade e malformações", "outras", [("P", 0, 99), ("Q", 0, 99)]),
    ("maldefinida",  "Causa mal definida",             "mal",   [("R", 0, 99)]),
    ("outras",       "Outras causas",                  "outras", [("A", 0, 0)]),  # sobra
]

# Cores na ordem da paleta categórica validada para daltonismo (slots 1–7);
# o resto fica cinza. A cor acompanha a categoria, nunca a posição no ranking.
CATEGORIAS = {
    "circ":   ("Coração e circulação", "#257de0"),
    "cancer": ("Câncer", "#f47230"),
    "resp":   ("Respiratórias", "#00b894"),
    "extern": ("Acidentes e violências", "#f2a600"),
    "infec":  ("Infecciosas (inclui covid)", "#ee7fac"),
    "metab":  ("Diabetes", "#008a17"),
    "mente":  ("Demências, álcool e drogas", "#6a4ce2"),
    "digest": ("Aparelho digestivo", "#9a9a9a"),
    "outras": ("Outras causas", "#b5b5b5"),
    "mal":    ("Mal definidas", "#d6d6d6"),
}

IDS = [g[0] for g in GRUPOS]
IDX = {g: i for i, g in enumerate(IDS)}

# Faixas etárias (anos completos). 'ign' = idade ignorada.
FAIXAS = [
    ("0",     "Menos de 1 ano", 0, 0),
    ("1-4",   "1 a 4",   1, 4),
    ("5-14",  "5 a 14",  5, 14),
    ("15-29", "15 a 29", 15, 29),
    ("30-44", "30 a 44", 30, 44),
    ("45-59", "45 a 59", 45, 59),
    ("60-69", "60 a 69", 60, 69),
    ("70-79", "70 a 79", 70, 79),
    ("80+",   "80 ou mais", 80, 200),
]
FAIXA_IGN = len(FAIXAS)  # índice para idade ignorada


def classificar3(cod3: str, ano: int, cod4: str = "") -> int:
    """Recebe as 3 primeiras posições (ex. 'I21') e devolve o índice do grupo."""
    if not cod3 or len(cod3) < 3 or not cod3[1:3].isdigit():
        return IDX["outras"]
    letra, num = cod3[0].upper(), int(cod3[1:3])
    # Covid antes da U07 virar padrão: B34.2 (coronavírus) a partir de 2020
    if cod4.upper().startswith("B342") and ano >= 2020:
        return IDX["covid"]
    for i, (_, _, _, regras) in enumerate(GRUPOS):
        if GRUPOS[i][0] == "outras":
            continue
        for (l, de, ate) in regras:
            if letra == l and de <= num <= ate:
                return i
    return IDX["outras"]


def faixa_idade(anos: int) -> int:
    for i, (_, _, de, ate) in enumerate(FAIXAS):
        if de <= anos <= ate:
            return i
    return FAIXA_IGN
