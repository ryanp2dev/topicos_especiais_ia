import streamlit as st
import pandas as pd
import plotly.express as px
import unicodedata

# 1. CONFIGURAÇÃO DA PÁGINA
st.set_page_config(page_title="Performance de Fornecedores PRO", layout="wide")

# CSS PARA DESIGN PRETO TOTAL
st.markdown("""
    <style>
   
    [data-testid="stSidebar"] { background-color: #050505 !important; border-right: 1px solid #333333; }
   
    /* Cabeçalho fixo para as tabelas */
    thead tr th {
        position: sticky !important;
        top: 0 !important;
        background-color: #111111 !important;
        color: white !important;
        z-index: 1000 !important;
    }
    </style>
    """, unsafe_allow_html=True)

def normalizar(txt):
    if not isinstance(txt, str): return str(txt)
    txt = txt.strip().upper()
    nfkd = unicodedata.normalize('NFKD', txt)
    return "".join([c for c in nfkd if not unicodedata.combining(c)])

# 2. CARREGAMENTO E TRATAMENTO
@st.cache_data
def carregar_dados_completos():
    arquivo = 'dados.xlsx' 
    try:
        df_resumo = pd.read_excel(arquivo, sheet_name='Total', engine='openpyxl')
        df_bruto = pd.read_excel(arquivo, sheet_name='Respostas ao formulário 1', engine='openpyxl')
        return df_resumo, df_bruto
    except Exception as e:
        st.error(f"Erro ao carregar o arquivo: {e}")
        return None, None

try:
    df_raw, df_excel = carregar_dados_completos()

    if df_raw is not None:
        df_raw.columns = [c.strip() for c in df_raw.columns]
        novas_colunas = {}
        for col in df_raw.columns:
            col_limpa = normalizar(col)
            if 'NOME' in col_limpa and 'FORNECEDOR' in col_limpa:
                novas_colunas[col] = 'FORNECEDOR'
            elif 'SOMA' in col_limpa or 'PONTUACAO' in col_limpa:
                novas_colunas[col] = 'TOTAL'
            elif 'MEDIA' in col_limpa:
                novas_colunas[col] = col.strip()

        df = df_raw.rename(columns=novas_colunas)
        col_forn = 'FORNECEDOR'
        col_total = 'TOTAL'
        
        # Definindo os 5 eixos (Incluindo Trabalhista)
        cols_notas = [c for c in df.columns if 'Média' in c and c != col_total]

        for col in cols_notas + ([col_total] if col_total in df.columns else []):
            if df[col].dtype == 'object':
                df[col] = df[col].astype(str).str.replace(',', '.')
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)

        # Lógica de Situação (Apenas para uso interno e ranking)
        def definir_situacao(nota, max_n):
            if max_n == 0: return "⚪ N/A"
            perc = (nota / max_n) * 100
            if perc >= 85: return "🟢 Excelente"
            elif perc >= 60: return "🟡 Regular"
            else: return "🔴 Crítico"

        max_nota = df[col_total].max()
        df['Situação'] = df[col_total].apply(lambda x: definir_situacao(x, max_nota))
        df['Media_Categorias'] = df[cols_notas].mean(axis=1)

        # --- SIDEBAR ---
        st.sidebar.title("🔍 Filtros")
        todos_forn = df[col_forn].unique().tolist()
        selecionados = st.sidebar.multiselect("Filtrar Fornecedores:", todos_forn, default=todos_forn)
        categoria_sidebar = st.sidebar.selectbox("Filtro por Categoria:", ["Geral (Total)"] + cols_notas)
        
        df_filt = df[df[col_forn].isin(selecionados)]

        st.title("🛡️ Dashboard de Performance Técnica")
        
        tab1, tab2, tab3, tab4 = st.tabs([
            "🎯 Ranking & Notas", 
            "🌐 Panorama Geral",
            "🆚 Comparativo",
            "📋 Dados Brutos"
        ])

        with tab1:
            st.subheader(f"Visão Atual: {categoria_sidebar}")
            col_ranking = col_total if categoria_sidebar == "Geral (Total)" else categoria_sidebar
            
            # 1. Ranking Superior (COM SITUAÇÃO/STATUS)
            st.dataframe(
                df_filt[[col_forn, 'Situação', col_ranking]].sort_values(by=col_ranking, ascending=False),
                column_config={
                    col_forn: "Fornecedor",
                    "Situação": st.column_config.TextColumn("Status", width="small"),
                    col_ranking: st.column_config.ProgressColumn(
                        "Nota", 
                        format="%.1f", 
                        min_value=0, 
                        max_value=float(df[col_ranking].max())
                    )
                },
                hide_index=True, width='stretch', height=400
            )

            st.divider()
            
            # 2. Tabela Detalhada (SEM SITUAÇÃO)
            st.subheader("📋 Tabela de Indicadores (5 Eixos)")
            st.dataframe(
                df_filt[[col_forn] + cols_notas + [col_total]].sort_values(by=col_total, ascending=False).style.background_gradient(cmap='RdYlGn', subset=cols_notas + [col_total]),
                width='stretch', height=450
            )

        with tab2:
            st.subheader("🌐 Matriz de Distribuição")
            fig = px.scatter(
                df_filt, x=col_total, y='Media_Categorias',
                hover_name=col_forn, size=col_total, color='Situação',
                color_discrete_map={"🟢 Excelente": "#10B981", "🟡 Regular": "#F59E0B", "🔴 Crítico": "#EF4444"}
            )
            fig.update_layout(template="plotly_dark", paper_bgcolor='#000000', plot_bgcolor='#000000', height=600)
            st.plotly_chart(fig, width='stretch')

        with tab3:
            st.subheader("🆚 Comparativo Lado a Lado")
            c1, c2 = st.columns(2)
            f1 = c1.selectbox("Selecione Empresa A:", todos_forn, index=0)
            f2 = c2.selectbox("Selecione Empresa B:", todos_forn, index=min(1, len(todos_forn)-1))
            
            if f1 and f2:
                # CORREÇÃO AQUI: var_name define o nome da coluna das categorias
                d_comp = df[df[col_forn].isin([f1, f2])][[col_forn] + cols_notas].melt(
                    id_vars=col_forn, 
                    var_name='Categorias', 
                    value_name='Nota'
                )
                
                # Ajustamos o x='Categorias' e y='Nota' para bater com os nomes acima
                fig_bar = px.bar(
                    d_comp, 
                    x='Categorias', 
                    y='Nota', 
                    color=col_forn, 
                    barmode='group',
                    color_discrete_map={f1: '#FF4B4B', f2: '#1C83E1'}, 
                    text_auto='.1f',
                    labels={'Categorias': ''} # Isso remove o título do eixo X para ficar mais limpo
                )
                
                fig_bar.update_layout(
                    template="plotly_dark", 
                    paper_bgcolor='#000000', 
                    plot_bgcolor='#000000',
                    xaxis_title=None, # Remove o nome "Categorias" do eixo se preferir
                    yaxis_title="Nota"
                )
                st.plotly_chart(fig_bar, width='stretch')

        with tab4:
            st.subheader("📋 Planilha Original")
            st.dataframe(df_excel, width='stretch', height=600)

except Exception as e:
    st.error(f"Erro: {e}")