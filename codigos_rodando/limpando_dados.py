import pandas as pd
import warnings
import logging
import asyncio
import os
from funcoes_limpando_dados_imoveis import (limpar_valor_iptu,
                                            deduplicar_manter_fonte_prioritaria,
                                            limpar_banheiros, 
                                            limpar_metragem, 
                                            limpar_vagas,  
                                            #limpa_endereco_apply, 
                                            limpar_valor_condominio, 
                                            converter_para_data, 
                                            classificar_tipo_imovel, 
                                            reclassificar_outros, 
                                            normalizar_tipo_imovel,
                                            preencher_todas_coordenadas,
                                            main_example, 
                                            limpar_valor_venda, 
                                            limpar_quartos, 
                                            pirabeiraba_dona_francisca, 
                                            geocodificar_dataframe,
                                            limpa_endereco_apply_zap, 
                                            limpa_endereco_apply_chave_mao, 
                                            limpa_endereco_apply_olx,
                                            limpa_endereco_apply_imovelweb,)
import time
from datetime import datetime
import json
from pathlib import Path
import re
import unicodedata
from typing import List
import numpy as np

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

logger = logging.getLogger(__name__)

warnings.filterwarnings("ignore")

start_time = time.time()

CARAC_COMUM_FLAGS = [
    "elevador", "piscina", "churrasqueira_parrilla",
    "playground", "fitness_sala_de_ginastica",
    "salao", "academia", "spa", "churrasqueira",  # NOVOS
]

CARAC_PRIVADA_FLAGS = [
    "varanda", "lavanderia", "piscina", "ar_condicionado",
    "churrasqueira", "closet",     # NOVOS
]


def _normalizar_item(item):
    return (
        item.lower()
        .replace(" ", "_")
        .replace("/", "_")
        .replace("(", "")
        .replace(")", "")
    )


def processar_flags(lista, prefixo, flags):
    if not isinstance(lista, list) or len(lista) == 0:
        return {f"{prefixo}_{f}": 0 for f in flags}
    itens_norm = [_normalizar_item(i) for i in lista]
    return {f"{prefixo}_{f}": 1 if f in itens_norm else 0 for f in flags}

