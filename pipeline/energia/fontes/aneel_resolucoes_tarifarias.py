"""Leitura das resoluções tarifárias da ANEEL anteriores a 2010 (PDF do CEDOC) para a tarifa
B1 residencial convencional.

Contexto: o CSV de dados abertos (tarifas homologadas) só cobre vigências desde fev/2010.
Antes disso a tarifa de cada distribuidora está nas resoluções que homologam reajustes e
revisões. Este módulo lê o texto dessas resoluções (pdftotext -layout) e devolve, para cada
quadro com a linha "B1-RESIDENCIAL", o anexo, os valores (total, TUSD, TE em R$/MWh), a
vigência declarada nos artigos e duas marcas que mudam o conceito do número:

- RTE: até cerca de 2009 a tarifa B1 publicada pode incluir a Recomposição Tarifária
  Extraordinária (Lei 10.438/2002), em anexo próprio marcado "( 2,9 % )". O valor sem RTE
  é o total dividido por 1 + percentual.
- PIS/COFINS: até 30/06/2005 as tarifas homologadas embutiam as alíquotas do PIS/PASEP e
  da COFINS; a partir de 01/07/2005 o repasse passou a ser feito fora da tarifa, como o
  ICMS (REH 107/2005, art. 4º e art. 9º, COELBA). O valor anterior não é comparável sem ajuste.

Classificação de cada anexo, pelos artigos:
- "aplicacao": tarifa em vigor num período (equivale à tarifa de aplicação do CSV).
- "base_economica": "somente o reajuste" ou "base de cálculos tarifários subsequentes".
- "base_sem_vigencia": a resolução homologa a tabela só como base para o processo seguinte
  (ex.: resultado definitivo de revisão, REH 891/2009, LIGHT).
- "aplicacao_sistema_isolado": tarifa em vigor só para os consumidores do Sistema Isolado
  (ex.: CEMAT 2005, anexos IV e V, sem RTE); fora da série principal.
- "apos_fim_rte": tarifa que passa a valer quando terminar o recolhimento da RTE, sem data
  (ex.: CEMAT 2005, anexo VI); a data sai da resolução seguinte ou da REN 1/2004.
- "indefinido": nenhum artigo associa o anexo a uma vigência; vai para conferência manual.

Validado contra o CSV de dados abertos na sobreposição: REH 968/2010 (COELCE), anexo I,
B1 401,99 = TUSD 273,78 + TE 128,21, idêntico ao arquivo da ANEEL.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import date

MESES = {"janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7,
         "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
DATA_PIS_COFINS_FORA = date(2005, 7, 1)
# Percentual da RTE na classe residencial: marcado nos quadros de 2005 ("( 2,9 % )"); quando a
# resolução só declara a RTE no artigo (leiaute até 2003), aplica-se o mesmo percentual.
RTE_B1_PCT = 2.9
INICIO_NA_PUBLICACAO = "publicacao"

_NUM = r"-?\d{1,3}(?:\.\d{3})*,\d{2,5}"
_RE_ANEXO = re.compile(r"(?:^\s*ANEXO\s*$|\bANEXO\s+([IVX]+(?:\s*-?\s*[A-D])?)(?![A-Za-zÀ-ú]))")
# Rótulo tolerante a erros de reconhecimento de texto em PDFs antigos ("Bl-RESIDENCIAl.")
_ROT_B1 = r"^\s*B[1lI]\s*[-–]?\s*RESIDENC[I!l]A[Ll]\s*[:.]?"
_RE_B1 = re.compile(rf"{_ROT_B1}\s+((?:{_NUM}\s*)+)$")
_RE_B1_SO_ROTULO = re.compile(rf"{_ROT_B1}\s*$")
_RE_SO_NUMEROS = re.compile(rf"^\s*((?:{_NUM}\s*)+)$")
_RE_RTE = re.compile(r"\(\s*(\d+,\d+)\s*%\s*\)")
_RE_CAB = re.compile(r"RESOLU[ÇC][ÃA]O\s+(HOMOLOGAT[ÓO]RIA\s+)?(?:ANEEL\s+)?(?:N\s*[°ºo.]*\s*)?([\d.]+)\s*,?\s*DE\s+"
                     r"(\d{1,2})\s*[°º]?\s+DE\s+([A-ZÇ]+)\s+DE\s+(\d{4})", re.IGNORECASE)
_DATA = r"(\d{1,2})\s*[°º]?\s*(?:de\s+)?([a-zç]+)(?:\s+(?:de\s+)?(\d{4}))?"


_NAO_SIGLA = {"ANEEL", "TUSD", "TFSEE", "RTE", "DNAEE", "DIJOF", "CEDOC", "PIS", "PASEP", "COFINS", "ICMS",
              "TUST", "DIT", "FURNAS", "CHESF", "ELETRONORTE", "ELETROSUL"}


def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _num(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


def _norm_anexo(s: str | None) -> str:
    if not s:
        return "UNICO"
    s = re.sub(r"\s+", "", s.upper()).replace("-", "")
    m = re.match(r"([IVX]+)([A-Z]?)$", s)
    return f"{m.group(1)}-{m.group(2)}" if m and m.group(2) else (m.group(1) if m else s)


def texto_do_pdf(caminho: str) -> str:
    """Texto com leiaute preservado; exige o pdftotext (poppler-utils)."""
    if not shutil.which("pdftotext"):
        raise RuntimeError("pdftotext não encontrado (pacote poppler-utils)")
    r = subprocess.run(["pdftotext", "-layout", caminho, "-"], capture_output=True, check=True)
    return r.stdout.decode("utf-8", errors="replace")


@dataclass
class Quadro:
    anexo: str
    total: float
    tusd: float | None
    te: float | None
    rte_pct: float | None
    linha: int
    pagina: int = 1


@dataclass
class Vigencia:
    anexos: list[str]
    inicio: str | None
    fim: str | None
    natureza: str  # aplicacao | base_economica | base_sem_vigencia | ...
    trecho: str
    rte_no_artigo: bool = False


@dataclass
class Ato:
    tipo: str            # REH | RES
    numero: int | None
    data: str | None
    ementa: str
    distribuidora: str | None
    quadros: list[Quadro] = field(default_factory=list)
    vigencias: list[Vigencia] = field(default_factory=list)
    publicado_em: str | None = None
    vigor_na_publicacao: bool = False


def _data(dia: str, mes: str, ano: str | None, ano_padrao: int | None) -> str | None:
    m = MESES.get(_sem_acento(mes.lower()))
    a = int(ano) if ano else ano_padrao
    if not m or not a:
        return None
    try:
        return date(a, m, int(dia)).isoformat()
    except ValueError:  # data impossível no texto do ato (ex.: "31 de junho"): fica sem data
        return None


def _cabecalho(texto: str) -> tuple[str, int | None, str | None, str, str | None]:
    m = _RE_CAB.search(texto[:3000])
    tipo, numero, data_ato = "RES", None, None
    if m:
        tipo = "REH" if m.group(1) else "RES"
        numero = int(m.group(2).replace(".", ""))
        data_ato = _data(m.group(3), m.group(4), m.group(5), None)
    ini = m.end() if m else 0
    fim = texto.find("O DIRETOR", ini)
    ementa = re.sub(r"\s+", " ", texto[ini:fim if fim > 0 else ini + 800]).strip()
    for corte in ("Nota Técnica", "Relatório", "Voto"):
        ementa = ementa.split(corte)[0].strip()
    sigla = None
    ms = re.findall(r"[–-]\s*([A-Z][A-Z0-9/]{2,}(?:\s+[A-Z0-9]+)?)\s*\.?\s*$", ementa)
    if ms:
        sigla = ms[-1].strip()
    else:
        mn = re.search(r"referentes? (?:à|a|ao)\s+(.+?)\.?$", ementa)
        if mn:
            sigla = mn.group(1).strip()
    if not sigla:
        art1 = re.sub(r"\s+", " ", texto[ini:ini + 4000])
        art1 = art1[art1.find("Art. 1"):] if "Art. 1" in art1 else ""
        for fonte in (ementa, art1):
            ms = [x for x in re.findall(r"\b([A-Z][A-Z0-9]{2,})\b", fonte) if x not in _NAO_SIGLA]
            if ms:
                sigla = ms[0]
                break
    return tipo, numero, data_ato, ementa, sigla


def _decompoe(nums: list[str]) -> tuple[float, float | None, float | None]:
    """Total (TUSD + TE), TUSD e TE de uma linha B1. Leiautes: 1 valor (até 2003); total, TUSD, TE; total,
    TUSD, TE de demanda (0,00) e TE de energia (2010); e colunas de demanda zeradas antes de cada valor
    (2004). Regra: o total é o maior valor que é a soma de outros dois, na ordem em que aparecem."""
    v = [_num(x) for x in nums]
    pos = [x for x in v if x != 0]
    if len(pos) >= 3:
        for t_i in sorted(range(len(pos)), key=lambda k: -pos[k]):
            resto = [pos[k] for k in range(len(pos)) if k > t_i]
            for a in range(len(resto)):
                for b in range(a + 1, len(resto)):
                    if abs(resto[a] + resto[b] - pos[t_i]) <= 0.02:
                        return pos[t_i], resto[a], resto[b]
        return pos[0], pos[1], pos[-1]  # confere_soma acusa a divergência
    return (pos[0] if pos else v[0]), None, None


def quadros_b1(texto: str) -> list[Quadro]:
    """Cada linha B1-RESIDENCIAL (não baixa renda) com três valores, com o anexo em que está
    e o percentual de RTE do anexo, quando marcado."""
    out, anexo, rte = [], "UNICO", None
    # pdftotext separa as páginas com form feed: página e linha dentro da página dão a origem
    for pg, pagina in enumerate(texto.split("\f"), 1):
        # "348, 86": espaço espúrio depois da vírgula decimal em alguns PDFs (REH 1054/2010)
        linhas = [re.sub(r"(\d),\s(\d{2})(?!\d)", r"\1,\2", x) for x in pagina.split("\n")]
        for i, linha in enumerate(linhas, 1):
            ma = _RE_ANEXO.search(linha)
            if ma:
                anexo, rte = _norm_anexo(ma.group(1)), None
                continue
            mr = _RE_RTE.search(linha)
            # marca da RTE no cabeçalho do quadro ou sozinha na linha acima dele (CEMIG 2010)
            if mr and ("QUADRO" in linha.upper() or len(linha.strip()) <= 14):
                rte = _num(mr.group(1))
            mb = _RE_B1.match(linha)
            if mb and "BAIXA" not in linha.upper():
                total, tusd, te = _decompoe(re.findall(_NUM, mb.group(1)))
                out.append(Quadro(anexo, total, tusd, te, rte, i, pg))
            elif _RE_B1_SO_ROTULO.match(linha) and i < len(linhas):
                # valor quebrado para a linha seguinte (leiaute de 1999)
                mn = _RE_SO_NUMEROS.match(linhas[i])
                if mn:
                    total, tusd, te = _decompoe(re.findall(_NUM, mn.group(1)))
                    out.append(Quadro(anexo, total, tusd, te, rte, i + 1, pg))
    return out


def _lista_anexos(trecho: str) -> list[str]:
    if re.search(r"\bdo Anexo (?:desta|a esta) Resolu", trecho):
        return ["UNICO"]
    rom = r"[IVX]+(?:\s*-?\s*[A-D])?(?![A-Za-zÀ-ú])"
    m = re.search(rf"Anexos?\s+((?:{rom}(?:\s*,\s*|\s+e\s+)?)+)", trecho)
    if not m:
        return []
    return [_norm_anexo(x) for x in re.findall(rom, m.group(1))]


def _rte_no_artigo(sa: str) -> bool:
    """Até 2003 a RTE é declarada no inciso ("contemplam a recomposição tarifária
    extraordinária"), não no cabeçalho do quadro."""
    return "recomposicao tarifaria extraordinaria" in sa and "nao contemplam" not in sa


def vigencias(texto: str) -> list[Vigencia]:
    """Artigos que associam anexos a vigências. Lê frase a frase do dispositivo."""
    corpo = texto.split("ANEXO", 1)[0]
    corpo = re.sub(r"\s+", " ", corpo)
    frases = re.split(r"(?=\bArt\.?\s*\d+|\b[IVX]+\s*[–-]\s+(?:as|a)\s)", corpo)
    out, artigo = [], ""
    for f in frases:
        if re.match(r"Art\.?\s*\d+", f):
            artigo = f
        if "Anexo" not in f or "TUSD" in f[:200] and "fornecimento" not in f:
            continue
        fl_frase = f.lower()
        sa_frase = _sem_acento(fl_frase)
        segmentos = [x for x in re.split(
            r"(?=\b(?:as |os )?(?:tarifas|valores)(?: constantes| contidas| relativas)? d[oa]s? Anexos?\s+[IVX])", f)
            if x.strip()]
        if len(segmentos) < 2:
            segmentos = [f]
        for seg in segmentos:
            v = _vigencia_do_trecho(seg, fl_frase, sa_frase, artigo)
            if v:
                out.append(v)
    return out


def _vigencia_do_trecho(f: str, fl_frase: str, sa_frase: str, artigo: str) -> Vigencia | None:
    anexos = _lista_anexos(f)
    if not anexos:
        return None
    fl, sa = f.lower(), _sem_acento(f.lower())
    if "servira de base tarifaria" in sa:
        return Vigencia(anexos, None, None, "base_sem_vigencia", f.strip()[:400])
    if "final do recolhimento" in sa and "passarao a vigorar" in sa:
        # tarifa que só entra quando acabar a RTE, sem data: fica fora da linha do tempo
        return Vigencia(anexos, None, None, "apos_fim_rte", f.strip()[:400])
    natureza = "base_economica" if ("somente o" in fl or re.search(r"base (?:de|dos|para) calculos", sa)
                                    or "constituirao a base" in sa) else "aplicacao"
    # Anexo só para o Sistema Isolado (ex.: CEMAT 2005, sem RTE): outro conjunto de consumidores
    if natureza == "aplicacao" and "Sistema Isolado" in artigo and "Interligado" not in artigo:
        natureza = "aplicacao_sistema_isolado"
    mp = re.search(rf"per[ií]odo de {_DATA}\s+(?:a|at[ée])\s+{_DATA}", f, re.IGNORECASE)
    if mp and mp.group(6):
        natureza = "aplicacao" if natureza == "base_economica" else natureza
        ano_fim = int(mp.group(6))
        fim = _data(mp.group(4), mp.group(5), mp.group(6), None)
        inicio = _data(mp.group(1), mp.group(2), mp.group(3), ano_fim)
        if inicio and fim and inicio > fim and not mp.group(3):
            inicio = _data(mp.group(1), mp.group(2), str(ano_fim - 1), None)
        return Vigencia(anexos, inicio, fim, natureza, f.strip()[:400], _rte_no_artigo(sa))
    if re.search(r"a partir da (?:data da )?publica", sa) and "vigor" in (sa + sa_frase):
        mf = re.search(rf"(?:vigendo |vigorando )?at[ée] {_DATA}", f, re.IGNORECASE)
        fim = _data(mf.group(1), mf.group(2), mf.group(3), None) if mf and mf.group(3) else None
        return Vigencia(anexos, INICIO_NA_PUBLICACAO, fim, natureza, f.strip()[:400], _rte_no_artigo(sa))
    ma = re.search(rf"a partir de {_DATA}", f, re.IGNORECASE)
    mf = re.search(rf"(?:vigorando|vigendo|vigorar[aã]o?) at[ée] {_DATA}", f, re.IGNORECASE)
    if ma and mf and mf.group(3) and "vigor" in (fl + fl_frase):
        # "entram em vigor a partir de D, vigorando até D": período fechado de aplicação (leiaute de 2000)
        natureza = "aplicacao" if natureza == "base_economica" else natureza
        return Vigencia(anexos, _data(ma.group(1), ma.group(2), ma.group(3), None),
                        _data(mf.group(1), mf.group(2), mf.group(3), None), natureza, f.strip()[:400], _rte_no_artigo(sa))
    if ma and ("em vigor" in fl or "em vigor" in fl_frase or "vigorar" in sa):
        return Vigencia(anexos, _data(ma.group(1), ma.group(2), ma.group(3), None), None,
                        natureza, f.strip()[:400], _rte_no_artigo(sa))
    if natureza == "base_economica":
        return Vigencia(anexos, None, None, natureza, f.strip()[:400])
    return None


def publicacao(texto: str) -> str | None:
    """Data da primeira publicação no DOU, lida das notas de rodapé do ato
    ("Publicado no D.O de 05.11.1999", "nº 72-E, DE 16.04.98")."""
    datas = []
    for linha in texto.splitlines():
        if "D.O" in linha or "DIJOF" in linha or re.search(r"\d+\s*-\s*E\b", linha):
            for d, m, a in re.findall(r"(\d{2})\.(\d{2})\.(\d{2,4})\b", linha):
                a = int(a) + (1900 if len(a) == 2 and int(a) > 50 else 2000 if len(a) == 2 else 0)
                try:
                    datas.append(date(a, int(m), int(d)).isoformat())
                except ValueError:
                    pass
    return min(datas) if datas else None


def le_ato(texto: str) -> Ato:
    tipo, numero, data_ato, ementa, sigla = _cabecalho(texto)
    sa = _sem_acento(re.sub(r"\s+", " ", texto.split("ANEXO", 1)[0]).lower())
    return Ato(tipo, numero, data_ato, ementa, sigla, quadros_b1(texto), vigencias(texto), publicacao(texto),
               "entra em vigor na data de sua publicacao" in sa)


def registros_b1(ato: Ato) -> list[dict]:
    """Uma linha por quadro B1, com a vigência e a natureza do anexo. Valores comparáveis à
    série desde 2010: sem RTE e, antes de 01/07/2005, marcados como com PIS/COFINS embutidos."""
    por_anexo: dict[str, Vigencia] = {}
    for v in ato.vigencias:
        for a in v.anexos:
            por_anexo.setdefault(a, v)
    out = []
    for q in ato.quadros:
        v = por_anexo.get(q.anexo)
        if v is None and q.anexo == "UNICO" and len(ato.vigencias) == 1:
            v = ato.vigencias[0]
        natureza = v.natureza if v else "indefinido"
        inicio = v.inicio if v else None
        inicio_origem = "artigo" if inicio else None
        if inicio == INICIO_NA_PUBLICACAO:
            inicio, inicio_origem = ato.publicado_em, "publicacao"
        if (v is None and not ato.vigencias and len({x.total for x in ato.quadros}) == 1 and ato.vigor_na_publicacao
                and ato.publicado_em):
            # ato sem vigência própria (ex.: Resolução 113/1998, CEMIG): vale da publicação no DOU
            natureza, inicio, inicio_origem = "aplicacao", ato.publicado_em, "publicacao"
        rte_pct, rte_origem = q.rte_pct, "quadro" if q.rte_pct else None
        if rte_pct is None and v is not None and v.rte_no_artigo:
            rte_pct, rte_origem = RTE_B1_PCT, "artigo"
        sem_rte = q.total / (1 + rte_pct / 100) if rte_pct else q.total
        pis_cofins = None
        if inicio:
            pis_cofins = date.fromisoformat(inicio) < DATA_PIS_COFINS_FORA
        out.append({
            "ato": f"{ato.tipo} {ato.numero}/{(ato.data or '????')[:4]}", "data_ato": ato.data,
            "distribuidora": ato.distribuidora, "anexo": q.anexo, "natureza": natureza,
            "inicio": inicio, "inicio_origem": inicio_origem, "fim": v.fim if v else None,
            "total_rs_mwh": q.total, "tusd_rs_mwh": q.tusd, "te_rs_mwh": q.te,
            "rte_pct": rte_pct, "rte_origem": rte_origem, "total_sem_rte_rs_mwh": round(sem_rte, 2),
            "pis_cofins_embutidos": pis_cofins, "confere_soma": (abs(q.tusd + q.te - q.total) <= 0.02) if q.tusd is not None else None,
            "pagina_pdf": q.pagina, "linha_na_pagina": q.linha,
        })
    return out


def como_dict(ato: Ato) -> dict:
    return asdict(ato)
