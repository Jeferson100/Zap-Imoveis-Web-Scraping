import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import os
import numpy as np
from scipy.stats import pearsonr, spearmanr
from pathlib import Path
from app_streamlit_2 import gerar_pagina_predicao, CIDADE_POI
from funcoes_limpando_dados_imoveis import deduplicar_manter_fonte_prioritaria
import json

FONTES_ZAP_VIVA = ['zap_imoveis', 'viva_real']


def remover_outliers(df, colunas):
    mascara = pd.Series(True, index=df.index)
    for col in colunas:
        Q1  = df[col].quantile(0.25)
        Q3  = df[col].quantile(0.75)
        IQR = Q3 - Q1
        mascara &= df[col].between(Q1 - 1.5 * IQR, Q3 + 1.5 * IQR)
    return df[mascara]


def carregar_mais_recentes_por_fonte(cidade_path: str, prefixo_name: str, base_dir: Path | None = None):
    if base_dir is None:
        #base_dir = Path.cwd().parent
        base_dir = Path(__file__).resolve().parent.parent

    pasta = base_dir / 'dados' / cidade_path
    
    arquivos = list(pasta.glob(f'{prefixo_name}_imoveis_limpo_*.parquet'))

    mais_recentes_por_fonte = {}
    for arquivo in arquivos:
        partes = arquivo.stem.split('_')
        portal = partes[-2]
        data = partes[-1]

        anterior = mais_recentes_por_fonte.get(portal)
        if anterior is None or data > anterior.stem.split('_')[-1]:
            mais_recentes_por_fonte[portal] = arquivo

    dfs = []
    for portal, caminho in mais_recentes_por_fonte.items():
        try:
            df_temp = pd.read_parquet(caminho)
            dfs.append(df_temp)
            print(f"Carregado {portal} mais recente: {caminho.name}")
        except Exception as e:
            print(f"Erro ao ler {caminho.name}: {e}")

    if not dfs:
        raise FileNotFoundError(f"Nenhum arquivo encontrado em {pasta} com prefixo {prefixo_name}")

    df = pd.concat(dfs, ignore_index=True)

    colunas_dedup = [
        'valor_imovel', 'rua', 'bairro', 'metragem',
        'quartos', 'preco_por_m2', 'banheiros', 'lat', 'lng'
    ]
    colunas_dedup = [c for c in colunas_dedup if c in df.columns]

    # Mesmo desempate do pipeline: a ordem de `mais_recentes_por_fonte` vem de glob()
    # sem ordenar, entao o keep='first' antigo escolhia a fonte ao acaso entre maquinas
    # -- e descartava justamente a linha do imovelweb, a unica com 'idade'.
    df_limpo = deduplicar_manter_fonte_prioritaria(df, colunas_dedup)

    data_mais_recente = max(
        arquivo.stem.split('_')[-1]
        for arquivo in mais_recentes_por_fonte.values()
    )

    return df_limpo, data_mais_recente