async def limpando_dados_cidades(pd_data, batch, pasta_dados: Path, cidade_limpeza = 'joinville', estado_limpeza = 'sc', cidade_localizacao = 'Joinville', estado_localizacao = 'SC',  tipo_async=True,  pais='Brasil'): 
       
    logger.info("Iniciando o processo de limpeza de dados de imóveis...")    
    
    pd_data = pd_data.drop_duplicates(subset=['url'])

    pd_data = pd_data[pd_data['valor_imovel'].notna()]

    pd_data_sem_nulos = pd_data.dropna(thresh=10)

    logger.info(f"Removendo linhas com muitos valores faltantes. Registros restantes: {pd_data_sem_nulos.shape}")

    #endereco_dividido = pd_data_sem_nulos['endereco'].apply(limpa_endereco_apply)

    #pd_data_endereco_dividido = pd.concat([pd_data_sem_nulos, endereco_dividido], axis=1).drop('endereco', axis=1)

    #pd_data_endereco_dividido['bairro'] = pd_data_endereco_dividido['bairro'].apply(pirabeiraba_dona_francisca)

    #logger.info("Coluna 'endereco' dividida em 'rua', 'bairro', 'cidade' e 'estado'...")
    
    pd_data_estado = pd_data_sem_nulos.copy()

    pd_data_estado = pd_data_estado[pd_data_estado['estado'] == estado_limpeza]

    logger.info(f"Removendo linhas com estado diferente de {estado_limpeza}. Registros restantes: {pd_data_estado.shape}")

    pd_data_metragem = pd_data_estado.copy()

    pd_data_metragem['metragem'] = pd_data_metragem['metragem'].apply(limpar_metragem)

    logger.info(f"Coluna 'metragem' limpa. Registros restantes: {pd_data_metragem.shape}")

    for col in ('metragem_util', 'metragem_total'):
        if col in pd_data_metragem.columns:
            pd_data_metragem[col] = pd_data_metragem[col].apply(limpar_metragem)
            pd_data_metragem.loc[pd_data_metragem[col] == 0.0, col] = np.nan

    if 'metragem_util' in pd_data_metragem.columns and 'metragem_total' in pd_data_metragem.columns:
        tem_util = pd_data_metragem['metragem_util'].notna()
        tem_total_sem_util = pd_data_metragem['metragem_total'].notna() & ~tem_util

        pd_data_metragem['metragem'] = np.where(
            tem_util,
            pd_data_metragem['metragem_util'],
            np.where(
                tem_total_sem_util,
                pd_data_metragem['metragem_total'] * 0.70,
                pd_data_metragem['metragem']
            )
        )
    elif 'metragem_util' in pd_data_metragem.columns:
        tem_util = pd_data_metragem['metragem_util'].notna()
        pd_data_metragem.loc[tem_util, 'metragem'] = pd_data_metragem.loc[tem_util, 'metragem_util']
    elif 'metragem_total' in pd_data_metragem.columns:
        tem_total = pd_data_metragem['metragem_total'].notna()
        pd_data_metragem.loc[tem_total, 'metragem'] = pd_data_metragem.loc[tem_total, 'metragem_total'] * 0.70

    logger.info(f"Metragem util/total processada. Registros restantes: {pd_data_metragem.shape}")

    pd_data_valor_imovel = pd_data_metragem.copy()

    try:
        pd_data_valor_imovel['valor_venda'] = pd_data_valor_imovel['valor_venda'].apply(limpar_valor_venda)
    except:
        pd_data_valor_imovel['valor_imovel'] = pd_data_valor_imovel['valor_imovel'].apply(limpar_valor_venda)


    logger.info(f"Coluna 'valor_venda' limpa. Registros restantes: {pd_data_valor_imovel.shape}")

    pd_data_valor_condominio = pd_data_valor_imovel.copy()

    pd_data_valor_condominio['condominio'] = pd_data_valor_condominio['condominio'].apply(limpar_valor_condominio)

    logger.info(f"Coluna 'condominio' limpa. Registros restantes: {pd_data_valor_condominio.shape}")

    pd_data_valor_iptu = pd_data_valor_condominio.copy()

    pd_data_valor_iptu['iptu'] = pd_data_valor_iptu['iptu'].apply(limpar_valor_iptu)
    

    logger.info(f"Coluna 'iptu' limpa. Registros restantes: {pd_data_valor_iptu.shape}")

    pd_data_ano_publicacao = pd_data_valor_iptu.copy()

    pd_data_ano_publicacao['data_criacao'] = pd_data_ano_publicacao['data_criacao'].apply(converter_para_data)

    pd_data_ano_publicacao['dias_publicacao'] = (pd.to_datetime(datetime.now().strftime('%Y-%m-%d')) - pd.to_datetime(pd_data_ano_publicacao['data_criacao'], format='%d/%m/%Y', errors='coerce')).dt.days
    
    logger.info(f"Coluna 'data_criacao' limpa. Registros restantes: {pd_data_ano_publicacao.shape}")

    pd_data_banheiros = pd_data_ano_publicacao.copy()
    
    pd_data_banheiros['banheiros'] = pd_data_banheiros['banheiros'].apply(limpar_banheiros)

    logger.info(f"Coluna 'banheiros' limpa. Registros restantes: {pd_data_banheiros.shape}")

    pd_data_quartos = pd_data_banheiros.copy()

    pd_data_quartos['quartos'] = pd_data_quartos['quartos'].apply(limpar_quartos)

    logger.info(f"Coluna 'quartos' limpa. Registros restantes: {pd_data_quartos.shape}")

    pd_data_garagem = pd_data_quartos.copy()

    #pd_data_garagem['vagas'] = pd_data_garagem['vagas'].replace('--', 0).astype('int64')

    pd_data_garagem['vagas'] = pd_data_garagem['vagas'].apply(limpar_vagas)

    logger.info(f"Coluna 'vagas' limpa. Registros restantes: {pd_data_garagem.shape}")

    from funcoes_limpando_dados_imoveis import limpar_idade
    if 'idade' in pd_data_garagem.columns:
        pd_data_garagem['idade'] = pd_data_garagem['idade'].apply(limpar_idade)
        logger.info(f"Coluna 'idade' limpa. Registros restantes: {pd_data_garagem.shape}")
    else:
        pd_data_garagem['idade'] = pd.NA
        logger.info(f"Coluna 'idade' criada como pd.NA (fonte sem idade). Registros: {pd_data_garagem.shape}")

    pd_data_tipo_imovel = pd_data_garagem.copy()

    # Raspado primeiro (quando a fonte tem a coluna — OLX não tem);
    # heurística de título/descrição só onde veio vazio. Regras atuais intactas.
    if 'tipo_imovel' in pd_data_tipo_imovel.columns:
        pd_data_tipo_imovel['tipo_imovel'] = (
            pd_data_tipo_imovel['tipo_imovel'].map(normalizar_tipo_imovel)
        )
        mask_null = pd_data_tipo_imovel['tipo_imovel'].isna()
        pd_data_tipo_imovel.loc[mask_null, 'tipo_imovel'] = (
            pd_data_tipo_imovel.loc[mask_null, 'titulo'].apply(classificar_tipo_imovel)
        )
    else:
        pd_data_tipo_imovel['tipo_imovel'] = (
            pd_data_tipo_imovel['titulo'].apply(classificar_tipo_imovel)
        )

    # VETO COMERCIAL (auditoria em dados reais: descricao e outros tipos geram
    # milhares de falsos-positivos — 'terreno'/'loja' aparecem em descrições de
    # casas; nomes de rua contêm 'Chácara'/'Fazenda'; títulos mistos existem.
    # Por isso o veto é SÓ comercial, SÓ no título, com expressões multi-palavra
    # (+ 'loja' isolada por \b). Galpao/terreno/rural ficam na heurística normal.
    MARCADORES_COMERCIAIS = [
        r"sala comercial", r"conjunto comercial", r"ponto comercial",
        r"prédio comercial", r"imóvel comercial", r"\bloja\b",
    ]
    tit = pd_data_tipo_imovel["titulo"].fillna("").str.lower()
    pat_com = "|".join(f"(?:{p})" for p in MARCADORES_COMERCIAIS)
    mask_com = tit.str.contains(pat_com, regex=True) \
        & (pd_data_tipo_imovel["tipo_imovel"] != "comercial")
    if mask_com.any():
        n = int(mask_com.sum())
        logger.warning(
            "Veto comercial: %d linhas %s -> comercial (ex: %s)",
            n,
            pd_data_tipo_imovel.loc[mask_com, "tipo_imovel"].value_counts().to_dict(),
            pd_data_tipo_imovel.loc[mask_com, "titulo"].iloc[0][:80],
        )
        pd_data_tipo_imovel.loc[mask_com, "tipo_imovel"] = "comercial"

    mask = pd_data_tipo_imovel['tipo_imovel'] == 'outros'

    pd_data_tipo_imovel.loc[mask, 'tipo_imovel'] = (
        pd_data_tipo_imovel.loc[mask, 'descricao']
        .apply(reclassificar_outros)
    )

    logger.info(f"Coluna 'tipo_imovel' classificada. Registros restantes: {pd_data_tipo_imovel.shape}")

    pd_data_long_lat = pd_data_tipo_imovel.copy()
    
    cache_path = pasta_dados.parent / "geocode_cache.parquet"
    
    if tipo_async:
        pd_data_lat_log_completo, timeout_ocorrido = await preencher_todas_coordenadas(pd_data_long_lat, batch_size=batch, cidade=cidade_localizacao, estado=estado_localizacao, pais=pais, cache_path=cache_path)
    else:
        pd_data_lat_log_completo = geocodificar_dataframe(pd_data_long_lat, cidade=cidade_localizacao, estado=estado_localizacao, pais=pais)
        timeout_ocorrido = False

    logger.info(f"Todas as coordenadas preenchidas. Registros restantes: {pd_data_lat_log_completo.shape}")

    pd_data_lat_log_completo['preco_por_m2'] = pd_data_lat_log_completo['valor_imovel'] / pd_data_lat_log_completo['metragem']

    logger.info(f'Coluna "preco_por_m2" criada. Registros restantes: {pd_data_lat_log_completo.shape}')

    def classificar_dentro_bairro(grupo):
        p25 = grupo["preco_por_m2"].quantile(0.25)
        p50 = grupo["preco_por_m2"].quantile(0.50)
        p75 = grupo["preco_por_m2"].quantile(0.75)
        
        def faixa(val):
            if val <= p25:
                return "barato"
            elif val <= p50:
                return "medio_baixo"
            if val <= p75:
                return "medio_alto"
            else:
                return "alto_padrao"

        grupo = grupo.copy()
        grupo["faixa"]       = grupo["preco_por_m2"].apply(faixa)
        grupo["p25_bairro"]  = p25
        grupo["p50_bairro"]  = p50
        grupo["p75_bairro"]  = p75
        return grupo

    pd_data_range_bairro_tipo_imovel = pd_data_lat_log_completo.groupby(["bairro", "tipo_imovel"], group_keys=False, ).apply(classificar_dentro_bairro)

    pd_data_range_bairro_tipo_imovel = pd.concat([pd_data_lat_log_completo, pd_data_range_bairro_tipo_imovel[['faixa', 'p25_bairro', 'p50_bairro', 'p75_bairro']]], axis=1)

    logger.info(f"Criando Faixas de preço por bairro e tipo de imóvel classificadas. Registros restantes: {pd_data_range_bairro_tipo_imovel.shape}")

    pd_data_range_bairro_tipo_imovel["desvio_mediana"] = round((pd_data_range_bairro_tipo_imovel["preco_por_m2"] - pd_data_range_bairro_tipo_imovel["p50_bairro"]) / pd_data_range_bairro_tipo_imovel["p50_bairro"],2)

    logger.info(f"Coluna 'desvio_mediana' criada. Registros restantes: {pd_data_range_bairro_tipo_imovel.shape}")
    
    return pd_data_range_bairro_tipo_imovel, timeout_ocorrido

