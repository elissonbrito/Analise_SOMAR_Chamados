import pandas as pd
import numpy as np
import dash
from dash import dcc, html, Input, Output, dash_table
import plotly.express as px

# =========================
# CONFIG
# =========================
ARQUIVO = "dados.xlsx"
LIMITE_NAO_RESOLVE = 20  # dias em aberto para entrar no "não resolve"

status_finalizados = {
    "finalizado", "finalizada", "concluido", "concluida", "concluído", "concluída",
    "encerrado", "encerrada", "resolvido", "resolvida", "atendido", "atendida"
}

# =========================
# LOAD + PREP
# =========================
dados = pd.read_excel(ARQUIVO)

# limpar colunas opcionais
dados = dados.drop(columns=['Protocolo', 'Tipo de Requisição', 'Origem', 'Nome', 'Diretoria'], errors="ignore")

# datas
dados["Data de Abertura"] = pd.to_datetime(dados["Data de Abertura"], errors="coerce", dayfirst=True)
dados["Data de Aprovação pela Ouvidoria"] = pd.to_datetime(dados["Data de Aprovação pela Ouvidoria"], errors="coerce", dayfirst=True)

# status normalizado
dados["Situação do Atendimento"] = dados["Situação do Atendimento"].astype(str).str.strip().str.lower()
dados["is_finalizado"] = dados["Situação do Atendimento"].isin(status_finalizados)

# tempo total (contando hoje)
hoje = pd.Timestamp.today().normalize()
dados["data_fim_padrao"] = np.where(
    dados["is_finalizado"] & dados["Data de Aprovação pela Ouvidoria"].notna(),
    dados["Data de Aprovação pela Ouvidoria"],
    hoje
)
dados["data_fim_padrao"] = pd.to_datetime(dados["data_fim_padrao"], errors="coerce")

dados["tempo_total_dias"] = (dados["data_fim_padrao"] - dados["Data de Abertura"]).dt.days + 1
dados["dias_em_aberto"] = (hoje - dados["Data de Abertura"]).dt.days + 1  # idade em aberto contando hoje
dados["flag_nao_resolve"] = (~dados["is_finalizado"]) & (dados["dias_em_aberto"] >= LIMITE_NAO_RESOLVE)

# =========================
# COMPILAÇÃO POR CONTRATO
# =========================
dados["categoria_norm"] = dados["Categoria"].astype(str).str.lower()
dados["subcategoria_norm"] = dados["Subcategoria"].astype(str).str.lower()

def classificar_servico_contrato(categoria, subcategoria):
    texto = f"{categoria} {subcategoria}".lower()

    # 1) Capina / Roçada
    if any(p in texto for p in ["capina", "roçada", "rocada"]):
        return "Capina / Roçada"

    # 2) Lavagem e Varrição de Vias
    if any(p in texto for p in ["varri", "lavagem", "lavar", "limpeza de vias", "asseio"]):
        return "Lavagem e Varrição de Vias"

    # 3) Raspagem e Pintura de Meio-fio
    if any(p in texto for p in ["raspagem", "raspar", "pintura", "meio-fio", "meio fio"]):
        # se quiser ser mais restritivo, pode exigir "meio" junto:
        # if ("pintura" in texto or "raspagem" in texto) and ("meio-fio" in texto or "meio fio" in texto):
        return "Raspagem e Pintura de Meio-fio"

    return "Outros Serviços"

dados["servico_compilado"] = dados.apply(
    lambda r: classificar_servico_contrato(r["Categoria"], r["Subcategoria"]),
    axis=1
)

# =========================
# DASH APP
# =========================
app = dash.Dash(__name__)
app.title = "Dashboard — Conservação / Ouvidoria"

def _opts(series):
    vals = sorted([v for v in series.dropna().unique()])
    return [{"label": v, "value": v} for v in vals]

contratos_op = _opts(dados["servico_compilado"])
nucleos_op = _opts(dados["Núcleo"])
status_op = [
    {"label": "Em aberto", "value": "aberto"},
    {"label": "Finalizado", "value": "finalizado"},
]

