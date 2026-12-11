"""Testes do pacote de avaliação de imagens (API atual).

O arquivo antigo importava `CategoriaConservacao` e um pacote `subgrafos/` que
não existem mais no repositório; foi reescrito para a estrutura vigente.
Não acessa rede: `processar_todos_lotes` é substituído por um dublê.
"""

import asyncio
import importlib
import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(ROOT_DIR, "src")
for p in (ROOT_DIR, SRC_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from agente_avaliacao_imagens.schemas import AnaliseImagens, SubgrafoImagensState

subgrafo_imagens_module = importlib.import_module(
    "agente_avaliacao_imagens.subgrafo_imagens"
)


def test_analise_imagens_aceita_campos_tecnicos():
    analise = AnaliseImagens(
        score_conservacao=7.5,
        score_acabamento=6.0,
        score_potencial_reforma=8.0,
        confianca_imagem=8.5,
        imagem_aceitavel=True,
        problemas_visiveis=[],
        pontos_fortes=["Boa iluminação"],
        observacoes="Imóvel com conservação regular.",
    )

    assert analise.confianca_imagem == 8.5
    assert analise.imagem_aceitavel is True
    assert analise.pontos_fortes == ["Boa iluminação"]


def test_descrever_fotos_repassa_urls_e_incrementa_tentativa(monkeypatch):
    capturado = {}

    async def fake_processar_todos_lotes(urls, tamanho_lote):
        capturado["urls"] = list(urls)
        capturado["tamanho_lote"] = tamanho_lote
        return "descrição"

    monkeypatch.setattr(
        subgrafo_imagens_module, "processar_todos_lotes", fake_processar_todos_lotes
    )

    urls = ["https://example.com/a.jpg", "https://example.com/b.jpg"]
    state = SubgrafoImagensState(fotos_urls=urls)

    resultado = asyncio.run(subgrafo_imagens_module.descrever_fotos(state))

    assert resultado["descricao_foto"] == "descrição"
    assert resultado["tentativa"] == 1
    assert capturado["urls"] == urls


def test_descrever_fotos_sem_urls_nao_chama_modelo(monkeypatch):
    async def fake_processar_todos_lotes(urls, tamanho_lote):
        raise AssertionError("não deveria chamar o modelo sem URLs")

    monkeypatch.setattr(
        subgrafo_imagens_module, "processar_todos_lotes", fake_processar_todos_lotes
    )

    resultado = asyncio.run(
        subgrafo_imagens_module.descrever_fotos(SubgrafoImagensState(fotos_urls=[]))
    )

    assert resultado["descricao_foto"] == ""
    assert resultado["tentativa"] == 1
