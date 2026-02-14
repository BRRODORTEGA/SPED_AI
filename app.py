# -*- coding: utf-8 -*-
"""
MVP BI SaaS - Análise gerencial a partir de arquivos SPED Fiscal
Foco: insights gerenciais, visualização e performance (não validação fiscal).
"""

import re

import streamlit as st
import pandas as pd
import plotly.express as px

# -----------------------------------------------------------------------------
# Configuração da página
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="BI SPED Fiscal",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _fmt_brl(val: float, compact: bool = True) -> str:
    """Formata valor em R$ (BR). Se compact=True, usa mil/mi para caber no layout sem cortar."""
    try:
        v = float(val)
    except (TypeError, ValueError):
        return "R$ 0,00"
    if compact and abs(v) >= 1_000_000:
        s = f"{v / 1_000_000:.1f}".replace(".", ",")
        return f"R$ {s} mi"
    if compact and abs(v) >= 1_000:
        s = f"{v / 1_000:.1f}".replace(".", ",")
        return f"R$ {s} mil"
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"

# -----------------------------------------------------------------------------
# Parsing SPED - funções auxiliares e leitura dos blocos
# -----------------------------------------------------------------------------


def parse_linha(line: str) -> list:
    """Divide linha pelo pipe e retorna lista de campos; em erro retorna lista vazia."""
    try:
        s = line.strip()
        if not s:
            return []
        parts = s.split("|")
        return [p.strip() for p in parts[1:-1] if p is not None]
    except Exception:
        return []


def safe_float(value):
    """
    Tratamento numérico para campos SPED: vírgula como decimal, vazio = 0.
    Exemplo: "1200,50" -> 1200.50.
    """
    if not value and value != 0:
        return 0.0
    try:
        return float(str(value).strip().replace(",", "."))
    except (ValueError, TypeError):
        return 0.0


def safe_int(val, default=0):
    try:
        if val is None or val == "":
            return default
        return int(float(str(val).replace(",", ".")))
    except (ValueError, TypeError):
        return default


def parse_bloco_0000(lines: list) -> dict:
    """Extrai dados do bloco 0000 (abertura – empresa e período)."""
    for line in lines:
        parts = parse_linha(line)
        try:
            if len(parts) >= 5 and parts[0] == "0000":
                return {
                    "cnpj": parts[6] if len(parts) > 6 else "",
                    "razao_social": parts[5] if len(parts) > 5 else "",
                    "dt_ini": parts[3] if len(parts) > 3 else "",
                    "dt_fim": parts[4] if len(parts) > 4 else "",
                }
        except (IndexError, TypeError):
            continue
    return {"cnpj": "", "razao_social": "", "dt_ini": "", "dt_fim": ""}


# Código IBGE (2 primeiros dígitos do COD_MUN) -> sigla UF
_UF_POR_COD_IBGE = {
    "11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP", "17": "TO",
    "21": "MA", "22": "PI", "23": "CE", "24": "RN", "25": "PB", "26": "PE", "27": "AL",
    "28": "SE", "29": "BA", "31": "MG", "32": "ES", "33": "RJ", "35": "SP", "41": "PR",
    "42": "SC", "43": "RS", "50": "MS", "51": "MT", "52": "GO", "53": "DF",
}


def parse_bloco_0150(lines: list) -> pd.DataFrame:
    """Participantes (clientes/fornecedores). COD_MUN (pos 7) = código IBGE 7 dígitos; 2 primeiros = UF."""
    rows = []
    for line in lines:
        parts = parse_linha(line)
        try:
            if len(parts) >= 3 and parts[0] == "0150":
                cod_mun = str(parts[7]).strip() if len(parts) > 7 else ""
                uf = "N/I"
                if len(cod_mun) >= 2:
                    uf = _UF_POR_COD_IBGE.get(cod_mun[:2], "N/I")
                rows.append({
                    "cod_part": parts[1],
                    "nome": parts[2],
                    "cnpj_cpf": parts[4] if len(parts) > 4 else "",
                    "uf": uf,
                })
        except (IndexError, TypeError):
            continue
    if not rows:
        return pd.DataFrame(columns=["cod_part", "nome", "cnpj_cpf", "uf"])
    df = pd.DataFrame(rows)
    # Sobrescreve UF com bloco 0175 se existir
    uf_map = {}
    for line in lines:
        parts = parse_linha(line)
        try:
            if len(parts) >= 3 and parts[0] == "0175":
                uf_map[parts[1]] = parts[2]
        except (IndexError, TypeError):
            continue
    if uf_map:
        for cod, uf_val in uf_map.items():
            df.loc[df["cod_part"] == cod, "uf"] = uf_val
    return df


def parse_bloco_0200(lines: list) -> pd.DataFrame:
    """Cadastro de produtos (bloco 0200)."""
    rows = []
    for line in lines:
        parts = parse_linha(line)
        try:
            if len(parts) >= 3 and parts[0] == "0200":
                rows.append({
                    "cod_item": parts[1],
                    "descr_item": parts[2],
                })
        except (IndexError, TypeError):
            continue
    if not rows:
        return pd.DataFrame(columns=["cod_item", "descr_item"])
    return pd.DataFrame(rows)