def carregar_json(pasta_dados: Path, glob_pattern: str) -> tuple[pd.DataFrame, Path | None]:
    """
    Busca o arquivo mais recente pelo padrão e retorna um DataFrame.
    Retorna DataFrame vazio se não encontrar nenhum arquivo.
    """
    arquivos = list(pasta_dados.glob(glob_pattern))

    if not arquivos:
        logger.warning(f"Nenhum arquivo encontrado para o padrão: {glob_pattern}")
        return pd.DataFrame(), None

    arquivo_ref = max(arquivos, key=lambda f: f.stem.split('_')[-1])
    
    logger.info(f"Arquivo(s) encontrado(s): {len(arquivos)} — ref: {arquivo_ref.name}")

    try:
        partes = []
        for a in arquivos:
            with open(a, 'r', encoding='utf-8') as f:
                data = json.load(f)
            partes.append(pd.DataFrame(data))
        df = pd.concat(partes, ignore_index=True)
        logger.info("Carregados %d registros de %d arquivo(s)", len(df), len(partes))
        return df, arquivo_ref

    except Exception as e:
        logger.error(f"Erro ao carregar {arquivo_ref.name}: {e}")
        return pd.DataFrame(), arquivo_ref

def carregar_parquet(pasta_dados: Path, glob_pattern: str) -> tuple[pd.DataFrame, Path | None]:
    """
    Busca o arquivo .parquet mais recente pelo padrão e retorna um DataFrame.
    Retorna DataFrame vazio se não encontrar nenhum arquivo.
    """
    # Se o padrão ainda estiver como .json, trocamos para .parquet
    if '.json' in glob_pattern:
        glob_pattern = glob_pattern.replace('.json', '.parquet')

    arquivos = list(pasta_dados.glob(glob_pattern))

    if not arquivos:
        logger.warning(f"Nenhum arquivo encontrado para o padrão: {glob_pattern}")
        return pd.DataFrame(), None

    # Mantém sua lógica de pegar o arquivo com a data mais recente no nome
    try:
        arquivo_ref = max(arquivos, key=lambda f: f.stem.split('_')[-1])
    except Exception:
        # Fallback caso o nome do arquivo não siga o padrão de data
        arquivo_ref = max(arquivos, key=lambda f: f.stat().st_mtime)
    
    logger.info(f"Arquivo(s) Parquet encontrado(s): {len(arquivos)} — ref: {arquivo_ref.name}")

    try:
        partes = [pd.read_parquet(a) for a in arquivos]
        df = pd.concat(partes, ignore_index=True)
        logger.info("Carregados %d registros de %d arquivo(s)", len(df), len(partes))
        return df, arquivo_ref

    except Exception as e:
        logger.error(f"Erro ao carregar {arquivo_ref.name}: {e}")
        return pd.DataFrame(), arquivo_ref

