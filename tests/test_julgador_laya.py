"""Testes offline do julgador tipado (Laya) e do nó `julgar_imagens`.

Nenhum teste carrega o modelo nem acessa a rede: o Router é substituído por um
dublê e `disponivel` é forçado. Segue o padrão do repo (`asyncio.run`, sem
`pytest-asyncio`).
"""

import asyncio
import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(ROOT_DIR, "src")
for p in (ROOT_DIR, SRC_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import importlib

import agente_avaliacao_imagens.julgador_laya as jl
from agente_avaliacao_imagens.schemas import AnaliseImagens, SubgrafoImagensState

# `agente_avaliacao_imagens/__init__.py` exporta o grafo com o mesmo nome do
# submodulo, o que sombreia o atributo no pacote; importlib devolve o modulo real.
sub = importlib.import_module("agente_avaliacao_imagens.subgrafo_imagens")


def _respostas(
    conservacao: float = 1.5,
    acabamento: float = 1.0,
    reforma: float = 1.0,
    confianca: float = 1.0,
    aceitavel: float = 0.9,
) -> dict:
    return {
        "conservacao": {"type": "score", "score": conservacao, "confidence": 0.5},
        "acabamento": {"type": "score", "score": acabamento, "confidence": 0.5},
        "reforma": {"type": "score", "score": reforma, "confidence": 0.5},
        "confianca": {"type": "score", "score": confianca, "confidence": 0.5},
        "aceitavel": {"type": "noul", "noul": aceitavel, "confidence": 0.9},
    }


class _RouterFake:
    def __init__(self, respostas: dict | None = None, erro: Exception | None = None):
        self.respostas = respostas if respostas is not None else _respostas()
        self.erro = erro
        self.chamadas = 0

    def predict(self, texto: str, perguntas: dict) -> dict:
        self.chamadas += 1
        if self.erro is not None:
            raise self.erro
        return {
            "answers": self.respostas,
            "routing": {"model": "fake"},
            "usage": {"input_tokens": 10, "output_tokens": 0},
        }


def _instalar(monkeypatch, router: _RouterFake) -> None:
    monkeypatch.setattr(jl, "_router", lambda: router)
    monkeypatch.setattr(jl, "disponivel", lambda: True)


# ---------------------------------------------------------------------------
# Conversão score/noul -> AnaliseImagens
# ---------------------------------------------------------------------------


def test_normaliza_scores_para_escala_0_10(monkeypatch):
    # conservacao tem 4 níveis (0..3); acabamento/reforma/confianca têm 3 (0..2)
    _instalar(monkeypatch, _RouterFake(_respostas(1.5, 1.0, 2.0, 0.0)))

    analise = jl.julgar_descricao("Sala com piso ceramico e mancha de infiltracao.")

    assert isinstance(analise, AnaliseImagens)
    assert analise.score_conservacao == 5.0   # 1.5 / 3 * 10
    assert analise.score_acabamento == 5.0    # 1.0 / 2 * 10
    assert analise.score_potencial_reforma == 10.0  # 2.0 / 2 * 10
    assert analise.confianca_imagem == 0.0
    assert analise.imagem_aceitavel is True


def test_score_fora_do_intervalo_e_limitado_a_dez(monkeypatch):
    _instalar(monkeypatch, _RouterFake(_respostas(conservacao=99.0)))

    analise = jl.julgar_descricao("Descricao qualquer de imovel.")

    assert analise.score_conservacao == 10.0


def test_noul_baixo_zera_scores_e_marca_inaceitavel(monkeypatch):
    _instalar(monkeypatch, _RouterFake(_respostas(aceitavel=0.2)))

    analise = jl.julgar_descricao("Uma selfie em frente ao espelho.")

    assert analise.imagem_aceitavel is False
    assert analise.score_conservacao == 0
    assert analise.score_acabamento == 0
    assert analise.score_potencial_reforma == 0
    assert analise.confianca_imagem == 0
    assert "nao parece ser de imovel" in analise.observacoes


def test_descricao_vazia_nao_chama_o_modelo(monkeypatch):
    router = _RouterFake()
    _instalar(monkeypatch, router)

    analise = jl.julgar_descricao("   ")

    assert router.chamadas == 0
    assert analise.imagem_aceitavel is False
    assert analise.observacoes == "Sem descricao"


def test_erro_do_modelo_vira_fallback_sem_levantar(monkeypatch):
    _instalar(monkeypatch, _RouterFake(erro=RuntimeError("cpu fora")))

    analise = jl.julgar_descricao("Sala de estar com piso de madeira.")

    assert analise.imagem_aceitavel is False
    assert analise.score_conservacao == 0
    assert "Falha no julgador" in analise.observacoes


def test_detalhar_julgamento_expoe_nota_e_probabilidade(monkeypatch):
    _instalar(monkeypatch, _RouterFake(_respostas(conservacao=1.5, aceitavel=0.8)))

    detalhe = jl.detalhar_julgamento("Sala com piso ceramico.")

    assert detalhe["conservacao"]["tipo"] == "score"
    assert detalhe["conservacao"]["nota_0_10"] == 5.0
    assert detalhe["aceitavel"]["tipo"] == "noul"
    assert detalhe["aceitavel"]["p_verdadeiro"] == 0.8
    assert detalhe["_routing"] == "fake"


# ---------------------------------------------------------------------------
# Nó `julgar_imagens` do grafo
# ---------------------------------------------------------------------------


def _estado(**kwargs) -> SubgrafoImagensState:
    return SubgrafoImagensState(
        fotos_urls=["https://example.com/foto.jpg"],
        descricao_foto="Sala com piso ceramico antigo e mancha de infiltracao.",
        **kwargs,
    )


def test_no_julgar_imagens_usa_laya_por_padrao(monkeypatch):
    monkeypatch.setattr(sub, "JULGADOR", "laya")
    monkeypatch.setattr(sub, "laya_disponivel", lambda: True)
    monkeypatch.setattr(sub, "julgar_descricao", lambda texto: jl._fallback("via laya"))

    async def fake_extrair(state):
        raise AssertionError("nao deveria cair no LLM")

    monkeypatch.setattr(sub, "extrair_analise", fake_extrair)

    resultado = asyncio.run(sub.julgar_imagens(_estado()))

    assert resultado["analise"].observacoes == "via laya"


def test_no_julgar_imagens_modo_llm_usa_extracao(monkeypatch):
    monkeypatch.setattr(sub, "JULGADOR", "llm")

    enviado = {}

    async def fake_extrair(state):
        enviado["chamou"] = True
        return {"analise": jl._fallback("via llm")}

    monkeypatch.setattr(sub, "extrair_analise", fake_extrair)

    resultado = asyncio.run(sub.julgar_imagens(_estado()))

    assert enviado.get("chamou") is True
    assert resultado["analise"].observacoes == "via llm"


def test_no_julgar_imagens_cai_para_llm_quando_laya_ausente(monkeypatch):
    monkeypatch.setattr(sub, "JULGADOR", "laya")
    monkeypatch.setattr(sub, "laya_disponivel", lambda: False)

    async def fake_extrair(state):
        return {"analise": jl._fallback("fallback llm")}

    monkeypatch.setattr(sub, "extrair_analise", fake_extrair)

    resultado = asyncio.run(sub.julgar_imagens(_estado()))

    assert resultado["analise"].observacoes == "fallback llm"


def test_grafo_encadeia_descrever_julgar_refletor():
    arestas = {(a.source, a.target) for a in sub.subgrafo_imagens.get_graph().edges}

    assert ("descrever_fotos", "julgar_imagens") in arestas
    assert ("julgar_imagens", "refletor_imagens") in arestas


# ---------------------------------------------------------------------------
# Capacidade do pacote `laya`
# ---------------------------------------------------------------------------


def test_disponivel_falso_quando_laya_nao_expoe_router(monkeypatch):
    import types

    fake = types.ModuleType("laya")  # fork laya-vision: só load_vlm, sem Router
    fake.load_vlm = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "laya", fake)

    assert jl.disponivel() is False


def test_disponivel_verdadeiro_quando_laya_expoe_router(monkeypatch):
    import types

    fake = types.ModuleType("laya")
    fake.Router = object
    monkeypatch.setitem(sys.modules, "laya", fake)

    assert jl.disponivel() is True


def test_no_julgar_imagens_cai_para_llm_quando_router_ausente(monkeypatch):
    monkeypatch.setattr(sub, "JULGADOR", "laya")
    monkeypatch.setattr(sub, "laya_disponivel", lambda: True)

    def fake_julgar(texto):
        raise jl.LayaIndisponivel("laya sem Router")

    async def fake_extrair(state):
        return {"analise": jl._fallback("fallback por excecao")}

    monkeypatch.setattr(sub, "julgar_descricao", fake_julgar)
    monkeypatch.setattr(sub, "extrair_analise", fake_extrair)

    resultado = asyncio.run(sub.julgar_imagens(_estado()))

    assert resultado["analise"].observacoes == "fallback por excecao"