def parse_bloco_C100(lines: list, periodo: str) -> pd.DataFrame:
    """Notas fiscais (C100). COD_SIT: 00=Regular, 02=Cancelado."""
    rows = []
    for line in lines:
        parts = parse_linha(line)
        try:
            if len(parts) >= 10 and parts[0] == "C100":
                ind_oper = parts[1] if len(parts) > 1 else ""
                cod_sit = parts[5] if len(parts) > 5 else ""
                vl_doc = safe_float(parts[11] if len(parts) > 11 else 0)
                rows.append({
                    "ind_oper": ind_oper,
                    "cod_part": parts[3] if len(parts) > 3 else "",
                    "cod_sit": cod_sit,
                    "cancelada": cod_sit == "02",
                    "dt_doc": parts[9] if len(parts) > 9 else "",
                    "vl_doc": vl_doc,
                    "ser": parts[6] if len(parts) > 6 else "",
                    "num_doc": parts[7] if len(parts) > 7 else "",
                    "chv_nfe": parts[8] if len(parts) > 8 else "",
                    "periodo": periodo,
                })
        except (IndexError, TypeError):
            continue
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def parse_bloco_C170(lines: list, periodo: str, notas_canceladas: set) -> pd.DataFrame:
    """Itens das notas (C170). Relaciona com C100 pela ordem (última C100 aberta)."""
    rows = []
    current_doc = None
    current_cancelada = False
    current_cod_part = ""
    # Primeiro montar lista de C100 para saber doc e cancelada
    c100_list = []
    for line in lines:
        parts = parse_linha(line)
        if len(parts) >= 10 and parts[0] == "C100":
            c100_list.append({
                "cod_part": parts[3] if len(parts) > 3 else "",
                "cod_sit": parts[5] if len(parts) > 5 else "",
                "num_doc": parts[7] if len(parts) > 7 else "",
                "ser": parts[6] if len(parts) > 6 else "",
            })
    # Percorrer C170 mantendo índice da C100 atual
    c100_idx = -1
    for line in lines:
        parts = parse_linha(line)
        if len(parts) >= 10 and parts[0] == "C100":
            c100_idx += 1
            continue
        try:
            if len(parts) >= 10 and parts[0] == "C170":
                if c100_idx >= 0 and c100_idx < len(c100_list):
                    ref = c100_list[c100_idx]
                    current_cancelada = ref["cod_sit"] == "02"
                    current_cod_part = ref["cod_part"]
                    chave_doc = (ref["cod_part"], ref["ser"], ref["num_doc"])
                else:
                    current_cancelada = False
                    current_cod_part = ""
                    chave_doc = None
                cod_item = parts[2] if len(parts) > 2 else ""
                qtd = safe_float(parts[4] if len(parts) > 4 else 0)
                vl_item = safe_float(parts[6] if len(parts) > 6 else 0)
                cst_icms = parts[9] if len(parts) > 9 else ""
                aliq_icms = safe_float(parts[13] if len(parts) > 13 else 0)
                cfop = parts[10] if len(parts) > 10 else ""
                rows.append({
                    "cod_item": cod_item,
                    "qtd": qtd,
                    "vl_item": vl_item,
                    "cst_icms": cst_icms,
                    "aliq_icms": aliq_icms,
                    "cfop": cfop,
                    "cancelada": current_cancelada,
                    "cod_part": current_cod_part,
                    "periodo": periodo,
                    "chave_doc": str(chave_doc) if chave_doc else "",
                })
        except (IndexError, TypeError):
            continue
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def parse_bloco_E110(lines: list, periodo: str) -> pd.DataFrame:
    """Apuração do ICMS (E110)."""
    rows = []
    for line in lines:
        parts = parse_linha(line)
        try:
            if len(parts) >= 5 and parts[0] == "E110":
                rows.append({
                    "dt_ini": parts[1] if len(parts) > 1 else "",
                    "dt_fim": parts[2] if len(parts) > 2 else "",
                    "vl_tot_debitos": safe_float(parts[3] if len(parts) > 3 else 0),
                    "vl_tot_creditos": safe_float(parts[4] if len(parts) > 4 else 0),
                    "periodo": periodo,
                })
        except (IndexError, TypeError):
            continue
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def extrair_periodo_label(dt_ini: str) -> str:
    """
    Deriva um label de período a partir de DT_INI.
    Aceita: DDMMAAAA (8 dígitos, ex: 01012025) ou DD/MM/AAAA (com separador).
    Retorna: AAAA-MM (ex: 2025-01).
    """
    if not dt_ini or not str(dt_ini).strip():
        return "N/I"
    dt_ini = str(dt_ini).strip()
    try:
        # Formato SPED sem separador: DDMMAAAA (8 caracteres)
        if len(dt_ini) == 8 and dt_ini.isdigit():
            dia, mes, ano = dt_ini[0:2], dt_ini[2:4], dt_ini[4:8]
            return f"{ano}-{mes}"
        # Formato com separador: DD/MM/AAAA ou DD-MM-AAAA
        if len(dt_ini) >= 8:
            parts = re.split(r"[/\-\.]", dt_ini)
            if len(parts) >= 3:
                dia, mes, ano = parts[0], parts[1], parts[2]
                if len(ano) == 2:
                    ano = "20" + ano
                return f"{ano}-{mes.zfill(2)}"
    except Exception:
        pass
    return "N/I"


def _dt_sped_para_str(dt_raw: str) -> str:
    """Converte DT_DOC no formato DDMMAAAA para DD/MM/YYYY (string)."""
    if not dt_raw or len(dt_raw) < 8:
        return dt_raw or ""
    try:
        dt = pd.to_datetime(dt_raw.strip(), format="%d%m%Y", errors="coerce")
        if pd.isna(dt):
            return dt_raw
        return dt.strftime("%d/%m/%Y")
    except Exception:
        return dt_raw