def deletar_arquivo(arquivo: Path | None):
    if arquivo and arquivo.exists():
        arquivo.unlink()
        logger.info(f"Arquivo deletado: {arquivo.name}")
        
"""def normalizar_bairro(bairro_raw, MAPA_BAIRROS):
    key = str(bairro_raw).strip().lower()
    normalizado = MAPA_BAIRROS.get(key)
    
    if normalizado is None:
        print(f"⚠️ Bairro sem mapeamento: '{bairro_raw}'")
        return str(bairro_raw).strip()  # mantém original
    
    return normalizado"""

def normalizar_bairros(bairro, mapeamento):
    if not isinstance(bairro, str):
        return bairro
    b = bairro.strip().lower()
    if re.match(r'^\d+$', b) or b in ("s/n", "s/b", ""):
        return "s/b"
    b_norm = unicodedata.normalize('NFD', b).encode('ascii', 'ignore').decode('utf-8')
    for nome_correto, variacoes in mapeamento.items():
        if any(v in b_norm for v in variacoes):
            return nome_correto
    if "bairro" in b:
        b = b.split("bairro")[-1].strip(" ,.-")
        if b:
            return b
    return bairro
        
def limpando_dados(
         name_arquivo_saida: str,
         pasta_dados : Path,
         name_arquivo_zap : str = None, 
         name_arquivo_vivareal: str = None, 
         name_arquivo_chave_mao: str = None,
         name_arquivo_olx: str = None, 
         name_arquivo_imovelweb: str = None,
         batch: int = 1,
         tipo_async: bool = False,
         cidade_localizacao: str = 'Joinville', 
         cidade_limpeza: str = 'joinville',
         estado_limpeza: str = 'sc', 
         estado_localizacao: str = 'SC',
         pais: str = 'Brasil', 
         MAPA_BAIRROS: dict = None,
         MAPA_CIDADES: str = None,
         filtro_bairro: bool = False,):
    
    logger.info(f"Iniciando limpeza de dados de imóveis de {cidade_limpeza}...")
    
    logger.info(f"Pasta de dados: {pasta_dados}")

    pasta_dados.mkdir(parents=True, exist_ok=True)

    # DataFrames de saída — sempre definidos para o concat final nunca falhar
    df_zap_endereco = pd.DataFrame()
    df_vivareal_endereco = pd.DataFrame()
    df_chave_mao_endereco = pd.DataFrame()
    df_olx_endereco = pd.DataFrame()
    df_imovelweb_endereco = pd.DataFrame()

    arquivo_zap = None
    arquivo_vivareal = None
    arquivo_chave_mao = None
    arquivo_olx = None
    arquivo_imovelweb = None

    def _safe_concat_endereco(df_original: pd.DataFrame, df_parsed: pd.DataFrame) -> pd.DataFrame:
        if df_parsed is None or df_parsed.empty:
            return df_original
        overlap = set(df_original.columns) & set(df_parsed.columns)
        if overlap:
            logger.warning(f"Colunas sobrepostas {overlap} - removendo do original")
            df_original = df_original.drop(columns=list(overlap))
        if 'uf' in df_original.columns and 'estado' in df_parsed.columns:
            df_original = df_original.drop(columns=['uf'])
        df_out = pd.concat([df_original, df_parsed], axis=1)
        if df_out.columns.duplicated().any():
            dups = df_out.columns[df_out.columns.duplicated()].tolist()
            logger.warning(f"Colunas duplicadas remanescentes {dups} - deduplicando")
            df_out = df_out.loc[:, ~df_out.columns.duplicated(keep='last')]
        return df_out

    if name_arquivo_zap is not None:
        df_zap, arquivo_zap = carregar_parquet(pasta_dados, name_arquivo_zap)
        if not df_zap.empty and 'endereco' in df_zap.columns:
            df_zap['fonte'] = 'zap_imoveis'
            df_zap_endereco_limpo = df_zap['endereco'].apply(lambda x: limpa_endereco_apply_zap(x, cidade_limpeza, estado_limpeza))
            df_zap_endereco = _safe_concat_endereco(df_zap, df_zap_endereco_limpo)
            logger.info(f"Quantidade de dados ZAP: {len(df_zap)}")
        else:
            logger.warning(f"Nenhum dado ZAP para processar. Pulando...")

    if name_arquivo_vivareal is not None:
        df_vivareal, arquivo_vivareal = carregar_parquet(pasta_dados, name_arquivo_vivareal)
        if not df_vivareal.empty and 'endereco' in df_vivareal.columns:
            df_vivareal['fonte'] = 'viva_real'
            df_vivareal_endereco_limpo = df_vivareal['endereco'].apply(lambda x: limpa_endereco_apply_zap(x, cidade_limpeza, estado_limpeza))
            df_vivareal_endereco = _safe_concat_endereco(df_vivareal, df_vivareal_endereco_limpo)
            logger.info(f"Quantidade de dados Vivareal: {len(df_vivareal)}")
        else:
            logger.warning(f"Nenhum dado Vivareal para processar. Pulando...")

    if name_arquivo_chave_mao is not None:
        df_chave_mao, arquivo_chave_mao = carregar_parquet(pasta_dados, name_arquivo_chave_mao)
        if not df_chave_mao.empty and 'endereco' in df_chave_mao.columns:
            df_chave_mao['fonte'] = 'chave_mao'
            df_chave_mao_endereco_limpo = df_chave_mao['endereco'].apply(lambda x: limpa_endereco_apply_chave_mao(x, cidade_limpeza, estado_limpeza))
            df_chave_mao_endereco = _safe_concat_endereco(df_chave_mao, df_chave_mao_endereco_limpo)
            logger.info(f"Quantidade de dados Chave Mao: {len(df_chave_mao)}")
        else:
            logger.warning(f"Nenhum dado Chave Mao para processar. Pulando...")

    if name_arquivo_olx is not None:
        df_olx, arquivo_olx = carregar_json(pasta_dados, name_arquivo_olx)
        if not df_olx.empty and 'endereco' in df_olx.columns:
            df_olx['fonte'] = 'olx'
            df_olx_endereco_limpo = df_olx['endereco'].apply(lambda x: limpa_endereco_apply_olx(x, cidade_limpeza, estado_limpeza))
            df_olx_endereco = _safe_concat_endereco(df_olx, df_olx_endereco_limpo)
            logger.info(f"Quantidade de dados OLX: {len(df_olx)}")
        else:
            logger.warning(f"Nenhum dado OLX para processar. Pulando...")

    if name_arquivo_imovelweb is not None:
        df_imovelweb, arquivo_imovelweb = carregar_parquet(pasta_dados, name_arquivo_imovelweb)
        if not df_imovelweb.empty and 'endereco' in df_imovelweb.columns:
            df_imovelweb['fonte'] = 'imovelweb'
            df_imovelweb_endereco_limpo = df_imovelweb['endereco'].apply(lambda x: limpa_endereco_apply_imovelweb(x, cidade_limpeza, estado_limpeza))
            df_imovelweb_endereco = _safe_concat_endereco(df_imovelweb, df_imovelweb_endereco_limpo)
            logger.info(f"Quantidade de dados ImovelWeb: {len(df_imovelweb)}")
        else:
            logger.warning(f"Nenhum dado ImovelWeb para processar. Pulando...")
        
    #df_zap_endereco_limpo = df_zap['endereco'].apply(lambda x: limpa_endereco_apply_zap(x, cidade_limpeza, estado_limpeza))
    #df_vivareal_endereco_limpo = df_vivareal['endereco'].apply(lambda x: limpa_endereco_apply_zap(x, cidade_limpeza, estado_limpeza))
    #df_chave_mao_endereco_limpo = df_chave_mao['endereco'].apply(lambda x: limpa_endereco_apply_chave_mao(x, cidade_limpeza, estado_limpeza))
    #df_olx_endereco_limpo = df_olx['endereco'].apply(lambda x: limpa_endereco_apply_olx(x, cidade_limpeza, estado_limpeza))
    
    #df_zap_endereco =  pd.concat([df_zap, df_zap_endereco_limpo], axis=1)
    #df_vivareal_endereco =  pd.concat([df_vivareal, df_vivareal_endereco_limpo], axis=1)
    #df_chave_mao_endereco =  pd.concat([df_chave_mao, df_chave_mao_endereco_limpo], axis=1)
    #df_olx_endereco =  pd.concat([df_olx, df_olx_endereco_limpo], axis=1)

    frames = [
        df_zap_endereco if name_arquivo_zap is not None else pd.DataFrame(),
        df_vivareal_endereco if name_arquivo_vivareal is not None else pd.DataFrame(),
        df_chave_mao_endereco if name_arquivo_chave_mao is not None else pd.DataFrame(),
        df_olx_endereco if name_arquivo_olx is not None else pd.DataFrame(),
        df_imovelweb_endereco if name_arquivo_imovelweb is not None else pd.DataFrame(),
    ]
    # DataFrames vazios não têm colunas: concatená-los gera um df sem colunas e
    # o filtro por 'cidade' explode com KeyError em vez de apontar a causa real.
    frames = [f for f in frames if not f.empty]

    if not frames:
        raise RuntimeError(
            f"Nenhum dado de entrada encontrado em {pasta_dados} para os padrões "
            f"solicitados: zap={name_arquivo_zap}, vivareal={name_arquivo_vivareal}, "
            f"chave_mao={name_arquivo_chave_mao}, olx={name_arquivo_olx}, "
            f"imovelweb={name_arquivo_imovelweb}. "
            "Verifique se a coleta/consolidação rodou e se os arquivos estão no checkout."
        )

    df = pd.concat(frames, axis=0, ignore_index=True)

    #logger.info(f"Total de registros carregados: {len(df)} (zap: {len(df_zap)} | vivareal: {len(df_vivareal)} | chave_mao: {len(df_chave_mao)} | olx: {len(df_olx)})")

    if 'cidade' not in df.columns:
        raise RuntimeError(
            f"Coluna 'cidade' ausente após o parsing de endereço. "
            f"Colunas disponíveis: {list(df.columns)}"
        )

    logger.info(f"Filtrando por cidade: {cidade_limpeza}...")

    df_cidade = df[df['cidade'].isin([cidade_limpeza])]
    
    logger.info(f"Registros após filtro de cidade: {len(df_cidade)} | Registros removidos: {len(df) - len(df_cidade)}")
    
    # Limpeza
    df_limpo, timeout_ocorrido = asyncio.run(limpando_dados_cidades(df_cidade, 
                                        batch = batch,
                                        pasta_dados=pasta_dados,
                                        cidade_limpeza= cidade_limpeza, 
                                        cidade_localizacao= cidade_localizacao,
                                        tipo_async=tipo_async,
                                        estado_limpeza= estado_limpeza,
                                        estado_localizacao= estado_localizacao, 
                                        pais= pais
                                        ))

    if MAPA_BAIRROS:
        df_limpo['bairro'] = df_limpo['bairro'].apply(normalizar_bairros, args=(MAPA_BAIRROS,))
        
    if MAPA_CIDADES:
        df_limpo.loc[df_limpo['cidade'].str.contains(MAPA_CIDADES, na=False), 'cidade'] = cidade_limpeza

    # Remove duplicatas DEPOIS de unificar bairro/cidade. Antes, "Bairro X" e "X" contavam
    # como unidades diferentes e as duas linhas sobreviviam para o mesmo imovel -- o
    # p50_bairro e o treino contavam aquela unidade duas vezes. O desempate entre portais
    # fica com o imovelweb, o unico que publica a idade (ver
    # deduplicar_manter_fonte_prioritaria em funcoes_limpando_dados_imoveis).
    colunas_dedup = ['valor_imovel', 'rua', 'bairro', 'metragem', 'quartos', 'preco_por_m2', 'banheiros', 'lat', 'lng']
    
    colunas_dedup = [c for c in colunas_dedup if c in df_limpo.columns]  

    antes = len(df_limpo)
    
    df_limpo = deduplicar_manter_fonte_prioritaria(df_limpo, colunas_dedup)
    
    logger.info(f"Duplicatas removidas: {antes - len(df_limpo)} | Registros finais: {len(df_limpo)}")
        
    if filtro_bairro:
        df_limpo = df_limpo[df_limpo['bairro'].isin([filtro_bairro])]

    logger.info(f"Coluna 'bairro' corrigida...")
    
    df_limpo = df_limpo.groupby('bairro').filter(lambda x: len(x) > 1)

    for col in ('lat', 'lng'):
        if col in df_limpo.columns:
            df_limpo[col] = pd.to_numeric(df_limpo[col], errors='coerce')

    # ── Predição de idade (se modelo treinado existir) ────────────────
    import json
    import joblib

    logger.info("🔍 Buscando modelos de idade treinados...")
    metadados_idade = sorted(pasta_dados.glob(f"*_preditor_idade_*.json"))
    joblibs_idade = sorted(pasta_dados.glob(f"*_preditor_idade_*.joblib"))

    logger.info("Metadados encontrados: %d | Modelos encontrados: %d",
                len(metadados_idade), len(joblibs_idade))

    if metadados_idade and joblibs_idade:
        try:
            meta_path = metadados_idade[-1]
            joblib_path = joblibs_idade[-1]

            logger.info("Usando metadado: %s", meta_path.name)
            logger.info("Usando modelo: %s", joblib_path.name)

            with open(meta_path, 'r', encoding='utf-8') as f:
                metadados = json.load(f)

            features_num = metadados.get("features_numericas", [])
            features_cat = metadados.get("features_categoricas", [])
            modelo_nome = metadados.get("modelo", "desconhecido")

            logger.info("Modelo: %s | Features num: %d | Features cat: %d",
                        modelo_nome, len(features_num), len(features_cat))

            logger.info("Carregando modelo...")
            modelo_idade = joblib.load(joblib_path)

            logger.info("Preparando features para predição...")
            df_pred = df_limpo.copy()

            for col in features_num:
                if col in df_pred.columns:
                    df_pred[col] = pd.to_numeric(df_pred[col], errors="coerce")

            if "bairro" in df_pred.columns:
                df_pred["bairro"] = df_pred["bairro"].fillna("desconhecido").astype(str)

            if "quartos_por_metro" in features_num:
                df_pred["quartos_por_metro"] = df_pred.get("quartos", 0) / df_pred["metragem"].replace(0, np.nan)
            if "vagas_por_metro" in features_num:
                df_pred["vagas_por_metro"] = df_pred.get("vagas", 0) / df_pred["metragem"].replace(0, np.nan)

            if "n_carac_comum" in features_num:
                df_pred["n_carac_comum"] = df_pred["caracteristicas_comum"].apply(
                    lambda x: len(x) if isinstance(x, list) else 0
                )
            if "n_carac_privada" in features_num:
                df_pred["n_carac_privada"] = df_pred["caracteristicas_privativa"].apply(
                    lambda x: len(x) if isinstance(x, list) else 0
                )

            tem_comum = any(f.startswith("comum_") for f in features_num)
            tem_priv = any(f.startswith("priv_") for f in features_num)
            if tem_comum or tem_priv:
                for idx, row in df_pred.iterrows():
                    if tem_comum:
                        for flag, val in processar_flags(row.get("caracteristicas_comum", []), "comum", CARAC_COMUM_FLAGS).items():
                            if flag in features_num:
                                df_pred.at[idx, flag] = val
                    if tem_priv:
                        for flag, val in processar_flags(row.get("caracteristicas_privativa", []), "priv", CARAC_PRIVADA_FLAGS).items():
                            if flag in features_num:
                                df_pred.at[idx, flag] = val

                for prefixo, flags in [("comum", CARAC_COMUM_FLAGS), ("priv", CARAC_PRIVADA_FLAGS)]:
                    for f in flags:
                        col = f"{prefixo}_{f}"
                        if col in df_pred.columns and col in features_num:
                            df_pred[col] = df_pred[col].astype(int)

            # ── Suites (extraído de caracteristicas) ──────────────────────────
            def extrair_suites(arr):
                if not isinstance(arr, (list, tuple, np.ndarray)):
                    return np.nan
                for item in arr:
                    s = str(item).lower()
                    if 'suíte' in s or 'suite' in s:
                        if '0 su' in s: return 0
                        for n in range(1, 7):
                            if f'{n} su' in s: return n
                return np.nan

            df_limpo['suites'] = df_limpo['caracteristicas'].apply(extrair_suites)
            logger.info("Coluna 'suites' extraída de caracteristicas.")

            logger.info("Predizendo idade para %d registros...", len(df_pred))
            all_features = features_num + features_cat
            X_pred = df_pred[all_features]
            df_limpo["predicao_idade"] = modelo_idade.predict(X_pred)

            logger.info("✅ predicao_idade adicionada com sucesso (modelo: %s)", joblib_path.name)

            # Deletar versões anteriores (manter o mais recente)
            if len(metadados_idade) > 1:
                antigos_meta = metadados_idade[:-1]
                antigos_joblib = joblibs_idade[:-1]

                for meta in antigos_meta:
                    try:
                        meta.unlink()
                        logger.info("🗑️ Metadado antigo removido: %s", meta.name)
                    except Exception as e:
                        logger.warning("Erro ao remover metadado %s: %s", meta.name, e)

                for jb in antigos_joblib:
                    try:
                        jb.unlink()
                        logger.info("🗑️ Modelo antigo removido: %s", jb.name)
                    except Exception as e:
                        logger.warning("Erro ao remover modelo %s: %s", jb.name, e)

                logger.info("🗑️ %d versões antigas removidas (metadados + modelos)", len(antigos_meta))
            else:
                logger.info("ℹ️ Apenas 1 versão encontrada. Nenhum arquivo removido.")

        except Exception as e:
            logger.warning("⚠️ Erro ao predizer idade: %s. Coluna predicao_idade não adicionada.", e)
    else:
        logger.info("ℹ️ Nenhum modelo de idade encontrado. Coluna predicao_idade não adicionada.")

    # Usa a primeira fonte que realmente carregou um arquivo
    data_ref = "sem_data"
    for arquivo in (arquivo_zap, arquivo_vivareal, arquivo_chave_mao, arquivo_olx, arquivo_imovelweb):
        if arquivo is not None:
            data_ref = arquivo.stem.split('_')[-1]
            break
    
    caminho_saida = pasta_dados / f'{name_arquivo_saida}_{data_ref}.parquet'
    
    #df_limpo.to_csv(caminho_saida, index=False, encoding='utf-8')
    
    df_limpo.to_parquet(caminho_saida, index=False, compression='snappy')
    
    logger.info(f"Arquivo salvo: {caminho_saida.name}")

    if timeout_ocorrido:
        logger.warning("⏱️ Timeout do geocode atingido — arquivos originais MANTIDOS")
    elif not df_limpo.empty:
        
        total_registros = len(df_limpo)
        
        nulos_lat = df_limpo['lat'].isna().sum() + (df_limpo['lat'] == '').sum()
        
        porcentagem_vazio = (nulos_lat / total_registros) * 100
        
        logger.info(f"Validação de Latitude: {nulos_lat}/{total_registros} ({porcentagem_vazio:.2f}% vazios)")

        # 2. Só deleta se a metade (50%) ou mais da coluna ESTIVER preenchida
        if porcentagem_vazio < 50:
            fontes_esperadas = [
                ("ZAP",       arquivo_zap,       name_arquivo_zap),
                ("Vivareal",  arquivo_vivareal,  name_arquivo_vivareal),
                ("Chave Mao", arquivo_chave_mao, name_arquivo_chave_mao),
                ("OLX",       arquivo_olx,       name_arquivo_olx),
                ("ImovelWeb", arquivo_imovelweb, name_arquivo_imovelweb),
            ]

            fontes_faltando = [
                nome for nome, arquivo, solicitado in fontes_esperadas
                if solicitado is not None and arquivo is None
            ]

            if fontes_faltando:
                logger.warning(
                    f"⚠️ Fonte(s) ausente(s): {', '.join(fontes_faltando)}. "
                    "Nenhum arquivo original será deletado."
                )
            elif os.getenv("MANTER_ARQUIVOS_BRUTOS", "false").lower() == "true":
                logger.info(
                    "MANTER_ARQUIVOS_BRUTOS=true — arquivos brutos preservados "
                    "para permitir reprocessamento/re-run da limpeza."
                )
            else:
                logger.info("✅ Dados de localização validados. Procedendo com a deleção dos arquivos temporários.")

                if name_arquivo_zap is not None:
                    deletar_arquivo(arquivo_zap)
                    logger.info("✅ Arquivo Zap deletado.")

                if name_arquivo_vivareal is not None:
                    deletar_arquivo(arquivo_vivareal)
                    logger.info("✅ Arquivo Vivareal deletado.")

                if name_arquivo_chave_mao is not None:
                    deletar_arquivo(arquivo_chave_mao)
                    logger.info("✅ Arquivo Chave Mao deletado.")

                if name_arquivo_olx is not None:
                    deletar_arquivo(arquivo_olx)
                    logger.info("✅ Arquivo OLX deletado.")

                # ImovelWeb PRESERVADO: é o bruto do treinar_preditor_idade,
                # que o deleta ao final quando o treino conclui com sucesso.
                if name_arquivo_imovelweb is not None:
                    logger.info("Arquivo ImovelWeb preservado para o preditor de idade.")

                logger.info("✅ Arquivos originais deletados.")
        else:
            logger.warning("⚠️ ALERTA: Mais de 50% da coluna 'lat' está vazia!")
            logger.warning("Os arquivos originais foram MANTIDOS para conferência.")
    else:
        logger.error("❌ DataFrame limpo está vazio. Operação de deleção abortada.")
    
    logger.info("Processo de limpeza de dados concluído.")
    
    