def kpi_card(title, value):
    return html.Div(
        [
            html.Div(title, style={"fontSize": "12px", "opacity": 0.8}),
            html.Div(value, style={"fontSize": "26px", "fontWeight": "700"}),
        ],
        style={
            "border": "1px solid #e5e7eb",
            "borderRadius": "12px",
            "padding": "12px 14px",
            "background": "white",
        }
    )

app.layout = html.Div(
    style={"fontFamily": "Arial, sans-serif", "background": "#f6f7f9", "padding": "16px"},
    children=[
        html.H2("Dashboard — Chamados por Contrato (Serviço Compilado)", style={"margin": "0 0 8px 0"}),

        # filtros
        html.Div(
            style={"display": "grid", "gridTemplateColumns": "1fr 1fr 1fr", "gap": "10px", "marginBottom": "10px"},
            children=[
                dcc.Dropdown(
                    id="filtro-contrato",
                    options=contratos_op,
                    multi=True,
                    placeholder="Filtrar por Contrato (Serviço Compilado)"
                ),
                dcc.Dropdown(
                    id="filtro-nucleo",
                    options=nucleos_op,
                    multi=True,
                    placeholder="Filtrar por Núcleo"
                ),
                dcc.Dropdown(
                    id="filtro-status",
                    options=status_op,
                    multi=True,
                    placeholder="Filtrar por Situação"
                ),
            ],
        ),

        # KPIs
        html.Div(
            id="kpis",
            style={"display": "grid", "gridTemplateColumns": "repeat(4, 1fr)", "gap": "10px", "marginBottom": "10px"},
        ),

        # gráficos principais
        html.Div(
            style={"display": "grid", "gridTemplateColumns": "1fr 1fr", "gap": "10px"},
            children=[
                html.Div([dcc.Graph(id="g-vol-contrato")], style={"background": "white", "borderRadius": "12px", "padding": "6px"}),
                html.Div([dcc.Graph(id="g-tempo-contrato")], style={"background": "white", "borderRadius": "12px", "padding": "6px"}),
                html.Div([dcc.Graph(id="g-tempo-nucleo")], style={"background": "white", "borderRadius": "12px", "padding": "6px"}),
                html.Div([dcc.Graph(id="g-dist-tempo")], style={"background": "white", "borderRadius": "12px", "padding": "6px"}),
            ],
        ),

        html.H3(f"Top 20 chamados em aberto mais antigos (>= {LIMITE_NAO_RESOLVE} dias marcado como 'não resolve')",
                style={"marginTop": "14px"}),

        html.Div(
            style={"background": "white", "borderRadius": "12px", "padding": "10px", "border": "1px solid #e5e7eb"},
            children=[
                dash_table.DataTable(
                    id="tabela-antigos",
                    page_size=20,
                    style_table={"overflowX": "auto"},
                    style_cell={"fontFamily": "Arial", "fontSize": "12px", "padding": "6px", "whiteSpace": "normal"},
                    style_header={"fontWeight": "700", "backgroundColor": "#f3f4f6"},
                    sort_action="native",
                    filter_action="native",
                )
            ]
        ),
    ]
)