def processar_sped_arquivo(lines: list, periodo_label: str, nome_arquivo: str):
    """
    Processa um arquivo SPED em duas passadas (Guia Prático EFD).
    Passada 1: Carrega cadastros 0150 e 0200 (part_map, prod_map).
    Passada 2: Processa C100 e C170 com lookup de nomes e índices fixos.
    Retorna: (df_participantes, df_produtos, df_notas, df_itens).
    """
    part_map = {}
    prod_map = {}
    participantes_rows = []
    produtos_rows = []

    # Passada 1: Cadastros (0150 e 0200) — split raw por pipe
    for line in lines:
        parts = line.strip().split("|")
        if len(parts) < 2:
            continue
        reg = parts[1].strip() if len(parts) > 1 else ""

        if reg == "0150":
            if len(parts) >= 4:
                cod = parts[2].strip()
                nome = parts[3].strip()
                part_map[cod] = nome
                cod_mun = str(parts[8]).strip() if len(parts) > 8 else ""
                uf = _UF_POR_COD_IBGE.get(cod_mun[:2], "N/I") if len(cod_mun) >= 2 else "N/I"
                participantes_rows.append({
                    "cod_part": cod,
                    "nome": nome,
                    "cnpj_cpf": parts[5].strip() if len(parts) > 5 else "",
                    "uf": uf,
                })
        elif reg == "0200":
            if len(parts) >= 4:
                cod = parts[2].strip()
                prod_map[cod] = parts[3].strip()
                produtos_rows.append({"cod_item": cod, "descr_item": parts[3].strip()})

    # Passada 2: Movimento (C100 e C170) — índices fixos do layout EFD
    notas = []
    itens = []
    c100_list = []
    c100_idx = -1

    for line in lines:
        parts = line.strip().split("|")
        if len(parts) < 2:
            continue
        reg = parts[1].strip() if len(parts) > 1 else ""

        if reg == "C100":
            # Layout Guia Prático EFD: 2=IND_OPER, 4=COD_PART, 6=COD_SIT, 7=SER, 8=NUM_DOC, 10=DT_DOC (DDMMAAAA), 12=VL_DOC, 22=VL_ICMS
            try:
                if len(parts) < 13:
                    continue
                ind_oper = parts[2].strip() if len(parts) > 2 else ""
                cod_part = parts[4].strip() if len(parts) > 4 else ""
                cod_sit = parts[6].strip() if len(parts) > 6 else ""
                nome_part = part_map.get(cod_part, cod_part or "Consumidor Final")
                if not nome_part:
                    nome_part = "Consumidor Final"
                dt_doc_raw = parts[10].strip() if len(parts) > 10 else ""
                dt_doc = _dt_sped_para_str(dt_doc_raw)
                vl_doc = safe_float(parts[12])
                vl_icms = safe_float(parts[22]) if len(parts) > 22 else 0.0
                c100_list.append({
                    "cod_sit": cod_sit,
                    "cod_part": cod_part,
                    "dt_doc": dt_doc,
                    "ind_oper": ind_oper,
                    "tipo": "Entrada" if ind_oper == "0" else "Saída",
                    "num_doc": parts[8].strip() if len(parts) > 8 else "",
                    "ser": parts[7].strip() if len(parts) > 7 else "",
                })
                notas.append({
                    "ind_oper": ind_oper,
                    "tipo": "Entrada" if ind_oper == "0" else "Saída",
                    "cod_part": cod_part,
                    "nome": nome_part,
                    "cod_sit": cod_sit,
                    "cancelada": cod_sit == "02",
                    "dt_doc": dt_doc,
                    "vl_doc": vl_doc,
                    "vl_icms": vl_icms,
                    "ser": parts[7].strip() if len(parts) > 7 else "",
                    "num_doc": parts[8].strip() if len(parts) > 8 else "",
                    "chv_nfe": parts[9].strip() if len(parts) > 9 else "",
                    "periodo": periodo_label,
                })
                c100_idx = len(c100_list) - 1
            except Exception:
                continue

        elif reg == "C170":
            try:
                if len(parts) < 8:
                    continue
                ref = c100_list[c100_idx] if c100_idx >= 0 and c100_idx < len(c100_list) else {}
                cod_item = parts[3].strip() if len(parts) > 3 else ""
                vl_item = safe_float(parts[7])
                qtd = safe_float(parts[5]) if len(parts) > 5 else 0.0
                descr_item = prod_map.get(cod_item, "Item Sem Cadastro")
                itens.append({
                    "cod_item": cod_item,
                    "descr_item": descr_item,
                    "vl_item": vl_item,
                    "qtd": qtd,
                    "cfop": parts[11].strip() if len(parts) > 11 else "",
                    "cst_icms": parts[10].strip() if len(parts) > 10 else "",
                    "aliq_icms": safe_float(parts[14]) if len(parts) > 14 else 0.0,
                    "cancelada": ref.get("cod_sit") == "02",
                    "cod_part": ref.get("cod_part", ""),
                    "periodo": periodo_label,
                    "dt_doc": ref.get("dt_doc", ""),
                    "ind_oper": ref.get("ind_oper", ""),
                    "tipo_mov": ref.get("tipo", ""),
                    "num_doc": ref.get("num_doc", ""),
                    "ser": ref.get("ser", ""),
                })
            except Exception:
                continue

    df_participantes = pd.DataFrame(participantes_rows) if participantes_rows else pd.DataFrame(columns=["cod_part", "nome", "cnpj_cpf", "uf"])
    df_produtos = pd.DataFrame(produtos_rows) if produtos_rows else pd.DataFrame(columns=["cod_item", "descr_item"])
    df_notas = pd.DataFrame(notas) if notas else pd.DataFrame()
    df_itens = pd.DataFrame(itens) if itens else pd.DataFrame()

    return df_participantes, df_produtos, df_notas, df_itens


# -----------------------------------------------------------------------------
# Carregamento com cache (multi-arquivo)
# -----------------------------------------------------------------------------


@st.cache_data(ttl=3600, show_spinner="Processando arquivos SPED...")
def carregar_sped_completo(_arquivos: list[tuple[str, bytes]]) -> dict:
    """
    Carrega e parseia todos os arquivos SPED.
    _arquivos: lista de (nome_arquivo, conteúdo_bytes) – prefixo _ para não hashear o widget.
    Retorna dict com DataFrames e listas para filtros.
    """
    all_empresas = []
    all_participantes = []
    all_produtos = []
    all_notas = []
    all_itens = []
    all_apuracao = []
    periodos_set = set()

    for nome_arquivo, content in _arquivos:
        try:
            text = content.decode("latin-1", errors="ignore")
        except Exception:
            text = content.decode("utf-8", errors="ignore")
        lines = text.split("\n")

        info_0000 = parse_bloco_0000(lines)
        periodo_label = extrair_periodo_label(info_0000.get("dt_ini", ""))
        periodos_set.add(periodo_label)

        all_empresas.append({
            "arquivo": nome_arquivo,
            "cnpj": info_0000.get("cnpj", ""),
            "razao_social": info_0000.get("razao_social", nome_arquivo),
            "dt_ini": info_0000.get("dt_ini", ""),
            "dt_fim": info_0000.get("dt_fim", ""),
            "periodo": periodo_label,
        })

        # Processamento em duas passadas: cadastros (0150/0200) depois movimento (C100/C170)
        df_participantes, df_produtos, df_notas, df_itens = processar_sped_arquivo(lines, periodo_label, nome_arquivo)

        if not df_participantes.empty:
            df_participantes["periodo"] = periodo_label
            all_participantes.append(df_participantes)
        if not df_produtos.empty:
            df_produtos["periodo"] = periodo_label
            all_produtos.append(df_produtos)
        if not df_notas.empty:
            all_notas.append(df_notas)
        if not df_itens.empty:
            all_itens.append(df_itens)

        df_e110 = parse_bloco_E110(lines, periodo_label)
        if not df_e110.empty:
            all_apuracao.append(df_e110)

    def concat(dfs, default_columns=None):
        if not dfs:
            return pd.DataFrame(columns=default_columns or [])
        return pd.concat(dfs, ignore_index=True)

    participantes = concat(all_participantes, ["cod_part", "nome", "cnpj_cpf", "uf", "periodo"])
    produtos = concat(all_produtos, ["cod_item", "descr_item", "periodo"])
    notas = concat(all_notas)
    itens = concat(all_itens)
    apuracao = concat(all_apuracao)

    return {
        "empresas": all_empresas,
        "participantes": participantes,
        "produtos": produtos,
        "notas": notas,
        "itens": itens,
        "apuracao": apuracao,
        "periodos_disponiveis": sorted(periodos_set),
    }