def gerar_pagina_analise_imoveis(cidade_pth, cidade_nome, prefixo_arquivo, df=None, data_mais_recente=None, habilitar_predicao=True, sufixo_titulo="Zap Imóveis", habilitar_aluguel=False):
    """
    Função para gerar automaticamente a estrutura da página de análise.
    cidade_nome: Ex: "Joinville"
    prefixo_arquivo: Ex: "zap_imoveis_joinville"
    """
    st.set_page_config(page_title=f"Análise de Imóveis {cidade_nome}", layout="wide")

    opcoes = ["Análise"]
    if habilitar_aluguel:
        opcoes.append("Aluguéis")
    if habilitar_predicao:
        opcoes.append("Predição")

    modo = st.sidebar.radio("Modo", opcoes) if len(opcoes) > 1 else "Análise"

    prefixo_uso = prefixo_arquivo
    sufixo_uso  = sufixo_titulo

    if modo == "Aluguéis":
        prefixo_uso = prefixo_arquivo + "_aluguel"
        sufixo_uso  = "Aluguéis"
    elif modo == "Predição":
        cidade_pasta = cidade_pth.split("/")[0]
        cidade_nome_poi = CIDADE_POI.get(cidade_pasta, cidade_nome)
        gerar_pagina_predicao(cidade_pth, prefixo_arquivo, cidade_nome_poi)
        return

    st.markdown("""
        <style>
        [data-testid="stMetricValue"] {
            font-size: 1.8rem;
            color: #1f77b4;
        }
        </style>
        """, unsafe_allow_html=True)
    
    key_base = f"{cidade_nome.lower()}_{prefixo_uso.replace('/', '_').replace(' ', '_')}"

    if df is not None:
        key_df = f"df_{key_base}"
        if key_df not in st.session_state:
            st.session_state[key_df] = df
    else:

        BASE_DIR = Path(__file__).resolve().parent.parent

        pasta = BASE_DIR / 'dados' / cidade_pth
        
        try:
            #arquivos = list(pasta.glob(f'{prefixo_arquivo}_com_ind_local_*.parquet'))
                
            #arquivo_mais_recente = max(arquivos, key=lambda f: f.stem.split('_')[-1])
            
            arquivos = list(pasta.glob(f'{prefixo_uso}_imoveis_limpo_*.parquet'))
            if not arquivos:
                st.error(f"Nenhum arquivo encontrado com prefixo '{prefixo_uso}' em '{pasta}'.")
                return
            arquivo_mais_recente = max(arquivos, key=lambda f: f.stem.split('_')[-1])
        
            data_mais_recente = arquivo_mais_recente.stem.split('_')[-1]
            
        except Exception:
            st.error(f"Erro: Não foi possível encontrar arquivos com prefixo '{prefixo_uso}' em '{pasta}'. Verifique se os arquivos estão no local correto e seguem o padrão de nomenclatura.")
            return
                
        key_df = f"df_{key_base}"
        
        if key_df not in st.session_state:
            st.session_state[key_df] = pd.read_parquet(arquivo_mais_recente)
        
    df_base = st.session_state[key_df].copy()
    df = df_base.copy()
    
    try:
        flip_dir = BASE_DIR / "dados" / cidade_pth
        flip_files = sorted(flip_dir.glob("*avaliacao_flip*.parquet"))
        if flip_files:
            df_flip = pd.concat(
                [pd.read_parquet(f) for f in flip_files], ignore_index=True
            )
            df_flip = df_flip.drop_duplicates(subset=["url"])
            df = df.merge(
                df_flip[["url", "score_potencial_flip", "potencial_house_flip", "justificativa"]],
                on="url", how="left",
            )
    except Exception:
        pass
    
    superior = df['preco_por_m2'].quantile(0.996)

    df['preco_por_m2'] = df['preco_por_m2'].replace([np.inf, -np.inf], np.nan)
    
    mediana = df['preco_por_m2'].median()
    
    preco_metro_median = int(mediana) if pd.notna(mediana) else 0

    #preco_metro_median= df['preco_por_m2'].median().astype(int)

    df['preco_por_m2'] = df['preco_por_m2'].fillna(preco_metro_median).astype(int)

    df["p50_bairro"] = df["p50_bairro"].replace(0, np.nan)
    df["desvio_mediana"] = round((df["preco_por_m2"] - df["p50_bairro"]) / df["p50_bairro"], 2)

    if pd.notna(superior):
        df = df[df['preco_por_m2'] < superior].astype({'preco_por_m2': int})
            
    if 'score' in df.columns:
        df = df.rename(columns={'score': 'indice_localizacao'})
    
    cols_num = ['preco_por_m2', 'quartos', 'metragem', 'desvio_mediana', 'vagas']
    
    df[cols_num] = df[cols_num].fillna(0)

    st.title(f"🏠 Análise de Imóveis {cidade_nome} - {sufixo_uso}")

    st.subheader(f'Atualizado em: {data_mais_recente}')
    
    """def _clear_all():
        # Zera as seleções dos multiselects atribuindo uma lista vazia
        for k in ['bairro_sel', 'tipo_sel', 'rua_sel', 'faixa_sel', 'fonte_sel']:
            if k in st.session_state:
                st.session_state[k] = []
            
        # 2. Reseta explicitamente os valores min/max dos inputs numéricos para o total do df original
        st.session_state['preco_min_num'] = int(df['preco_por_m2'].min())
        st.session_state['preco_max_num'] = int(df['preco_por_m2'].max())
        
        st.session_state['quartos_min'] = int(df['quartos'].min())
        st.session_state['quartos_max'] = int(df['quartos'].max())
        
        st.session_state['area_min'] = int(df['metragem'].min())
        st.session_state['area_max'] = int(df['metragem'].max())
        
        st.session_state['valor_min'] = float(df['valor_imovel'].min())
        st.session_state['valor_max'] = float(df['valor_imovel'].max())
        
        st.session_state['vagas_min'] = int(df['vagas'].min())
        st.session_state['vagas_max'] = int(df['vagas'].max())
        
        st.session_state['desvio_min'] = float(df['desvio_mediana'].min())
        st.session_state['desvio_max'] = float(df['desvio_mediana'].max())

    st.sidebar.header('Filtros')
    
    st.sidebar.button('🔄 Limpar Filtros', use_container_width=True, key='btn_zerar_tudo', on_click=_clear_all)

    # --- 1. SELEÇÕES DE CATEGORIA ---
    bairros_opcoes = sorted(df['bairro'].unique().tolist())
    st.sidebar.markdown('**Bairro:**')
    bairro_selecionado = st.sidebar.multiselect('', bairros_opcoes, label_visibility="collapsed", key='bairro_sel')

    tipos_opcoes = sorted(df['tipo_imovel'].unique().tolist())
    st.sidebar.markdown('**Tipo de imóvel:**')
    tipo_selecionado = st.sidebar.multiselect('', tipos_opcoes, label_visibility="collapsed", key='tipo_sel')

    rua_opcoes = sorted(df['rua'].unique().tolist())
    st.sidebar.markdown('**Rua:**')
    rua_selecionada = st.sidebar.multiselect('', rua_opcoes, label_visibility="collapsed", key='rua_sel')

    # DataFrame intermediário focado APENAS no filtro categórico
    df_cat = df.copy()
    if bairro_selecionado:
        df_cat = df_cat[df_cat['bairro'].isin(bairro_selecionado)]
    if tipo_selecionado:
        df_cat = df_cat[df_cat['tipo_imovel'].isin(tipo_selecionado)]
    if rua_selecionada:
        df_cat = df_cat[df_cat['rua'].isin(rua_selecionada)]

    # --- 2. FILTROS NUMÉRICOS (DINÂMICOS BASEADOS EM df_cat) ---

    # Função auxiliar para pegar min/max dinâmicos com fallback de segurança
    def get_bounds(df_sub, col, is_float=False):
        if df_sub.empty:
            v_min, v_max = df[col].min(), df[col].max()
        else:
            v_min, v_max = df_sub[col].min(), df_sub[col].max()
        return float(v_min) if is_float else int(v_min), float(v_max) if is_float else int(v_max)

    # Preço por m²
    min_m2, max_m2 = get_bounds(df_cat, 'preco_por_m2')
    st.sidebar.markdown('**Preço por metro quadrado(R$):**')
    col_min, col_max = st.sidebar.columns(2)
    # Usando key dinâmica para resetar o estado visual do componente quando a categoria muda
    cat_key = f"{len(bairro_selecionado)}_{len(tipo_selecionado)}_{len(rua_selecionada)}"

    preco_min = col_min.number_input('Mín R$', min_value=min_m2, max_value=max_m2, value=min_m2, step=100, key=f'preco_min_{cat_key}')
    preco_max = col_max.number_input('Máx R$', min_value=min_m2, max_value=max_m2, value=max_m2, step=100, key=f'preco_max_{cat_key}')

    # Quartos
    q_min, q_max = get_bounds(df_cat, 'quartos')
    st.sidebar.markdown('**Número de quartos:**')
    cq1, cq2 = st.sidebar.columns(2)
    quartos_min = cq1.number_input('Mín quartos', min_value=q_min, max_value=q_max, value=q_min, step=1, key=f'quartos_min_{cat_key}')
    quartos_max = cq2.number_input('Máx quartos', min_value=q_min, max_value=q_max, value=q_max, step=1, key=f'quartos_max_{cat_key}')

    # Metragem
    a_min, a_max = get_bounds(df_cat, 'metragem')
    st.sidebar.markdown('**Metragem:**')
    ca1, ca2 = st.sidebar.columns(2)
    area_min = ca1.number_input('Mín m²', min_value=a_min, max_value=a_max, value=a_min, step=10, key=f'area_min_{cat_key}')
    area_max = ca2.number_input('Máx m²', min_value=a_min, max_value=a_max, value=a_max, step=10, key=f'area_max_{cat_key}')

    # Valor Imóvel
    v_min, v_max = get_bounds(df_cat, 'valor_imovel', is_float=True)
    st.sidebar.markdown('**Valor do imóvel (R$):**')
    cv1, cv2 = st.sidebar.columns(2)
    valor_min = cv1.number_input('Mín R$', min_value=v_min, max_value=v_max, value=v_min, step=1000.0, key=f'valor_min_{cat_key}')
    valor_max = cv2.number_input('Máx R$', min_value=v_min, max_value=v_max, value=v_max, step=1000.0, key=f'valor_max_{cat_key}')

    # Vagas
    vg_min, vg_max = get_bounds(df_cat, 'vagas')
    st.sidebar.markdown('**Vagas de Garagens:**')
    cg1, cg2 = st.sidebar.columns(2)
    vaga_garagem_min = cg1.number_input('Mín vagas', min_value=vg_min, max_value=vg_max, value=vg_min, step=1, key=f'vagas_min_{cat_key}')
    vaga_garagem_max = cg2.number_input('Máx vagas', min_value=vg_min, max_value=vg_max, value=vg_max, step=1, key=f'vagas_max_{cat_key}')

    # Desvio Mediana
    d_min, d_max = get_bounds(df_cat, 'desvio_mediana', is_float=True)
    st.sidebar.markdown('**Desvio da mediana do bairro:**')
    cd1, cd2 = st.sidebar.columns(2)
    desvio_mediana_min = cd1.number_input('Mín desvio', min_value=d_min, max_value=d_max, value=d_min, step=0.1, key=f'desvio_min_{cat_key}')
    desvio_mediana_max = cd2.number_input('Máx desvio', min_value=d_min, max_value=d_max, value=d_max, step=0.1, key=f'desvio_max_{cat_key}')

    # --- 3. APLICAÇÃO FINAL DOS FILTROS ---
    df_filtrado = df_cat[
        (df_cat['preco_por_m2'] >= min(preco_min, preco_max)) &
        (df_cat['preco_por_m2'] <= max(preco_min, preco_max)) &
        (df_cat['quartos'] >= min(quartos_min, quartos_max)) &
        (df_cat['quartos'] <= max(quartos_min, quartos_max)) &
        (df_cat['metragem'] >= min(area_min, area_max)) &
        (df_cat['metragem'] <= max(area_min, area_max)) &
        (df_cat['valor_imovel'] >= min(valor_min, valor_max)) &
        (df_cat['valor_imovel'] <= max(valor_min, valor_max)) &
        (df_cat['desvio_mediana'] >= min(desvio_mediana_min, desvio_mediana_max)) &
        (df_cat['desvio_mediana'] <= max(desvio_mediana_min, desvio_mediana_max)) &
        (df_cat['vagas'] >= min(vaga_garagem_min, vaga_garagem_max)) &
        (df_cat['vagas'] <= max(vaga_garagem_min, vaga_garagem_max))
    ]

    # Demais seleções secundárias (Fonte e Faixa)
    fonte_opcoes = sorted(df['fonte'].unique().tolist())
    st.sidebar.markdown('**Fonte:**')
    fonte_selecionada = st.sidebar.multiselect('', fonte_opcoes, label_visibility="collapsed", key='fonte_sel')

    faixas_opcoes = sorted(df['faixa'].unique().tolist())
    st.sidebar.markdown('**Faixa:**')
    faixas_selecionado = st.sidebar.multiselect('', faixas_opcoes, label_visibility="collapsed", key='faixa_sel')

    if fonte_selecionada:
        df_filtrado = df_filtrado[df_filtrado['fonte'].isin(fonte_selecionada)]

    if faixas_selecionado:
        df_filtrado = df_filtrado[df_filtrado['faixa'].isin(faixas_selecionado)]"""
    
    if 'reset_counter' not in st.session_state:
        st.session_state['reset_counter'] = 0

    def _clear_all():
        # 1. Zera todas as seleções dos multiselects
        multiselect_keys = ['bairro_sel', 'tipo_sel', 'rua_sel', 'faixa_sel', 'fonte_sel']
        for k in multiselect_keys:
            if k in st.session_state:
                st.session_state[k] = []
                
        # 2. Incrementa o contador para forçar a recriação das chaves
        st.session_state['reset_counter'] += 1
        r_id = st.session_state['reset_counter']
        
        # 3. Força os valores dos number_inputs a voltarem para o Mín/Máx do DataFrame original
        st.session_state[f'preco_min_{r_id}'] = int(df['preco_por_m2'].min())
        st.session_state[f'preco_max_{r_id}'] = int(df['preco_por_m2'].max())
        
        st.session_state[f'quartos_min_{r_id}'] = int(df['quartos'].min())
        st.session_state[f'quartos_max_{r_id}'] = int(df['quartos'].max())
        
        st.session_state[f'area_min_{r_id}'] = int(df['metragem'].min())
        st.session_state[f'area_max_{r_id}'] = int(df['metragem'].max())
        
        st.session_state[f'valor_min_{r_id}'] = float(df['valor_imovel'].min())
        st.session_state[f'valor_max_{r_id}'] = float(df['valor_imovel'].max())
        
        st.session_state[f'vagas_min_{r_id}'] = int(df['vagas'].min())
        st.session_state[f'vagas_max_{r_id}'] = int(df['vagas'].max())
        
        st.session_state[f'desvio_min_{r_id}'] = float(df['desvio_mediana'].min())
        st.session_state[f'desvio_max_{r_id}'] = float(df['desvio_mediana'].max())

    st.sidebar.header('Filtros')
    st.sidebar.button('🔄 Limpar Filtros', use_container_width=True, key='btn_zerar_tudo', on_click=_clear_all)

    # Chave de reset usada nos componentes
    r_id = st.session_state['reset_counter']

    # --- 1. SELEÇÕES DE CATEGORIA PRINCIPAIS ---
    bairros_opcoes = sorted(df['bairro'].unique().tolist())
    st.sidebar.markdown('**Bairro:**')
    bairro_selecionado = st.sidebar.multiselect('', bairros_opcoes, label_visibility="collapsed", key='bairro_sel')

    tipos_opcoes = sorted(df['tipo_imovel'].unique().tolist())
    st.sidebar.markdown('**Tipo de imóvel:**')
    tipo_selecionado = st.sidebar.multiselect('', tipos_opcoes, label_visibility="collapsed", key='tipo_sel')

    rua_opcoes = sorted(df['rua'].unique().tolist())
    st.sidebar.markdown('**Rua:**')
    rua_selecionada = st.sidebar.multiselect('', rua_opcoes, label_visibility="collapsed", key='rua_sel')

    # DataFrame intermediário focado apenas nas categorias selecionadas
    df_cat = df.copy()
    if bairro_selecionado:
        df_cat = df_cat[df_cat['bairro'].isin(bairro_selecionado)]
    if tipo_selecionado:
        df_cat = df_cat[df_cat['tipo_imovel'].isin(tipo_selecionado)]
    if rua_selecionada:
        df_cat = df_cat[df_cat['rua'].isin(rua_selecionada)]

    # --- 2. FILTROS NUMÉRICOS ---

    def get_bounds(df_sub, col, is_float=False):
        if df_sub.empty:
            v_min, v_max = df[col].min(), df[col].max()
        else:
            v_min, v_max = df_sub[col].min(), df_sub[col].max()
        return float(v_min) if is_float else int(v_min), float(v_max) if is_float else int(v_max)

    # Preço por m²
    min_m2, max_m2 = get_bounds(df_cat, 'preco_por_m2')
    st.sidebar.markdown('**Preço por metro quadrado(R$):**')
    col_min, col_max = st.sidebar.columns(2)
    preco_min = col_min.number_input('Mín R$', min_value=min_m2, max_value=max_m2, value=min_m2, step=100, key=f'preco_min_{r_id}')
    preco_max = col_max.number_input('Máx R$', min_value=min_m2, max_value=max_m2, value=max_m2, step=100, key=f'preco_max_{r_id}')

    # Quartos
    q_min, q_max = get_bounds(df_cat, 'quartos')
    st.sidebar.markdown('**Número de quartos:**')
    cq1, cq2 = st.sidebar.columns(2)
    quartos_min = cq1.number_input('Mín quartos', min_value=q_min, max_value=q_max, value=q_min, step=1, key=f'quartos_min_{r_id}')
    quartos_max = cq2.number_input('Máx quartos', min_value=q_min, max_value=q_max, value=q_max, step=1, key=f'quartos_max_{r_id}')

    # Metragem
    a_min, a_max = get_bounds(df_cat, 'metragem')
    st.sidebar.markdown('**Metragem:**')
    ca1, ca2 = st.sidebar.columns(2)
    area_min = ca1.number_input('Mín m²', min_value=a_min, max_value=a_max, value=a_min, step=10, key=f'area_min_{r_id}')
    area_max = ca2.number_input('Máx m²', min_value=a_min, max_value=a_max, value=a_max, step=10, key=f'area_max_{r_id}')

    # Valor Imóvel
    v_min, v_max = get_bounds(df_cat, 'valor_imovel', is_float=True)
    st.sidebar.markdown('**Valor do imóvel (R$):**')
    cv1, cv2 = st.sidebar.columns(2)
    valor_min = cv1.number_input('Mín R$', min_value=v_min, max_value=v_max, value=v_min, step=1000.0, key=f'valor_min_{r_id}')
    valor_max = cv2.number_input('Máx R$', min_value=v_min, max_value=v_max, value=v_max, step=1000.0, key=f'valor_max_{r_id}')

    # Vagas
    vg_min, vg_max = get_bounds(df_cat, 'vagas')
    st.sidebar.markdown('**Vagas de Garagens:**')
    cg1, cg2 = st.sidebar.columns(2)
    vaga_garagem_min = cg1.number_input('Mín vagas', min_value=vg_min, max_value=vg_max, value=vg_min, step=1, key=f'vagas_min_{r_id}')
    vaga_garagem_max = cg2.number_input('Máx vagas', min_value=vg_min, max_value=vg_max, value=vg_max, step=1, key=f'vagas_max_{r_id}')

    # Desvio Mediana
    d_min, d_max = get_bounds(df_cat, 'desvio_mediana', is_float=True)
    st.sidebar.markdown('**Desvio da mediana do bairro:**')
    cd1, cd2 = st.sidebar.columns(2)
    desvio_mediana_min = cd1.number_input('Mín desvio', min_value=d_min, max_value=d_max, value=d_min, step=0.1, key=f'desvio_min_{r_id}')
    desvio_mediana_max = cd2.number_input('Máx desvio', min_value=d_min, max_value=d_max, value=d_max, step=0.1, key=f'desvio_max_{r_id}')

    # --- 3. SELEÇÕES DE CATEGORIA SECUNDÁRIAS ---
    faixas_opcoes = sorted(df['faixa'].unique().tolist())
    st.sidebar.markdown('**Faixa: Padrão do imóvel no bairro (preço/m²):**')
    faixas_selecionado = st.sidebar.multiselect('', faixas_opcoes, label_visibility="collapsed", key='faixa_sel')

    fonte_opcoes = sorted(df['fonte'].unique().tolist())
    st.sidebar.markdown('**Fonte:**')
    fonte_selecionada = st.sidebar.multiselect('', fonte_opcoes, label_visibility="collapsed", key='fonte_sel')

    # --- 4. APLICAÇÃO DOS FILTROS NO DATAFRAME ---
    df_filtrado = df_cat[
        (df_cat['preco_por_m2'] >= min(preco_min, preco_max)) &
        (df_cat['preco_por_m2'] <= max(preco_min, preco_max)) &
        (df_cat['quartos'] >= min(quartos_min, quartos_max)) &
        (df_cat['quartos'] <= max(quartos_min, quartos_max)) &
        (df_cat['metragem'] >= min(area_min, area_max)) &
        (df_cat['metragem'] <= max(area_min, area_max)) &
        (df_cat['valor_imovel'] >= min(valor_min, valor_max)) &
        (df_cat['valor_imovel'] <= max(valor_min, valor_max)) &
        (df_cat['desvio_mediana'] >= min(desvio_mediana_min, desvio_mediana_max)) &
        (df_cat['desvio_mediana'] <= max(desvio_mediana_min, desvio_mediana_max)) &
        (df_cat['vagas'] >= min(vaga_garagem_min, vaga_garagem_max)) &
        (df_cat['vagas'] <= max(vaga_garagem_min, vaga_garagem_max))
    ]

    if fonte_selecionada:
        df_filtrado = df_filtrado[df_filtrado['fonte'].isin(fonte_selecionada)]

    if faixas_selecionado:
        df_filtrado = df_filtrado[df_filtrado['faixa'].isin(faixas_selecionado)]

    col_principal1, col_principal2 = st.columns([1.2,1.8])
    
    with col_principal1:
        
        if not df_filtrado.empty:
            with st.container(border=True):
                
                st.subheader("🏠 Resumo do Mercado Selecionado")
            
                col_total = st.columns([1, 1, 1])
                with col_total[1]: # Centraliza a métrica principal
                    st.metric(
                        label='📦 Total de Imovéis', 
                        value=f"{len(df_filtrado):,}".replace(",", "."), 
                        help="Total de imóveis após os filtros aplicados"
                    )
                
                st.divider()
                
                c1, c2, c3 = st.columns(3)

                with c1:
                    st.markdown("##### 📍 Preço por m²")
                    st.metric('Médio', f"R$ {df_filtrado['preco_por_m2'].mean():,.0f}".replace(",", "."), 
                            help="Média aritmética de todos os imóveis")
                    st.metric('Mediano', f"R$ {df_filtrado['preco_por_m2'].median():,.0f}".replace(",", "."), 
                            help="Valor central (remove distorções de preços extremos)")

                with c2:
                    st.markdown("##### 💰 Valor do Imovel")
                    st.metric('Médio', f"R$ {df_filtrado['valor_imovel'].mean():,.0f}".replace(",", "."))
                    st.metric('Mediano', f"R$ {df_filtrado['valor_imovel'].median():,.0f}".replace(",", "."))

                with c3:
                    st.markdown("##### 📐 Dimensões")
                    st.metric('Área Média', f"{df_filtrado['metragem'].mean():.0f} m²")
                    st.metric('Área Mediana', f"{df_filtrado['metragem'].median():.0f} m²")

            # Estilo CSS opcional para deixar os números das métricas com cores mais vibrantes
            st.markdown("""
                <style>
                [data-testid="stMetricValue"] {
                    font-size: 1.6rem;
                    color: #1f77b4;
                }
                [data-testid="stMetricLabel"] {
                    font-weight: bold;
                }
                </style>
                """, unsafe_allow_html=True)
                
        else:
            st.write('Nenhum imóvel encontrado com os filtros aplicados.')

    with col_principal2:
        st.subheader('📈 Preço/m² por bairro')
        
        if not df_filtrado.empty:
            
            df_bairros_sem_sb = df_filtrado[df_filtrado['bairro'] != 's/b']
            
            df_bairros = df_bairros_sem_sb.groupby('bairro')['preco_por_m2'].agg(['mean', 'median']).reset_index()
            
            # Ordenar pelos bairros com maior média para o gráfico ficar bonito
            df_bairros = df_bairros.sort_values('median', ascending=False) 

            # 2. Criar o gráfico de barras comparativo
            fig = go.Figure()

            # Adicionar barra de Média
            fig.add_trace(go.Bar(
                x=df_bairros['bairro'],
                y=round(df_bairros['mean']),
                name='Média',
                marker_color='#636EFA'
            ))

            # Adicionar barra de Mediana
            fig.add_trace(go.Bar(
                x=df_bairros['bairro'],
                y=df_bairros['median'],
                name='Mediana',
                marker_color='#EF553B'
            ))

            # Configurações de Layout
            fig.update_layout(
                title='Comparativo de Preço/m² por Bairro',
                xaxis_title='Bairro',
                yaxis_title='Preço por m² (R$)',
                barmode='group', 
                xaxis_tickangle=-45,
                legend_title="Métrica"
            )

            st.plotly_chart(fig, use_container_width=True)
        else:
            st.write('Dados insuficientes para gráfico.')

    st.markdown("---")

    st.subheader('📋 Lista de Imóveis')

    if not df_filtrado.empty:
        # 1. Selecionar e ordenar colunas para uma leitura lógica
        cols_to_show = [
            'url', 'titulo', 'bairro', 'valor_imovel', 'preco_por_m2', 'desvio_mediana', 'faixa',
            'metragem', 'fonte','tipo_imovel', 'quartos', 'banheiros', 'vagas', 'dias_publicacao',
        ]

        for col in ['valor_predito', 'valor_predito_lo', 'valor_predito_hi', 'erro_absoluto', 'erro_percentual', 'predicao_idade']:
            if col in df_filtrado.columns:
                cols_to_show.append(col)

        for col in ['score_potencial_flip', 'potencial_house_flip', 'justificativa']:
            if col in df_filtrado.columns:
                cols_to_show.append(col)

        if 'valor_predito' in df_filtrado.columns and 'metragem' in df_filtrado.columns:
            df_filtrado['preco_por_m2_predito'] = (df_filtrado['valor_predito'] / df_filtrado['metragem']).round(0)
            cols_to_show.append('preco_por_m2_predito')
        
        # 2. Configuração avançada de colunas
        st.dataframe(
            df_filtrado[cols_to_show].reset_index(drop=True),
            use_container_width=True,
            hide_index=True,
            column_config={
                "url": st.column_config.LinkColumn("Link", display_text="Abrir 🔗"),
                "titulo": st.column_config.TextColumn("Título do Anúncio", width="medium"),
                "valor_imovel": st.column_config.NumberColumn("Preço Total", format="R$ %d"),
                "preco_por_m2": st.column_config.ProgressColumn(
                    "Preço/m²",
                    help="Relação de preço por metro quadrado",
                    format="R$ %d",
                    min_value=int(df_filtrado['preco_por_m2'].min()),
                    max_value=int(df_filtrado['preco_por_m2'].max()),
                ),
                "desvio_mediana": st.column_config.NumberColumn("Desvio da mediana do bairro", format=" %0.2f", help="Diferença entre o preço do imóvel e a mediana do bairro"),
                "faixa": st.column_config.TextColumn("Faixa de Preço", width="medium"),
                "metragem": st.column_config.NumberColumn("Área", format="%d m²"),
                "fonte": st.column_config.TextColumn("Fonte", width="medium"),
                "quartos": "Quartos🛏️",
                "banheiros": "Banheiros🚿",
                "vagas": "Garagem🚗",
                "dias_publicacao": st.column_config.NumberColumn("Anunciado há", format="%d dias"),
                "bairro": "📍 Bairro",
                "valor_predito": st.column_config.NumberColumn("Preço Previsto", format="R$ %d"),
                "predicao_idade": st.column_config.NumberColumn("Idade Prevista", format="%d anos"),
                "valor_predito_lo": st.column_config.NumberColumn("Intervalo Inferior", format="R$ %d"),
                "valor_predito_hi": st.column_config.NumberColumn("Intervalo Superior", format="R$ %d"),
                "erro_absoluto": st.column_config.NumberColumn("Erro Absoluto", format="R$ %d"),
                "erro_percentual": st.column_config.NumberColumn("Erro %", format="%.1f%%"),
                "preco_por_m2_predito": st.column_config.NumberColumn("Preço/m² Previsto", format="R$ %d"),
                "score_potencial_flip": st.column_config.NumberColumn("Score Flip", format="%.1f"),
                "potencial_house_flip": st.column_config.TextColumn("House Flip?"),
                "justificativa": st.column_config.TextColumn("Justificativa", width="large"),
            },
        )
    else:
        st.info('Nenhum imóvel encontrado com os filtros atuais.')

    st.markdown("---")

    col3, col4 = st.columns([1, 1])

    with col3:
        if not df_filtrado.empty and df_filtrado['tipo_imovel'].nunique() > 1:
            try:
            
                df_agregado_pivot = (df_filtrado.groupby(['bairro', 'tipo_imovel'])['preco_por_m2'].aggregate(['mean', 'median'])).pivot_table(
                index='bairro',
                columns=['tipo_imovel'])
                
                diferenca_mediana_geral = round((df_agregado_pivot['median']['apartamento'] - df_agregado_pivot['median']['casa']) * 100 / df_agregado_pivot['mean']['casa'], 3)
                
                df_diff = diferenca_mediana_geral.reset_index()
                df_diff.columns = ['bairro', 'diferenca_percentual']
                
                df_diff = df_diff.dropna().sort_values('diferenca_percentual', ascending=True)
                
                st.subheader('📈 Diferença Percentual: Apartamento vs Casa')
            
                fig_diff = px.bar(
                    df_diff,
                    x='diferenca_percentual',
                    y='bairro',
                    orientation='h',
                    title='Diferença % da Mediana (Apartamento vs Casa)',
                    labels={'diferenca_percentual': 'Diferença (%)', 'bairro': 'Bairro'},
                    color='diferenca_percentual',
                    color_continuous_scale='RdBu_r', # Escala de cor que destaca positivos e negativos
                    #height=max(400, len(df_diff) * 20) # Ajusta a altura baseado no número de bairros
                    height=800
                )

                # Adicionando uma linha vertical no zero para referência
                fig_diff.add_vline(x=0, line_dash="dash", line_color="black")

                st.plotly_chart(fig_diff, use_container_width=True)
                
                st.info("""
                    **Como ler este gráfico:** * **Valores Positivos:** Apartamentos são mais caros que casas (por m²) neste bairro.  
                    * **Valores Negativos:** Casas são mais caras que apartamentos (por m²) neste bairro.
                """)
            except KeyError as e:
                st.warning(f"Não foi possível calcular a diferença: O tipo de imóvel {e} não está presente no filtro atual.")
        else:
            st.write('Dados insuficientes.')

    with col4:
        st.subheader('🏠 Composição do Portfólio (Tipo de Imóvel)')
        if not df_filtrado.empty:
            
            prop_imoveis = (df_filtrado['tipo_imovel'].value_counts(normalize=True) * 100).reset_index()
            
            prop_imoveis.columns = ['tipo_imovel', 'porcentagem']
            
            fig_barras = px.bar(
                prop_imoveis,
                x='porcentagem',
                y='tipo_imovel',
                orientation='h',
                text='porcentagem', # Adiciona o valor escrito na barra
                title='Participação por Tipo de Imóvel (%)',
                labels={'porcentagem': 'Participação no Mercado (%)', 'tipo_imovel': 'Tipo de Imóvel'},
                color='tipo_imovel',
                color_discrete_sequence=px.colors.qualitative.Safe,
                height=600
            )

            # 3. Melhorando a estética e o texto das barras
            fig_barras.update_traces(
                texttemplate='%{text:.1f}%', # Formata para uma casa decimal com símbolo de %
                textposition='outside',       # Coloca o texto fora da barra para não cortar
                cliponaxis=False              # Garante que o texto não seja cortado na borda
            )

            fig_barras.update_layout(
                xaxis_title="Porcentagem (%)",
                yaxis_title=None,
                showlegend=False,
                height=350,
                margin=dict(l=0, r=50, t=50, b=0),
                yaxis={'categoryorder':'total ascending'} # Garante a ordem do maior para o menor
            )

            # 4. Ajustando o limite do eixo X para o texto não sumir
            fig_barras.update_xaxes(range=[0, prop_imoveis['porcentagem'].max() * 1.15])

            st.plotly_chart(fig_barras, use_container_width=True)

            # 4. Texto explicativo opcional
            maior_tipo = prop_imoveis.iloc[0]['tipo_imovel']
            valor_max = prop_imoveis.iloc[0]['porcentagem']
            st.info(f"O mercado é dominado por **{maior_tipo}**, representando **{valor_max:.1f}%** dos imóveis.")
        else:
            st.info('Dados insuficientes para análise comparativa por bairro.')
            
        st.subheader('📈 Distribuição de Preços por m2')

        if not df_filtrado.empty:
            # Criando um histograma mais robusto
            
            centro_lat = df_filtrado['lat'].mean()
            centro_lon = df_filtrado['lng'].mean()
            fig = px.histogram(
                df_filtrado, 
                x='preco_por_m2', 
                nbins=50, 
                title='Distribuição de Preços por m²',
                color='tipo_imovel',        
                #marginal='box',             
                opacity=0.7,                
                barmode='overlay',          
                labels={'preco_por_m2': 'Preço por m²', 'tipo_imovel': 'Tipo', 'count': 'Frequência'},
                color_discrete_sequence=px.colors.qualitative.Prism
            )

            # Melhorando o layout e eixos
            fig.update_layout(
                xaxis_title='Preço por m² (R$)',
                yaxis_title='Quantidade de Imóveis',
                hovermode='x unified',       # Mostra todos os valores ao passar o mouse em um ponto do eixo X
                bargap=0.05,                 # Pequeno espaço entre as barras
                #legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1) # Legenda no topo
            )
            fig.update_layout(
            map=dict(
                center=dict(lat=centro_lat, lon=centro_lon),
                style='open-street-map' # Garante que o estilo seja carregado corretamente
            ),
            margin={"r":0,"t":0,"l":0,"b":0} # Remove bordas brancas inúteis
            )

            st.plotly_chart(fig, use_container_width=True)
        else:
            st.warning("Sem dados para gerar o histograma.")
            
    st.markdown("---")

    st.subheader('🗺️ Localização dos Imóveis')
    if not df_filtrado.empty and 'lat' in df_filtrado.columns and 'lng' in df_filtrado.columns:
        df_map = df_filtrado.dropna(subset=['lat', 'lng']).copy()
        df_map['lat'] = pd.to_numeric(df_map['lat'], errors='coerce')
        df_map['lng'] = pd.to_numeric(df_map['lng'], errors='coerce')
        df_map = df_map.dropna(subset=['lat', 'lng'])
        st.write(f"Número de imóveis com coordenadas válidas: {len(df_map)}")
        if len(df_map) > 0:
            fig_map = px.scatter_map(df_map, lat='lat', lon='lng', color='preco_por_m2',
                                    hover_name='titulo', hover_data=['preco_por_m2', 'metragem', 'quartos', 'bairro'],
                                    zoom=10, height=800, 
                                    color_continuous_scale='Spectral'
                                    #color_continuous_scale='Turbo',
                                    )
            st.plotly_chart(fig_map, use_container_width=True)
        else:
            st.write('Coordenadas não disponíveis para os imóveis filtrados.')
    else:
        st.write('Mapa não disponível.')

    st.markdown("---")

        
    if not df_filtrado.empty:
            # 1. Calcular a ordem dos bairros pela mediana para o gráfico ficar organizado
        ordem_bairros = df_filtrado.groupby('bairro')['preco_por_m2'].median().sort_values(ascending=False).index
                
        st.subheader('📈 Dispersão de Preços por m² por Bairro')

        fig3 = px.box(
                    df_filtrado, 
                    y='preco_por_m2',          # Bairro no eixo Y (horizontal)
                    x='bairro',    # Preço no eixo X
                    color='bairro',      # Uma cor para cada bairro
                    title='Dispersão de Preços por m² por Bairro',
                    category_orders={'bairro': ordem_bairros}, # Aplica a ordenação
                    points='outliers',   # Mostra apenas pontos que são outliers
                    labels={'indice_localizacao': 'Índice de Localização', 'preco_por_m2': 'Preço por m² (R$)'},
                    #orientation='v',
                    
                )

                # 3. Melhorar o layout
        fig3.update_layout(
                    showlegend=False,              # Esconde a legenda (já que o nome está no eixo Y)
                    xaxis_title='Bairros',
                    yaxis_title=None,              # Remove o título "Bairro" para ganhar espaço
                    height=max(500, len(df_filtrado['bairro'].unique()) * 15), # Altura dinâmica
                    margin=dict(l=20, r=20, t=40, b=20)
                )

                # 4. Adicionar linhas de grade mais suaves
        fig3.update_xaxes(showgrid=True, gridwidth=1, gridcolor='LightGray')

        st.plotly_chart(fig3, use_container_width=True)
    else:
        st.info('Dados insuficientes para análise comparativa por bairro.')   
        
    st.markdown("---")
    
    st.subheader('Análise: Índice de Localização vs Preço por m² (Sem Outliers | Escala Linear)')

    pd_data_indice_localizacao = df_filtrado.copy()

    pd_data_indice_localizacao_sem_sr = pd_data_indice_localizacao[pd_data_indice_localizacao['rua'] != 's/r']
    
    if 'indice_localizacao' in pd_data_indice_localizacao_sem_sr:
        
        df_limpo = pd_data_indice_localizacao_sem_sr.dropna(subset=['indice_localizacao', 'preco_por_m2'])

        df_sem_outliers = remover_outliers(df_limpo, ['indice_localizacao', 'preco_por_m2'])
        
        df_sem_outliers = df_sem_outliers[df_sem_outliers['indice_localizacao'] != 0]
    
    else:
        df_limpo = pd_data_indice_localizacao_sem_sr.dropna(subset=[ 'preco_por_m2'])

        df_sem_outliers = remover_outliers(df_limpo, ['preco_por_m2'])
    
    try:
        if not df_sem_outliers.empty and len(df_sem_outliers['rua'].unique()) > 1:
            col_7, col_8= st.columns(2)
            with col_7:
                # 1. Cálculos Estatísticos
                r_p, _ = pearsonr(df_sem_outliers['indice_localizacao'], df_sem_outliers['preco_por_m2'])
                r_s, _ = spearmanr(df_sem_outliers['indice_localizacao'], df_sem_outliers['preco_por_m2'])

                # Cálculo da Linha de Tendência Manual (para maior controle)
                z = np.polyfit(df_sem_outliers['indice_localizacao'], df_sem_outliers['preco_por_m2'], 1)
                p = np.poly1d(z)
                x_range = np.linspace(df_sem_outliers['indice_localizacao'].min(), df_sem_outliers['indice_localizacao'].max(), 100)

                # 2. Criação do Gráfico Base com Plotly Express
                fig = px.scatter(
                    df_sem_outliers, 
                    x='indice_localizacao', 
                    y='preco_por_m2',
                    color='tipo_imovel',
                    #hover_data=['bairro'],
                    opacity=0.6,
                    title='<b>Índice de Localização vs Preço por m²</b><br><sup>Por Tipo de Imóvel (sem outliers)</sup>',
                    labels={'indice_localizacao': 'Índice de Localização', 'preco_por_m2': 'Preço por m² (R$)'},
                    template='plotly_white',
                    height=700,
                    color_discrete_sequence=px.colors.qualitative.Bold#px.colors.qualitative.Safe
                    
                )

                # 3. Adicionando a Linha de Tendência
                fig.add_trace(go.Scatter(
                    x=x_range, y=p(x_range),
                    mode='lines',
                    line=dict(color='black', dash='dash', width=3),
                    name='Tendência Linear'
                ))

                # 5. Adicionando a Caixa de Texto com Correlações
                fig.add_annotation(
                    xref="paper", yref="paper",
                    x=0.02, y=0.98,
                    text=(f"<b>Pearson:</b> r = {r_p:.3f}<br>"
                        f"<b>Spearman:</b> r = {r_s:.3f}<br>"
                        f"<b>N:</b> {len(df_sem_outliers):,}"),
                    showarrow=False,
                    align="left",
                    bgcolor="rgba(255, 255, 255, 0.85)",
                    bordercolor="gray",
                    borderwidth=1,
                    borderpad=4
                )

                # 6. Refinamentos de Layout e Formatação
                fig.update_layout(
                    height=700,
                    legend_title_text='Tipo',
                    hovermode='x unified',
                )

                fig.update_yaxes(tickprefix="R$", tickformat=",.0f")
                
                st.plotly_chart(fig, use_container_width=True)

            with col_8:
            
                cores_pontos = {
                    'barato': '#A2D9A1',       
                    'medio_baixo': '#AEDFF7',  
                    'medio_alto': '#F9E79F',   
                    'alto_padrao': '#F1948A'   
                }

                cores_linhas = {
                    'barato': '#196F3D',       
                    'medio_baixo': '#1A5276',  
                    'medio_alto': '#9A7D0A',   
                    'alto_padrao': '#943126'   
                }

                fig2 = px.scatter(
                    df_sem_outliers,
                    x='indice_localizacao',
                    y='preco_por_m2',
                    color='faixa',
                    color_discrete_map=cores_pontos, 
                    hover_data=['bairro', 'tipo_imovel'],
                    title='<b>Índice de Localização vs Preço por m²</b><br><sup>Por Faixa de Preço (sem outliers)</sup>',
                    labels={'indice_localizacao': 'Índice de Localização', 'preco_por_m2': 'Preço por m² (R$)'},
                    opacity=0.5, 
                    height=800,
                    template='plotly_white'
                )
                for faixa, cor_linha in cores_linhas.items():
                    df_f = df_sem_outliers[df_sem_outliers['faixa'] == faixa]
                    
                    if len(df_f) > 5:
                        # Cálculo da regressão
                        z_f = np.polyfit(df_f['indice_localizacao'], df_f['preco_por_m2'], 1)
                        p_f = np.poly1d(z_f)
                        x_f = np.linspace(df_f['indice_localizacao'].min(), df_f['indice_localizacao'].max(), 50)
                        
                        fig2.add_trace(go.Scatter(
                            x=x_f, 
                            y=p_f(x_f), 
                            mode='lines', 
                            name=f'Tendência {faixa}', 
                            line=dict(
                                color=cor_linha, # Usa a cor mais escura para a linha
                                width=3,         # Linha mais grossa
                                dash='dash'      # Estilo tracejado para diferenciar dos pontos
                            ),
                            showlegend=True
                        ))

                # 4. Ajustes Finais
                fig2.update_layout(
                    legend=dict(orientation="h", y=-0.2, xanchor="center", x=0.5),
                    margin=dict(t=80, b=100)
                )

                fig2.update_yaxes(tickprefix="R$ ", tickformat=",")

                st.plotly_chart(fig2, use_container_width=True)
         
        else:
            st.warning("Dados insuficientes para a análise.")
    except Exception as e:
        st.error(f"Dados de indice de localização indisponíveis. Erro: {e}")

    # Título da seção no Streamlit
    st.markdown("---")
        
    col_9, col_10 = st.columns(2)

    with col_9: 
        # Filtra para aceitar ambas as fontes de dados
        df_outliers_fonte = df_sem_outliers[df_sem_outliers['fonte'].isin(FONTES_ZAP_VIVA)]
        if not df_outliers_fonte.empty:
            df_sem_out = df_outliers_fonte[df_outliers_fonte['desvio_mediana'] <= 2.0]
            fig_tempo = px.scatter(
                df_sem_out,
                x='dias_publicacao',
                y='desvio_mediana',
                color='faixa',
                hover_data=['bairro', 'preco_por_m2'],
                labels={
                    'dias_publicacao': 'Dias Online',
                    'desvio_mediana': 'Desvio da Mediana (R$)',
                    'tipo_imovel': 'Tipo'
                },
                title="Dias de Publicação vs. Desvio da Mediana do Preço por m²",
                opacity=0.6,
                color_discrete_sequence=px.colors.qualitative.Bold,
                height=500
            )
            x = df_sem_out['dias_publicacao']
            y = df_sem_out['desvio_mediana']
            z = np.polyfit(x, y, 1)
            p = np.poly1d(z)
                
            fig_tempo.add_trace(go.Scatter(
                    x=x, 
                    y=p(x),
                    mode='lines',
                    name='Tendência',
                    line=dict(color='black', dash='dash')
                ))

            fig_tempo.add_hline(y=0, line_dash="solid", line_color="gray", opacity=0.5)

                # Ajustes de Layout
            fig_tempo.update_layout(
                    template='plotly_white',
                    hovermode='x unified',
                    yaxis_title="Desvio do Preço Médio (R$)",
                    xaxis_title="Dias de Publicação",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
                )

            st.plotly_chart(fig_tempo, use_container_width=True)

            st.info("""
            **Interpretação:** A tendência geral mostra que os imóveis mais recentes (menos de 30 dias) apresentam um desvio do preço medio mais baixo, enquanto os imóveis mais antigos apresentam um desvio mais alto.
            """)
        else:
            st.warning("Dados insuficientes para gerar a análise de correlação.")

    with col_10:
        st.subheader('🎯 Correlação: Verticalização vs Valorização')

        # 1. Preparação dos dados (conforme sua lógica)
        contagem = df_filtrado.groupby(['bairro', 'tipo_imovel']).size().unstack(fill_value=0)
        # Garante que a coluna 'apartamento' existe, se não existir cria com 0
        if 'apartamento' not in contagem.columns:
            contagem['apartamento'] = 0

        contagem['total'] = contagem.sum(axis=1)

            # CÁLCULO CORRIGIDO: Garante que a divisão resulte em 0-100
        contagem['pct_apartamento'] = (contagem['apartamento'] / contagem['total']) * 100

            # Preço mediano por bairro
        mediana_bairro = df_filtrado.groupby('bairro')['preco_por_m2'].median()

            # Join e remoção de Bairros com apenas 1 imóvel (evita o erro do SVD e poluição)
        df_relacao = contagem[['pct_apartamento', 'total']].join(mediana_bairro).reset_index()
        df_relacao.columns = ['bairro', 'pct_apartamento', 'total_imoveis', 'mediana_preco_m2']
        df_relacao = df_relacao[df_relacao['total_imoveis'] > 2].dropna() # Filtro de relevância

        if not df_relacao.empty and df_relacao['pct_apartamento'].nunique() > 1:
            max_range = df_relacao['pct_apartamento'].max()
            fig = px.scatter(
                    df_relacao,
                    x='pct_apartamento',
                    y='mediana_preco_m2',
                    size='total_imoveis',
                    color='mediana_preco_m2',
                    hover_name='bairro',
                    # Removido text='bairro' para evitar sobreposição, o nome aparece no hover
                    title='Relação: % Apartamentos vs Preço/m²',
                    labels={'pct_apartamento': '% de Apartamentos', 'mediana_preco_m2': 'Preço/m² (R$)'},
                    color_continuous_scale='RdYlGn',
                    size_max=20,
                )

            try:
                z = np.polyfit(df_relacao['pct_apartamento'], df_relacao['mediana_preco_m2'], 1)
                p = np.poly1d(z)
                x_range = np.linspace(df_relacao['pct_apartamento'].min(), df_relacao['pct_apartamento'].max(), 100)
                    
                fig.add_trace(go.Scatter(
                        x=x_range, y=p(x_range), 
                        mode='lines', name='Tendência', 
                        line=dict(color='rgba(100,100,100,0.5)', dash='dash')
                    ))
            except Exception:
                pass
                
            fig.update_layout(
                xaxis=dict(range=[-5, max_range*1.05], ticksuffix="%"), # Força o eixo de 0 a 100%
                height=600,
                template='plotly_white'
                )

            st.plotly_chart(fig, use_container_width=True)
        else:
            st.warning("Dados insuficientes para mostrar a dispersão (os bairros filtrados têm a mesma % de apartamentos).")

    st.markdown("---")

    col_11, col_12 = st.columns(2)

    with col_11:
        st.subheader('Tempo de Publicação do anúncio por Bairro')
        
        df_tempo = df_filtrado[df_filtrado['fonte'].isin(FONTES_ZAP_VIVA)].copy()
        
        if not df_tempo.empty:
            bins = [0, 60, 180, 365, 730, 9999]
            
            labels = ['0-60 dias', '61-180 dias', '181-365 dias', '1 ano', '2 anos+']
            
            df_tempo['faixa_tempo'] = pd.cut(df_tempo['dias_publicacao'], bins=bins, labels=labels)

            df_geral = df_tempo.groupby(['bairro', 'faixa_tempo'], observed=True).size().reset_index(name='quantidade')

            df_geral['total_bairro'] = df_geral.groupby('bairro')['quantidade'].transform('sum')
            
            df_geral['porcentagem'] = (df_geral['quantidade'] / df_geral['total_bairro'] * 100).round(1)
            
            df_geral = df_geral[df_geral['total_bairro'] >  20]

            df_geral['bairro_total'] = df_geral['bairro'] + "  (" + df_geral['total_bairro'].astype(str) + ")"

            bairros_ordenados = df_geral[df_geral['faixa_tempo'] == '2 anos+'].sort_values('porcentagem', ascending=False)['bairro_total']

            fig = px.bar(
                    df_geral,
                    x='bairro_total',
                    y='porcentagem',
                    color='faixa_tempo',
                    #title='<b>Ranking de Liquidez por Bairro (%)</b>',
                    category_orders={'bairro_total': bairros_ordenados}, # Ordena do mais líquido para o menos líquido
                    #color_discrete_sequence=px.colors.sequential.Plasma_r,
                    text=df_geral['porcentagem'].apply(lambda x: f'{round(x)}%' if x > 8 else ''), # Mostra % se houver espaço
                )

                # 3. Ajustes de Layout
            fig.update_layout(
                    height=700,
                    barmode='stack',
                    template='plotly_white',
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5, title=None),
                    yaxis=dict(title="Participação no Estoque (%)", ticksuffix="%"),
                    xaxis=dict(title=None, tickangle=45)
                )

            fig.update_traces(textposition='inside')

            st.plotly_chart(fig, use_container_width=True)
        else:
            st.warning("Dados insuficientes para mostrar o gráfico.")
            
    with col_12:

        if not df_tempo.empty:
            st.subheader('Tempo de Publicação do anúncio por Tipo de Imóvel')

            df_temp_ana = df_tempo.groupby(['tipo_imovel', 'faixa_tempo'], observed=True).size().reset_index(name='quantidade')

            # Cálculo de Totais e Porcentagem
            df_temp_ana['total_grupo'] = df_temp_ana.groupby(['tipo_imovel'])['quantidade'].transform('sum')
            df_temp_ana['porcentagem'] = (df_temp_ana['quantidade'] / df_temp_ana['total_grupo'] * 100).round(1)

            # MÁGICA: Criar o rótulo do eixo X com o total absoluto
            df_temp_ana['tipo_com_total'] = df_temp_ana['tipo_imovel'] + "<br>(" + df_temp_ana['total_grupo'].astype(str) + ")"

            # 2. Criação do Gráfico
            fig = px.bar(
                df_temp_ana,
                x='tipo_com_total', # Usamos a nova coluna com o total
                y='porcentagem',
                color='faixa_tempo',
                # Melhoramos o texto interno para mostrar o % apenas se houver espaço
                text=df_temp_ana['porcentagem'].apply(lambda x: f'{int(x)}%' if x > 5 else ''),

            )

            # 3. Configurações de Layout
            fig.update_layout(
                height=600,
                #title_text="<b>Distribuição de Liquidez por Tipo de Imóvel</b><br><span style='font-size:12px'>(n) = Volume Total de Anúncios</span>",
                barmode="group",
                template='plotly_white',
                legend=dict(
                    orientation="h", 
                    yanchor="bottom", 
                    y=1.02, 
                    #xanchor="center", 
                    xanchor="auto", 
                    x=0.5,
                    title=None
                ),
                margin=dict(t=100) # Espaço para a legenda no topo
            )

            # Configurar eixos
            fig.update_yaxes(title_text="Participação (%)", ticksuffix="%", range=[0, df_temp_ana['porcentagem'].max()*1.1])
            fig.update_xaxes(title=None, tickangle=0, tickfont=dict(size=11))

            # Ajustar a posição do texto para dentro das barras
            fig.update_traces(textposition='inside', cliponaxis=False)

            st.plotly_chart(fig, use_container_width=True)


        else:
            st.warning("Nenhum dado disponível.")