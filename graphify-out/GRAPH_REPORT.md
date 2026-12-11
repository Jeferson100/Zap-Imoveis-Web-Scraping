# Graph Report - Preco-Imoveis  (2026-11-13)

## Corpus Check
- 137 files · ~83,706 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1431 nodes · 3357 edges · 80 communities (43 shown, 37 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 225 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Coleta ImovelWeb (async)
- Classificador de fotos (treino)
- Scraping Zap (detalhe async)
- Scraping VivaReal (detalhe async)
- App Streamlit (paginas)
- Coleta Chaves na Mao (async)
- Roteador LLM (provedores)
- Julgador ConvNeXt de fotos
- Dependencias sklearn e MLflow
- Engenharia de features
- Catalogo de modelos LLM
- Flip LangGraph (loop roteado)
- Scraper Chaves na Mao (sync)
- Tracing do flip
- Flip deep agent
- Grafo principal do flip
- Subgrafo de imagens
- Exportacao ONNX e topicos
- Predicao de preco (Keras)
- Limpeza de dados imobiliarios
- MLflowManager
- Classificacao DGEMMA
- Flip react agent
- Metricas de fotos
- Tools do flip (metricas)
- MLP e teste incremental
- Scraper OLX (async)
- Roteador NVIDIA
- Coleta Chaves v2 (async)
- Scraper Zap (sync)
- Links ImovelWeb (sync)
- Selecao de modelos
- Julgador Laya
- Preprocessador e teste incremental
- Preditor com intervalo (MAPIE)
- FactoryModelos (Optuna)
- Links ImovelWeb (async)
- Links OLX (async)
- Rodar react flip
- Exportar dados
- Agente de validacao
- Indices de localizacao (POIs)
- Limpeza de enderecos
- Analise do modelo de preco
- App streamlit 2
- Gerar features modelo
- Utils
- Schemas
- Teste incremental features async
- Total page olx
- Funcoes limpando dados imoveis
- Selecao modelos mlflow
- Otimizador optuna
- Preprocessador
- Roteador llms
- Roteador zai
- Olx (async)
- Funcoes limpando dados imoveis
- Validar site
- Olx coleta
- Calibracao
- Funcoes limpando dados imoveis
- Roteador huggingface
- Roteador openrouter
- Roteador cerebras
- Funcoes limpando dados imoveis
- Funcoes limpando dados imoveis
- Funcoes limpando dados imoveis
- Funcoes limpando dados imoveis
- Exportar pois
- Exportar modelo js
- Teste incremental features async
- Preprocessador
- Preprocessador
- Chave mao (sync)
- Zap imoveis (sync)

## God Nodes (most connected - your core abstractions)
1. `gerar_pagina_analise_imoveis()` - 47 edges
2. `MLflowManager` - 30 edges
3. `TesteIncrementalFeaturesAsync` - 26 edges
4. `ChavesNaMaoScraper` - 24 edges
5. `OLXScraperAsync` - 24 edges
6. `VivaRealDadosImovelAsync` - 22 edges
7. `ZapScraperDadosImovelAsync` - 22 edges
8. `FactoryModelos` - 21 edges
9. `LlmRouter` - 21 edges
10. `ChavesNaMaoScraperAsync` - 21 edges

## Surprising Connections (you probably didn't know these)
- `carregar_modelo_e_stats()` --uses--> `PreditorComIntervalo`  [INFERRED]
  app/app_streamlit_2.py → src/intervalo_predicao.py
- `gerar_pagina_predicao()` --uses--> `CriandoIndicesIndividuais`  [INFERRED]
  app/app_streamlit_2.py → src/criando_indices_individuais.py
- `gerar_pagina_predicao()` --calls--> `aplicar_score_texto()`  [INFERRED]
  app/app_streamlit_2.py → src/funcoes_engenharia_features.py
- `payload_de()` --calls--> `converter_numpy()`  [INFERRED]
  scripts/rodar_react_flip.py → src/shared/serialization.py
- `rodar()` --calls--> `avaliar_imovel_react()`  [INFERRED]
  scripts/rodar_react_flip.py → src/agente_potencial_flip/react_agent_flip.py

## Import Cycles
- None detected.

## Communities (80 total, 37 thin omitted)

### Community 0 - "Coleta ImovelWeb (async)"
Cohesion: 0.07
Nodes (17): main(), retry_com_backoff(), ConstrutorKeras, DadosImovelImovelWeb, _decodificar_coordenada(), _feature(), ImovelWebDadosImovelAsync, _limpar_descricao() (+9 more)

### Community 1 - "Classificador de fotos (treino)"
Cohesion: 0.06
Nodes (41): avaliar_tarefa(), conferir(), configurar_log(), irmaos(), main(), probs_oof(), quadro(), _SemRuido (+33 more)

### Community 2 - "Scraping Zap (detalhe async)"
Cohesion: 0.07
Nodes (6): DadosImovel, scrape(), ZapScraperDadosImovelAsync, main(), ZapScraperLinksAsync, ZapImoveisColeta

### Community 3 - "Scraping VivaReal (detalhe async)"
Cohesion: 0.07
Nodes (6): DadosImovel, scrape(), VivaRealDadosImovelAsync, main(), VivaRealScraperLinksAsync, VivaRealColeta

### Community 4 - "App Streamlit (paginas)"
Cohesion: 0.08
Nodes (3): carregar_mais_recentes_por_fonte(), gerar_pagina_analise_imoveis(), remover_outliers()

### Community 5 - "Coleta Chaves na Mao (async)"
Cohesion: 0.07
Nodes (7): ChavesMaoColeta, ChavesNaMaoScraperAsync, DadosImovel, main(), ChaveMaoScraperLinksAsync, main(), TotalPageChavesNaMao

### Community 6 - "Roteador LLM (provedores)"
Cohesion: 0.10
Nodes (3): RouterGroq, RouterLangChainNvidia, RouterOpenaiNvidia

### Community 7 - "Julgador ConvNeXt de fotos"
Cohesion: 0.11
Nodes (17): _agregar(), _carregar(), _carregar_foto(), ClassificadorIndisponivel, disponivel(), _fallback(), _folds(), _grupos_por_ambiente() (+9 more)

### Community 9 - "Engenharia de features"
Cohesion: 0.09
Nodes (17): _ajustar_score_texto(), aplicar_score_texto(), criar_clusters_bairro(), criar_features_bairro(), criar_razoes(), criar_score_texto(), engenharia_features_completa(), extrair_amenidades() (+9 more)

### Community 10 - "Catalogo de modelos LLM"
Cohesion: 0.12
Nodes (17): _carregar_env(), _cerebras(), classificar_modelos(), e_open_source(), enriquecer_com_openrouter(), exportar_catalogo_parquet(), _get(), _groq() (+9 more)

### Community 11 - "Flip LangGraph (loop roteado)"
Cohesion: 0.16
Nodes (16): avaliar_imovel_flip_loop(), _carimbo(), _fase_dados(), _fase_visao(), LoopFlipState, montar_grafo(), no_acao(), no_grader() (+8 more)

### Community 13 - "Tracing do flip"
Cohesion: 0.12
Nodes (5): _curto(), ExigePensamento, _origem(), _pensou_antes(), TrilhaFlip

### Community 14 - "Flip deep agent"
Cohesion: 0.10
Nodes (9): avaliar_imovel_deep(), descrever_fotos_tool(), EntradaDados, EntradaFotos, formatar_dados_tool(), _modelo(), _carregar_env(), criar_modelo_flip() (+1 more)

### Community 15 - "Grafo principal do flip"
Cohesion: 0.20
Nodes (12): avaliar_potencial_flip(), decidir_proximo_potencial_flip(), GrafoPotencialFlipState, preparar_dados(), refletor_potencial_flip(), analisar_imagens_e_validar(), avaliar_flip(), avaliar_imovel_completo() (+4 more)

### Community 16 - "Subgrafo de imagens"
Cohesion: 0.17
Nodes (13): disponivel(), FeedbackImagens, SubgrafoImagensState, _analise_fallback(), decidir_apos_julgamento(), decidir_proximo_imagens(), descrever_fotos(), extrair_analise() (+5 more)

### Community 17 - "Exportacao ONNX e topicos"
Cohesion: 0.15
Nodes (7): exportar_cidade(), main(), extrair_topicos(), limpar_descricoes_spacy(), treinar_modelo_topicos(), aplicar_topicos(), limpar_descricao_rapida()

### Community 18 - "Predicao de preco (Keras)"
Cohesion: 0.16
Nodes (9): _build_keras_from_trial(), comparar_modelos_mlflow(), _find_mlflow_experiment(), listar_experimentos_mlflow(), _log_feature_history(), _log_feature_store(), otimizar_mlp_com_mlflow(), objective_mlp() (+1 more)

### Community 19 - "Limpeza de dados imobiliarios"
Cohesion: 0.09
Nodes (8): classificar_tipo_imovel(), converter_para_data(), limpar_data_publicacao(), limpar_idade(), limpar_quartos(), limpar_valor_venda(), normalizar_tipo_imovel(), reclassificar_outros()

### Community 21 - "Classificacao DGEMMA"
Cohesion: 0.17
Nodes (7): agrega_conservacao(), classifica_conservacao(), _como_jpeg(), fotos_para_dataurls(), _payload_conservacao(), sonda_dgemma(), _url_redimensionada()

### Community 22 - "Flip react agent"
Cohesion: 0.13
Nodes (7): avaliar_imovel_react(), erro_permanente(), montar_mensagem(), descrever_fotos_tool(), metricas_flip_tool(), think_tool(), validar_dados_tool()

### Community 23 - "Metricas de fotos"
Cohesion: 0.13
Nodes (11): clean_target(), indices(), matriz_normalizada(), _normalizar(), tabela_classes(), _mdape(), objective(), _rmsle() (+3 more)

### Community 24 - "Tools do flip (metricas)"
Cohesion: 0.18
Nodes (9): calcular_metricas_flip(), custo_reforma_m2(), EntradaFotos, EntradaMetricas, EntradaPensamento, EntradaValidacao, explicar_metricas(), limpar_nan() (+1 more)

### Community 25 - "MLP e teste incremental"
Cohesion: 0.18
Nodes (3): OtimizadorMLP, objective_mlp(), TesteIncrementalFeatures

### Community 28 - "Coleta Chaves v2 (async)"
Cohesion: 0.19
Nodes (3): ChavesNaMaoScraperAsync, DadosImovel, main()

### Community 31 - "Selecao de modelos"
Cohesion: 0.20
Nodes (7): _catalogo_mais_recente(), _df_catalogo(), _filtrar(), modelos_para(), modelos_para_async(), _raiz_repo(), registrar_probe()

### Community 32 - "Julgador Laya"
Cohesion: 0.21
Nodes (6): detalhar_julgamento(), _fallback(), julgar_descricao(), LayaIndisponivel, _para_dez(), _router()

### Community 33 - "Preprocessador e teste incremental"
Cohesion: 0.25
Nodes (5): PreprocessadorFactory, _run(), _run(), _run(), _run()

### Community 38 - "Rodar react flip"
Cohesion: 0.24
Nodes (5): main(), payload_de(), raiz_repo(), rodar(), selecionar()

### Community 39 - "Exportar dados"
Cohesion: 0.24
Nodes (6): _carregar_por_bairros(), exportar_aluguel_cidade(), exportar_cidade(), gerar_dados_js(), main(), tabela_indices()

### Community 40 - "Agente de validacao"
Cohesion: 0.33
Nodes (6): FeedbackValidacao, ValidacaoDados, decidir_proximo_validacao(), refletor_validacao(), SubgrafoValidacaoState, validar_dados()

### Community 44 - "App streamlit 2"
Cohesion: 0.29
Nodes (6): _aplicar_topicos_descricao(), carregar_modelo_e_stats(), geocodificar_endereco_app(), gerar_pagina_predicao(), montar_features_predicao(), geocodificar_dataframe()

### Community 45 - "Gerar features modelo"
Cohesion: 0.24
Nodes (6): extrair_features_joblib(), main(), mes_do_stem(), processar_prefixo(), split_num_cat(), escolher_melhor_config()

### Community 46 - "Utils"
Cohesion: 0.26
Nodes (6): _baixar(), _detectar_mime(), _montar_item_url_direta(), processar_todos_lotes(), _com_semaforo(), _processar_um_lote()

### Community 47 - "Schemas"
Cohesion: 0.24
Nodes (3): AnaliseImagens, _coerce_str_list(), _chamar_extracao()

### Community 50 - "Funcoes limpando dados imoveis"
Cohesion: 0.22
Nodes (6): calculate_surroundings_index_v3_async(), fetch_osm_data_async(), fetch_osm_data_async_2(), main_example(), process_location(), processar_todos_scores_localizacao()

### Community 51 - "Selecao modelos mlflow"
Cohesion: 0.38
Nodes (7): buscar_melhores_por_incremento(), buscar_melhores_por_modelo(), buscar_melhores_top_n(), buscar_todos_runs(), deletar_runs_experimento(), orcamento_por_run(), otimizar_melhores_incrementos()

### Community 56 - "Olx (async)"
Cohesion: 0.22
Nodes (3): DadosImovel, attr_value(), extract_features()

### Community 57 - "Funcoes limpando dados imoveis"
Cohesion: 0.22
Nodes (5): _atualizar_centroides(), _calcular_centroides(), _carregar_cache_geocode(), preencher_todas_coordenadas(), _salvar_cache_geocode()

### Community 58 - "Validar site"
Cohesion: 0.47
Nodes (6): cidades_do_index(), main(), validar_cidades(), validar_conflitos(), validar_json(), validar_modelos()

### Community 61 - "Funcoes limpando dados imoveis"
Cohesion: 0.25
Nodes (3): extrair_coords_url(), preencher_coordenadas(), _preencher_coordenadas_inner()

### Community 65 - "Funcoes limpando dados imoveis"
Cohesion: 0.29
Nodes (3): _geocode_nominatim(), geocodificar_endereco(), TokenBucket

### Community 70 - "Exportar modelo js"
Cohesion: 0.53
Nodes (4): exportar_cidade(), extract_preprocessor(), extract_trees(), main()

### Community 71 - "Teste incremental features async"
Cohesion: 0.33
Nodes (3): executar_combo(), _treinar_mlp_opt(), _treinar_rede()

## Knowledge Gaps
- **37 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `RouterApiNvidia` connect `Roteador NVIDIA` to `Roteador llms`, `Roteador LLM (provedores)`?**
  _High betweenness centrality (0.041) - this node is a cross-community bridge._
- **Should `Coleta ImovelWeb (async)` be split into smaller, more focused modules?**
  _Cohesion score 0.07173539518900343 - nodes in this community are weakly interconnected._
- **Why does `TesteIncrementalFeaturesAsync` connect `Teste incremental features async` to `Preprocessador e teste incremental`, `FactoryModelos (Optuna)`, `Teste incremental features async`, `Dependencias sklearn e MLflow`, `Preprocessador`, `MLflowManager`, `Otimizador optuna`, `MLP e teste incremental`?**
  _High betweenness centrality (0.037) - this node is a cross-community bridge._
- **Should `Classificador de fotos (treino)` be split into smaller, more focused modules?**
  _Cohesion score 0.055900621118012424 - nodes in this community are weakly interconnected._
- **Why does `ImovelWebScraperLinksSync` connect `Links ImovelWeb (sync)` to `Coleta ImovelWeb (async)`?**
  _High betweenness centrality (0.031) - this node is a cross-community bridge._
- **Should `Scraping Zap (detalhe async)` be split into smaller, more focused modules?**
  _Cohesion score 0.06676342525399129 - nodes in this community are weakly interconnected._
- **Should `Scraping VivaReal (detalhe async)` be split into smaller, more focused modules?**
  _Cohesion score 0.07102040816326531 - nodes in this community are weakly interconnected._