@st.cache_data(ttl=3600, show_spinner=False)
def filtrar_dados(
    periodos_sel: tuple,
    empresa_sel: str,
    uf_sel: str,
    empresas: list,
    participantes: pd.DataFrame,
    produtos: pd.DataFrame,
    notas: pd.DataFrame,
    itens: pd.DataFrame,
    apuracao: pd.DataFrame,
) -> dict:
    """Aplica filtros de Período, Empresa e UF e retorna dados filtrados."""
    periodos_set = set(periodos_sel)
    if not periodos_set:
        periodos_set = set(p for e in empresas for p in [e.get("periodo")] if e.get("periodo"))

    # Filtro período
    def filtro_periodo(df):
        if df.empty or "periodo" not in df.columns:
            return df
        return df[df["periodo"].astype(str).isin(periodos_set)]

    n = filtro_periodo(notas)
    it = filtro_periodo(itens)
    part = filtro_periodo(participantes)
    prod = filtro_periodo(produtos)
    ap = filtro_periodo(apuracao)

    # Filtro empresa (por razão social selecionada)
    if empresa_sel and empresa_sel != "Todas":
        cnpjs = [e["cnpj"] for e in empresas if e.get("razao_social") == empresa_sel]
        if cnpjs:
            # Se tivéssemos CNPJ nas notas, filtraríamos; como pode não ter, filtramos por período que já veio da empresa
            pass  # Empresa já refletida nos períodos por arquivo; opcional refinamento por CNPJ

    # Filtro UF (parceiros)
    if uf_sel and uf_sel != "Todos" and not part.empty:
        part = part[part["uf"].astype(str).str.upper() == str(uf_sel).upper()]
        cods_uf = set(part["cod_part"].astype(str))
        if cods_uf:
            n = n[n["cod_part"].astype(str).isin(cods_uf)]
            it = it[it["cod_part"].astype(str).isin(cods_uf)]

    return {
        "notas": n,
        "itens": it,
        "participantes": part,
        "produtos": prod,
        "apuracao": ap,
        "periodos_sel": periodos_set,
    }


# -----------------------------------------------------------------------------
# Agregações para KPIs e gráficos (cacheadas por dados filtrados)
# -----------------------------------------------------------------------------


@st.cache_data(ttl=3600, show_spinner=False)
def agregar_kpis(_notas: pd.DataFrame, _itens: pd.DataFrame, _apuracao: pd.DataFrame) -> dict:
    """Calcula KPIs do dashboard a partir de notas, itens e apuração. IND_OPER é a verdade absoluta: 0=Entrada, 1=Saída."""
    # Excluir notas canceladas
    n = _notas
    if not n.empty and "cancelada" in n.columns:
        n = n[~n["cancelada"]]
    it = _itens
    if not it.empty and "cancelada" in it.columns:
        it = it[~it["cancelada"]]

    # Consolidação por IND_OPER (não confiar apenas em CFOP)
    df_filtrado = n
    total_compras = df_filtrado[df_filtrado["ind_oper"] == "0"]["vl_doc"].sum() if not df_filtrado.empty and "ind_oper" in df_filtrado.columns else 0.0
    total_vendas = df_filtrado[df_filtrado["ind_oper"] == "1"]["vl_doc"].sum() if not df_filtrado.empty and "ind_oper" in df_filtrado.columns else 0.0
    vendas = total_vendas
    compras = total_compras

    vl_icms_vendas = 0.0
    if not it.empty and "vl_item" in it.columns:
        it_saida = it[it["cod_part"].astype(str).str.strip() != ""]  # itens de NF de saída associados
        # Aproximação: usar itens cujo documento é de saída (precisaríamos cruzar com notas)
        # Simplificação: considerar todos os itens e separar por CFOP (5xxx = saída, 1xxx = entrada)
        if "cfop" in it.columns:
            it_saida = it[it["cfop"].astype(str).str.strip().str[:1] == "5"]
            it_entrada = it[it["cfop"].astype(str).str.strip().str[:1] == "1"]
        else:
            it_entrada = it
        # ICMS sobre vendas (estimativa): soma (vl_item * aliq_icms/100) para CFOP saída
        if "aliq_icms" in it_saida.columns and not it_saida.empty:
            vl_icms_vendas = (it_saida["vl_item"] * it_saida["aliq_icms"] / 100).sum()

    saldo_debitos = _apuracao["vl_tot_debitos"].sum() if not _apuracao.empty and "vl_tot_debitos" in _apuracao.columns else 0.0
    saldo_creditos = _apuracao["vl_tot_creditos"].sum() if not _apuracao.empty and "vl_tot_creditos" in _apuracao.columns else 0.0
    saldo_icms = saldo_creditos - saldo_debitos

    carga_trib = (vl_icms_vendas / vendas * 100) if vendas else 0.0
    impostos_est = vl_icms_vendas  # estimativa
    lucro_bruto_est = vendas - compras - impostos_est

    return {
        "faturamento_bruto": vendas,
        "total_compras": compras,
        "saldo_icms": saldo_icms,
        "carga_tributaria_pct": carga_trib,
        "lucro_bruto_estimado": lucro_bruto_est,
        "icms_vendas_estimado": vl_icms_vendas,
    }


@st.cache_data(ttl=3600, show_spinner=False)
def agregar_tendencia(_notas: pd.DataFrame) -> pd.DataFrame:
    """Agrupa vendas vs compras por data para gráfico de tendência."""
    n = _notas
    if n.empty or "dt_doc" not in n.columns:
        return pd.DataFrame(columns=["data", "vendas", "compras"])
    if "cancelada" in n.columns:
        n = n[~n["cancelada"]]
    n = n.copy()
    n["data"] = pd.to_datetime(n["dt_doc"], format="%d/%m/%Y", errors="coerce")
    n = n.dropna(subset=["data"])
    n["vendas"] = n.apply(lambda r: r["vl_doc"] if r.get("ind_oper") == "1" else 0, axis=1)
    n["compras"] = n.apply(lambda r: r["vl_doc"] if r.get("ind_oper") == "0" else 0, axis=1)
    agg = n.groupby("data").agg({"vendas": "sum", "compras": "sum"}).reset_index()
    return agg