@app.callback(
    Output("kpis", "children"),
    Output("g-vol-contrato", "figure"),
    Output("g-tempo-contrato", "figure"),
    Output("g-tempo-nucleo", "figure"),
    Output("g-dist-tempo", "figure"),
    Output("tabela-antigos", "data"),
    Output("tabela-antigos", "columns"),
    Input("filtro-contrato", "value"),
    Input("filtro-nucleo", "value"),
    Input("filtro-status", "value"),
)
def atualizar(contratos_sel, nucleos_sel, status_sel):
    df = dados.copy()

    # filtros
    if contratos_sel:
        df = df[df["servico_compilado"].isin(contratos_sel)]
    if nucleos_sel:
        df = df[df["Núcleo"].isin(nucleos_sel)]
    if status_sel:
        if "aberto" in status_sel and "finalizado" not in status_sel:
            df = df[~df["is_finalizado"]]
        elif "finalizado" in status_sel and "aberto" not in status_sel:
            df = df[df["is_finalizado"]]

    # KPIs
    total = len(df)
    abertos = int((~df["is_finalizado"]).sum())
    finalizados = int((df["is_finalizado"]).sum())
    nao_resolve = int(df["flag_nao_resolve"].sum())

    kpis = [
        kpi_card("Total de chamados (filtro)", f"{total:,}".replace(",", ".")),
        kpi_card("Em aberto", f"{abertos:,}".replace(",", ".")),
        kpi_card("Finalizados", f"{finalizados:,}".replace(",", ".")),
        kpi_card(f"Não resolve (>= {LIMITE_NAO_RESOLVE} dias)", f"{nao_resolve:,}".replace(",", ".")),
    ]

    # 1) Volume por contrato + percentual
    vol = df.groupby("servico_compilado").size().reset_index(name="qtd")
    if len(vol) == 0:
        vol = pd.DataFrame({"servico_compilado": [], "qtd": [], "percentual": []})
    else:
        vol["percentual"] = (vol["qtd"] / vol["qtd"].sum() * 100).round(2)
        vol = vol.sort_values("qtd", ascending=False)

    fig_vol = px.bar(
        vol, x="servico_compilado", y="qtd",
        title="Volume por Contrato (Serviço Compilado)",
        hover_data=["percentual"]
    )
    fig_vol.update_layout(xaxis_title="", yaxis_title="Chamados", xaxis_tickangle=-15)

    # 2) Tempo por contrato (mediana) + backlog
    tempo_contrato = (
        df.groupby("servico_compilado")
        .agg(
            mediana_dias=("tempo_total_dias", "median"),
            media_dias=("tempo_total_dias", "mean"),
            p75=("tempo_total_dias", lambda s: s.quantile(0.75)),
            qtd=("tempo_total_dias", "size"),
            qtd_abertos=("is_finalizado", lambda s: (~s).sum()),
        )
        .reset_index()
        .sort_values("mediana_dias", ascending=False)
    )
    fig_tc = px.bar(
        tempo_contrato, x="servico_compilado", y="mediana_dias",
        color="qtd_abertos",
        title="Tempo por Contrato (Mediana de dias — inclui hoje)",
        hover_data=["qtd", "media_dias", "p75", "qtd_abertos"]
    )
    fig_tc.update_layout(xaxis_title="", yaxis_title="Mediana (dias)", xaxis_tickangle=-15)

    # 3) Tempo por núcleo (mediana) + backlog
    tempo_nucleo = (
        df.groupby("Núcleo")
        .agg(
            mediana_dias=("tempo_total_dias", "median"),
            qtd=("tempo_total_dias", "size"),
            backlog=("is_finalizado", lambda s: (~s).sum()),
        )
        .reset_index()
        .sort_values("mediana_dias", ascending=False)
        .head(15)
    )
    fig_nuc = px.bar(
        tempo_nucleo, x="Núcleo", y="mediana_dias",
        color="backlog",
        title="Top 15 Núcleos por tempo (Mediana de dias)",
        hover_data=["qtd", "backlog"]
    )
    fig_nuc.update_layout(xaxis_title="", yaxis_title="Mediana (dias)", xaxis_tickangle=-20)

    # 4) Distribuição do tempo (hist)
    fig_dist = px.histogram(
        df,
        x="tempo_total_dias",
        color="servico_compilado",
        title="Distribuição do tempo total (dias) por contrato"
    )
    fig_dist.update_layout(xaxis_title="Tempo total (dias)", yaxis_title="Chamados")

    # Tabela: top antigos em aberto
    antigos = df[~df["is_finalizado"]].copy()
    antigos = antigos.sort_values("dias_em_aberto", ascending=False).head(20)

    cols = ["Data de Abertura", "dias_em_aberto", "servico_compilado", "Núcleo", "Categoria", "Subcategoria", "Situação do Atendimento", "flag_nao_resolve"]
    cols = [c for c in cols if c in antigos.columns]

    data = antigos[cols].to_dict("records")
    columns = [{"name": c, "id": c} for c in cols]

    return kpis, fig_vol, fig_tc, fig_nuc, fig_dist, data, columns

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=8050)