def criar_area_ranges(inicio_total: int, fim_total: int, regras_intervalo: list):
    """
    Cria dicionário de ranges seguindo a lógica: inicio = fim_anterior + 1.
    
    regras_intervalo: Lista de tuplas (ate_qual_area, tamanho_do_passo)
    Ex: [(100, 5), (500, 50)] -> Ate 100m² pula de 5 em 5. Ate 500m² pula de 50 em 50.
    """
    ranges = {}
    atual = inicio_total
    
    # Ordena as regras pelo limite de área para garantir a lógica
    regras_intervalo.sort(key=lambda x: x[0])
    
    for limite, passo in regras_intervalo:
        while atual <= limite and atual < fim_total:
            inicio = atual
            fim = atual + passo
            
            # Garante que não ultrapasse o limite atual da regra nem o fim total
            if fim > limite:
                fim = limite
            if fim > fim_total:
                fim = fim_total
                
            ranges[str(inicio)] = str(fim)
            
            # Regra: Próximo inicio = fim anterior + 1
            atual = fim + 1
            
    # Caso o fim_total seja muito grande (o "infinito" da busca)
    # Adicionamos o último range manualmente se ainda não chegamos lá
    if atual <= fim_total:
        ranges[str(atual)] = str(fim_total)
        
    return ranges