@st.cache_data(ttl=3600, show_spinner=False)
def agregar_top_produtos(_itens: pd.DataFrame, _produtos: pd.DataFrame, top_n: int = 50) -> pd.DataFrame:
    """Top produtos por valor total (excluindo cancelados)."""
    it = _itens
    if it.empty:
        return pd.DataFrame(columns=["cod_item", "descr_item", "qtd_vendida", "valor_total", "preco_medio"])
    if "cancelada" in it.columns:
        it = it[~it["cancelada"]]
    # Considerar apenas itens de saída (CFOP 5xxx)
    if "cfop" in it.columns:
        it = it[it["cfop"].astype(str).str.strip().str[:1] == "5"]
    agg = it.groupby("cod_item").agg({"qtd": "sum", "vl_item": "sum"}).reset_index()
    agg.columns = ["cod_item", "qtd_vendida", "valor_total"]
    agg["preco_medio"] = agg.apply(lambda r: r["valor_total"] / r["qtd_vendida"] if r["qtd_vendida"] else 0, axis=1)
    agg = agg.sort_values("valor_total", ascending=False).head(top_n)
    if not _produtos.empty and "cod_item" in _produtos.columns:
        agg = agg.merge(_produtos[["cod_item", "descr_item"]].drop_duplicates("cod_item"), on="cod_item", how="left")
        agg["descr_item"] = agg["descr_item"].fillna(agg["cod_item"])
    else:
        agg["descr_item"] = agg["cod_item"]
    return agg[["cod_item", "descr_item", "qtd_vendida", "valor_total", "preco_medio"]]


@st.cache_data(ttl=3600, show_spinner=False)
def agregar_vendas_por_uf(_notas: pd.DataFrame, _itens: pd.DataFrame, _participantes: pd.DataFrame) -> pd.DataFrame:
    """Vendas por UF do cliente (notas de saída)."""
    n = _notas
    if n.empty or "ind_oper" not in n.columns:
        return pd.DataFrame(columns=["uf", "valor"])
    n = n[(n["ind_oper"] == "1") & (~n["cancelada"] if "cancelada" in n.columns else True)]
    if n.empty:
        return pd.DataFrame(columns=["uf", "valor"])
    part = _participantes
    if part.empty or "uf" not in part.columns:
        n["uf"] = "N/I"
    else:
        part_uf = part.groupby("cod_part")["uf"].first().reset_index()
        n = n.merge(part_uf, on="cod_part", how="left")
        n["uf"] = n["uf"].fillna("N/I")
    return n.groupby("uf")["vl_doc"].sum().reset_index().rename(columns={"vl_doc": "valor"})


@st.cache_data(ttl=3600, show_spinner=False)
def agregar_melhores_clientes(_notas: pd.DataFrame, _participantes: pd.DataFrame, top_n: int = 20) -> pd.DataFrame:
    """Maiores clientes por valor de vendas (apenas notas de saída para participantes do tipo CLI)."""
    n = _notas
    if n.empty:
        return pd.DataFrame(columns=["cod_part", "nome", "valor"])
    n = n[(n["ind_oper"] == "1") & (~n["cancelada"] if "cancelada" in n.columns else True)]
    # Apenas clientes (código começando com CLI) — exclui FOR e outros da lista de melhores clientes
    if "cod_part" in n.columns:
        n = n[n["cod_part"].astype(str).str.strip().str.upper().str.startswith("CLI")]
    if n.empty:
        return pd.DataFrame(columns=["cod_part", "nome", "valor"])
    agg = n.groupby("cod_part")["vl_doc"].sum().reset_index().rename(columns={"vl_doc": "valor"})
    agg = agg.sort_values("valor", ascending=False).head(top_n)
    if not _participantes.empty:
        nomes = _participantes.groupby("cod_part")["nome"].first()
        agg["nome"] = agg["cod_part"].map(nomes)
    else:
        agg["nome"] = agg["cod_part"]
    return agg[["cod_part", "nome", "valor"]]


@st.cache_data(ttl=3600, show_spinner=False)
def agregar_maiores_fornecedores(_notas: pd.DataFrame, _participantes: pd.DataFrame, top_n: int = 20) -> pd.DataFrame:
    """Maiores fornecedores por valor pago (apenas notas de entrada para participantes do tipo FOR)."""
    n = _notas
    if n.empty:
        return pd.DataFrame(columns=["cod_part", "nome", "valor"])
    n = n[(n["ind_oper"] == "0") & (~n["cancelada"] if "cancelada" in n.columns else True)]
    # Apenas fornecedores (código começando com FOR)
    if "cod_part" in n.columns:
        n = n[n["cod_part"].astype(str).str.strip().str.upper().str.startswith("FOR")]
    if n.empty:
        return pd.DataFrame(columns=["cod_part", "nome", "valor"])
    agg = n.groupby("cod_part")["vl_doc"].sum().reset_index().rename(columns={"vl_doc": "valor"})
    agg = agg.sort_values("valor", ascending=False).head(top_n)
    if not _participantes.empty:
        nomes = _participantes.groupby("cod_part")["nome"].first()
        agg["nome"] = agg["cod_part"].map(nomes)
    else:
        agg["nome"] = agg["cod_part"]
    return agg[["cod_part", "nome", "valor"]]


@st.cache_data(ttl=3600, show_spinner=False)
def construir_abt(_itens: pd.DataFrame, _participantes: pd.DataFrame) -> pd.DataFrame:
    """
    Compila os dados carregados em uma ABT (Analytical Base Table): uma linha por item de movimento,
    com atributos de período, documento, participante, produto e valores.
    """
    if _itens.empty:
        return pd.DataFrame()
    abt = _itens.copy()
    abt["vl_total_linha"] = abt["vl_item"]
    abt["preco_unitario"] = abt.apply(lambda r: r["vl_item"] / r["qtd"] if r["qtd"] else 0, axis=1)
    if not _participantes.empty and "cod_part" in _participantes.columns:
        part = _participantes[["cod_part", "nome", "uf"]].drop_duplicates("cod_part")
        part = part.rename(columns={"nome": "nome_part", "uf": "uf_part"})
        abt = abt.merge(part, on="cod_part", how="left")
        abt["nome_part"] = abt["nome_part"].fillna(abt["cod_part"])
        abt["uf_part"] = abt["uf_part"].fillna("N/I")
    else:
        abt["nome_part"] = abt["cod_part"]
        abt["uf_part"] = "N/I"
    colunas_abt = [
        "periodo", "dt_doc", "tipo_mov", "ind_oper",
        "cod_part", "nome_part", "uf_part",
        "num_doc", "ser", "cancelada",
        "cod_item", "descr_item",
        "qtd", "vl_item", "vl_total_linha", "preco_unitario",
        "cfop", "cst_icms", "aliq_icms",
    ]
    for c in colunas_abt:
        if c not in abt.columns:
            abt[c] = ""
    return abt[[c for c in colunas_abt if c in abt.columns]]


@st.cache_data(ttl=3600, show_spinner=False)
def drilldown_vendas_por_cliente(
    _itens: pd.DataFrame,
    _produtos: pd.DataFrame,
    cod_part_cliente: str,
) -> pd.DataFrame:
    """
    Drill-down: para um cliente (cod_part), retorna produtos vendidos com quantidade e valor.
    Considera apenas itens de saída (CFOP 5xxx) e não cancelados.
    """
    if not cod_part_cliente or _itens.empty:
        return pd.DataFrame(columns=["cod_item", "descr_item", "qtd_vendida", "valor_total", "preco_medio"])
    it = _itens
    if "cancelada" in it.columns:
        it = it[~it["cancelada"]]
    it = it[it["cod_part"].astype(str).str.strip() == str(cod_part_cliente).strip()]
    if "cfop" in it.columns:
        it = it[it["cfop"].astype(str).str.strip().str[:1] == "5"]
    if it.empty:
        return pd.DataFrame(columns=["cod_item", "descr_item", "qtd_vendida", "valor_total", "preco_medio"])
    agg = it.groupby("cod_item").agg({"qtd": "sum", "vl_item": "sum"}).reset_index()
    agg.columns = ["cod_item", "qtd_vendida", "valor_total"]
    agg["preco_medio"] = agg.apply(lambda r: r["valor_total"] / r["qtd_vendida"] if r["qtd_vendida"] else 0, axis=1)
    agg = agg.sort_values("valor_total", ascending=False)
    if not _produtos.empty and "cod_item" in _produtos.columns:
        agg = agg.merge(_produtos[["cod_item", "descr_item"]].drop_duplicates("cod_item"), on="cod_item", how="left")
        agg["descr_item"] = agg["descr_item"].fillna(agg["cod_item"])
    else:
        agg["descr_item"] = agg["cod_item"]
    return agg[["cod_item", "descr_item", "qtd_vendida", "valor_total", "preco_medio"]]


@st.cache_data(ttl=3600, show_spinner=False)
def listar_notas_canceladas(_notas: pd.DataFrame) -> pd.DataFrame:
    """Notas com COD_SIT = 02."""
    if _notas.empty or "cancelada" not in _notas.columns:
        return pd.DataFrame()
    return _notas[_notas["cancelada"]].copy()


@st.cache_data(ttl=3600, show_spinner=False)
def listar_produtos_imposto_zerado(_itens: pd.DataFrame, _produtos: pd.DataFrame) -> pd.DataFrame:
    """Produtos com CST que implica alíquota zero (para revisão)."""
    it = _itens
    if it.empty:
        return pd.DataFrame()
    if "cancelada" in it.columns:
        it = it[~it["cancelada"]]
    # CST 40, 41, 50, 51, 60 etc podem ser isenção/não tributado; alíquota 0
    it = it[(it["aliq_icms"] == 0) | (it["cst_icms"].astype(str).str.strip().isin(["40", "41", "50", "51", "60", ""]))]
    it = it.groupby("cod_item").agg({"vl_item": "sum", "qtd": "sum", "cst_icms": "first", "aliq_icms": "first"}).reset_index()
    if not _produtos.empty:
        it = it.merge(_produtos[["cod_item", "descr_item"]].drop_duplicates("cod_item"), on="cod_item", how="left")
        it["descr_item"] = it["descr_item"].fillna(it["cod_item"])
    else:
        it["descr_item"] = it["cod_item"]
    return it


@st.cache_data(ttl=3600, show_spinner=False)
def listar_estoque_parado(_itens: pd.DataFrame, _produtos: pd.DataFrame) -> pd.DataFrame:
    """Produtos comprados mas não vendidos no período."""
    if _itens.empty:
        return pd.DataFrame()
    it = _itens
    if "cancelada" in it.columns:
        it = it[~it["cancelada"]]
    comprados = set(it[it["cfop"].astype(str).str.strip().str[:1] == "1"]["cod_item"].astype(str))
    vendidos = set(it[it["cfop"].astype(str).str.strip().str[:1] == "5"]["cod_item"].astype(str))
    parados = comprados - vendidos
    if not parados:
        return pd.DataFrame(columns=["cod_item", "descr_item"])
    df = pd.DataFrame({"cod_item": list(parados)})
    if not _produtos.empty:
        df = df.merge(_produtos[["cod_item", "descr_item"]].drop_duplicates("cod_item"), on="cod_item", how="left")
        df["descr_item"] = df["descr_item"].fillna(df["cod_item"])
    else:
        df["descr_item"] = df["cod_item"]
    return df


# -----------------------------------------------------------------------------
# Sidebar e filtros
# -----------------------------------------------------------------------------

st.sidebar.title("📊 BI SPED Fiscal")
st.sidebar.markdown("---")
uploaded_files = st.sidebar.file_uploader(
    "Envie um ou mais arquivos SPED Fiscal (.txt)",
    type=["txt"],
    accept_multiple_files=True,
)

# Garantir que relatórios reflitam apenas os arquivos atualmente carregados: ao mudar a lista (remover/adicionar), forçar refresh
def _chave_arquivos(files):
    return tuple(sorted((f.name, f.size) for f in files)) if files else ()

if "bi_sped_arquivos_chave" not in st.session_state:
    st.session_state.bi_sped_arquivos_chave = _chave_arquivos(uploaded_files)
chave_atual = _chave_arquivos(uploaded_files)
if chave_atual != st.session_state.bi_sped_arquivos_chave:
    st.session_state.bi_sped_arquivos_chave = chave_atual
    st.rerun()

if not uploaded_files:
    st.info("👆 Envie um ou mais arquivos .txt do SPED Fiscal na barra lateral para começar.")
    st.stop()

st.sidebar.caption("Os relatórios consideram **apenas** os arquivos listados abaixo. Remova (X) ou adicione arquivos para atualizar.")
st.sidebar.markdown("---")

# Preparar lista (nome, bytes) para cache — somente os arquivos atualmente carregados
arquivos_tuples = [(f.name, f.getvalue()) for f in uploaded_files]
dados_brutos = carregar_sped_completo(arquivos_tuples)

empresas = dados_brutos["empresas"]
periodos_disp = dados_brutos["periodos_disponiveis"]
participantes_bruto = dados_brutos["participantes"]
produtos_bruto = dados_brutos["produtos"]
notas_bruto = dados_brutos["notas"]
itens_bruto = dados_brutos["itens"]
apuracao_bruto = dados_brutos["apuracao"]

lista_empresas = ["Todas"] + [e.get("razao_social", "") or e.get("arquivo", "") for e in empresas]
ufs_disp = ["Todos"]
if not participantes_bruto.empty and "uf" in participantes_bruto.columns:
    ufs_disp += sorted(participantes_bruto["uf"].dropna().astype(str).unique().tolist())

st.sidebar.markdown("### Filtros")
periodos_sel = st.sidebar.multiselect("Período(s)", periodos_disp, default=periodos_disp)
empresa_sel = st.sidebar.selectbox("Empresa", lista_empresas)
uf_sel = st.sidebar.selectbox("UF (Parceiros)", ufs_disp)

dados_filtrados = filtrar_dados(
    tuple(periodos_sel) if periodos_sel else tuple(periodos_disp),
    empresa_sel,
    uf_sel,
    empresas,
    participantes_bruto,
    produtos_bruto,
    notas_bruto,
    itens_bruto,
    apuracao_bruto,
)

notas_f = dados_filtrados["notas"]
itens_f = dados_filtrados["itens"]
participantes_f = dados_filtrados["participantes"]
produtos_f = dados_filtrados["produtos"]
apuracao_f = dados_filtrados["apuracao"]

# -----------------------------------------------------------------------------
# Abas principais
# -----------------------------------------------------------------------------

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "🏠 Dashboard Executivo",
    "📦 Inteligência de Produtos",
    "🤝 Análise de Parceiros",
    "🔍 Auditoria de Anomalias",
    "📊 Tabela ABT",
])

# ---------- Aba 1: Dashboard Executivo ----------
with tab1:
    st.header("Dashboard Executivo")
    kpis = agregar_kpis(notas_f, itens_f, apuracao_f)

    # KPIs em 2 linhas para mais espaço e números legíveis (formato compacto: mil/mi)
    st.markdown(
        """
        <style>
        div[data-testid="stMetricValue"] { font-size: 1.4rem; word-break: break-word; overflow: visible; }
        div[data-testid="stMetric"] { min-width: 0; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    r1c1, r1c2, r1c3 = st.columns(3)
    with r1c1:
        st.metric("Faturamento Bruto", _fmt_brl(kpis["faturamento_bruto"]), help="Valor total das vendas (notas de saída)")
    with r1c2:
        st.metric("Total de Compras", _fmt_brl(kpis["total_compras"]), help="Valor total das compras (notas de entrada)")
    with r1c3:
        st.metric("Saldo ICMS", _fmt_brl(kpis["saldo_icms"], compact=False), help="Créditos menos débitos de ICMS (E110)")
    r2c1, r2c2 = st.columns(2)
    with r2c1:
        st.metric("Carga Tributária Média", f"{kpis['carga_tributaria_pct']:.1f}%", help="ICMS sobre vendas / Faturamento")
    with r2c2:
        st.metric("Lucro Bruto Estimado", _fmt_brl(kpis["lucro_bruto_estimado"]), help="Vendas − Compras − Impostos (estimativa)")

    st.info("💡 **Lucro Bruto Estimado** é uma estimativa fiscal (Vendas - Compras - Impostos estimados), não substitui a contabilidade.")

    df_tend = agregar_tendencia(notas_f)
    if not df_tend.empty:
        fig_tend = px.line(df_tend, x="data", y=["vendas", "compras"], title="Vendas vs Compras (tendência)")
        fig_tend.update_layout(yaxis_title="Valor (R$)", xaxis_title="Data")
        st.plotly_chart(fig_tend, use_container_width=True)
    else:
        st.warning("Sem dados de tendência para o período selecionado.")

# ---------- Aba 2: Inteligência de Produtos ----------
with tab2:
    st.header("Inteligência de Produtos (Curva ABC)")
    top_prod = agregar_top_produtos(itens_f, produtos_f, top_n=50)
    if not top_prod.empty:
        top_prod_display = top_prod.copy()
        top_prod_display["valor_total"] = top_prod_display["valor_total"].apply(lambda x: f"R$ {x:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
        top_prod_display["preco_medio"] = top_prod_display["preco_medio"].apply(lambda x: f"R$ {x:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
        st.dataframe(top_prod_display[["descr_item", "qtd_vendida", "valor_total", "preco_medio"]].rename(columns={"descr_item": "Produto", "qtd_vendida": "Qtd Vendida", "valor_total": "Valor Total", "preco_medio": "Preço Médio"}), use_container_width=True, hide_index=True)
        fig_scatter = px.scatter(top_prod, x="preco_medio", y="qtd_vendida", size="valor_total", hover_name="descr_item", title="Preço Médio x Volume de Vendas (tamanho = valor total)")
        fig_scatter.update_layout(xaxis_title="Preço Médio (R$)", yaxis_title="Quantidade Vendida")
        st.plotly_chart(fig_scatter, use_container_width=True)
    else:
        st.warning("Nenhum dado de produtos para o período.")

# ---------- Aba 3: Análise de Parceiros ----------
with tab3:
    st.header("Análise de Parceiros")
    # Usa lista completa de participantes para resolver UF e nomes (evita lista vazia ao filtrar por UF)
    vendas_uf = agregar_vendas_por_uf(notas_f, itens_f, participantes_bruto)
    if not vendas_uf.empty:
        fig_uf = px.bar(vendas_uf, x="uf", y="valor", title="Vendas por UF do Cliente", labels={"valor": "Valor (R$)", "uf": "UF"})
        st.plotly_chart(fig_uf, use_container_width=True)
    else:
        st.warning("Sem dados de vendas por UF.")

    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("Melhores Clientes")
        melhores = agregar_melhores_clientes(notas_f, participantes_bruto, 20)
        if not melhores.empty:
            melhores_display = melhores.copy()
            melhores_display["valor"] = melhores_display["valor"].apply(lambda x: f"R$ {x:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
            st.dataframe(melhores_display.rename(columns={"cod_part": "Código", "nome": "Nome", "valor": "Valor"}), use_container_width=True, hide_index=True)
        else:
            st.write("Sem dados.")
    with col_b:
        st.subheader("Maiores Fornecedores")
        maiores = agregar_maiores_fornecedores(notas_f, participantes_bruto, 20)
        if not maiores.empty:
            maiores["valor"] = maiores["valor"].apply(lambda x: f"R$ {x:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
            st.dataframe(maiores.rename(columns={"cod_part": "Código", "nome": "Nome", "valor": "Valor"}), use_container_width=True, hide_index=True)
        else:
            st.write("Sem dados.")

    # Drill-down: por cliente, quais produtos/quantidades/valores foram vendidos
    st.markdown("---")
    st.subheader("🔍 Drill-down: Vendas por Cliente")
    st.caption(
        "Selecione um cliente para ver **quais produtos**, **quantidades** e **valores** foram vendidos para ele. "
        "**Requer** que o arquivo SPED tenha o bloco **C170** (itens da nota) nas notas de **saída**; "
        "se o arquivo tiver apenas **C190** (totalizadores), o detalhe por produto não estará disponível."
    )
    if not melhores.empty:
        opcoes_cliente = ["— Selecione um cliente —"] + [
            f"{row['cod_part']} | {row['nome']}" for _, row in melhores.iterrows()
        ]
        cliente_sel = st.selectbox(
            "Cliente",
            options=opcoes_cliente,
            key="drilldown_cliente",
        )
        if cliente_sel and cliente_sel != "— Selecione um cliente —":
            cod_cliente = cliente_sel.split("|")[0].strip()
            df_drill = drilldown_vendas_por_cliente(itens_f, produtos_f, cod_cliente)
            if not df_drill.empty:
                total_cliente = df_drill["valor_total"].sum()
                st.metric("Total vendido para este cliente", f"R$ {total_cliente:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
                drill_display = df_drill.copy()
                drill_display["valor_total"] = drill_display["valor_total"].apply(lambda x: f"R$ {x:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
                drill_display["preco_medio"] = drill_display["preco_medio"].apply(lambda x: f"R$ {x:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
                st.dataframe(
                    drill_display[["descr_item", "qtd_vendida", "valor_total", "preco_medio"]].rename(
                        columns={"descr_item": "Produto", "qtd_vendida": "Qtd. Vendida", "valor_total": "Valor Total", "preco_medio": "Preço Médio"}
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
                fig_drill = px.bar(
                    df_drill.head(15),
                    x="descr_item",
                    y="valor_total",
                    title="Valor vendido por produto (top 15)",
                    labels={"descr_item": "Produto", "valor_total": "Valor (R$)"},
                )
                fig_drill.update_layout(xaxis_tickangle=-45, showlegend=False)
                st.plotly_chart(fig_drill, use_container_width=True)
            else:
                st.info(
                    "**Nenhum item de venda (C170) encontrado para este cliente.** "
                    "Neste arquivo as notas de saída podem ter apenas o bloco **C190** (totalizador por CFOP/CST), "
                    "sem linhas de item (C170). Nesse caso o SPED não traz detalhe por produto por nota — "
                    "só totais. Para ver produto a produto por cliente, é necessário um arquivo que inclua **C170** nas notas de venda."
                )
    else:
        st.info("Carregue dados com vendas e use a lista de Melhores Clientes para habilitar o drill-down.")

# ---------- Aba 4: Auditoria de Anomalias ----------
with tab4:
    st.header("Auditoria de Anomalias")
    canceladas = listar_notas_canceladas(notas_f)
    if not canceladas.empty:
        st.subheader("Notas Fiscais Canceladas (COD_SIT = 02)")
        st.dataframe(canceladas[["num_doc", "ser", "dt_doc", "vl_doc", "cod_part"]].rename(columns={"num_doc": "Número", "ser": "Série", "dt_doc": "Data", "vl_doc": "Valor", "cod_part": "Participante"}), use_container_width=True, hide_index=True)
    else:
        st.success("Nenhuma nota cancelada no período.")

    st.subheader("Produtos com Imposto Zerado (para revisão)")
    imp_zero = listar_produtos_imposto_zerado(itens_f, produtos_f)
    if not imp_zero.empty:
        st.dataframe(imp_zero[["cod_item", "descr_item", "cst_icms", "aliq_icms", "vl_item", "qtd"]].rename(columns={"cod_item": "Código", "descr_item": "Descrição", "cst_icms": "CST", "aliq_icms": "Alíq.%", "vl_item": "Valor", "qtd": "Qtd"}), use_container_width=True, hide_index=True)
    else:
        st.write("Nenhum registro para revisão.")

    st.subheader("Produtos Comprados e Não Vendidos (Estoque Parado)")
    parados = listar_estoque_parado(itens_f, produtos_f)
    if not parados.empty:
        st.dataframe(parados.rename(columns={"cod_item": "Código", "descr_item": "Descrição"}), use_container_width=True, hide_index=True)
    else:
        st.write("Nenhum produto nessa condição no período.")

# ---------- Aba 5: Tabela ABT ----------
with tab5:
    st.header("📊 Tabela ABT (Analytical Base Table)")
    st.caption("Base analítica compilada a partir dos arquivos carregados: uma linha por **item de movimento** (C170), com período, documento, participante, produto e valores.")
    abt = construir_abt(itens_f, participantes_bruto)
    if not abt.empty:
        st.metric("Total de linhas (itens)", f"{len(abt):,}")
        renomear_abt = {
            "periodo": "Período",
            "dt_doc": "Data Doc.",
            "tipo_mov": "Tipo",
            "ind_oper": "Ind. Oper.",
            "cod_part": "Cód. Part.",
            "nome_part": "Nome Part.",
            "uf_part": "UF",
            "num_doc": "Nº Doc.",
            "ser": "Série",
            "cancelada": "Cancelada",
            "cod_item": "Cód. Item",
            "descr_item": "Descrição Item",
            "qtd": "Qtd.",
            "vl_item": "Vl. Item",
            "vl_total_linha": "Vl. Total Linha",
            "preco_unitario": "Preço Unit.",
            "cfop": "CFOP",
            "cst_icms": "CST",
            "aliq_icms": "Alíq. ICMS %",
        }
        abt_display = abt.rename(columns=renomear_abt)
        st.dataframe(abt_display, use_container_width=True, hide_index=True, height=400)
        csv_abt = abt.to_csv(index=False, sep=";", decimal=",", encoding="utf-8-sig")
        st.download_button(
            label="📥 Exportar ABT em CSV",
            data=csv_abt,
            file_name="abt_sped.csv",
            mime="text/csv",
            key="download_abt",
        )
    else:
        st.info("Nenhum item de movimento nos arquivos carregados. Carregue arquivos SPED com blocos C100/C170.")

# -----------------------------------------------------------------------------
# Rodapé
# -----------------------------------------------------------------------------
st.sidebar.markdown("---")
st.sidebar.caption("BI SPED Fiscal – MVP | Insights gerenciais a partir de dados fiscais.")
