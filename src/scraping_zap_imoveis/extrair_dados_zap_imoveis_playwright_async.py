import asyncio
import json
import logging
import random
import re
import sys
import time
from dataclasses import dataclass, field
from typing import Optional, List
from playwright.async_api import async_playwright, Page, BrowserContext
from playwright_stealth import Stealth

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

ANTI_DETECT_JS = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'languages', { get: () => ['pt-BR', 'pt', 'en-US', 'en'] });
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
Object.defineProperty(navigator, 'hardwareConcurrency', { get: () => 8 });
Object.defineProperty(navigator, 'deviceMemory', { get: () => 8 });
"""

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
]


@dataclass
class DadosImovel:
    """Estrutura de dados de um imóvel."""
    url: str
    titulo: Optional[str] = None
    metragem: Optional[str] = None
    banheiros: Optional[str] = None
    vagas: Optional[str] = None
    quartos: Optional[str] = None
    valor_imovel: Optional[str] = None
    condominio: Optional[str] = None
    endereco: Optional[str] = None
    iptu: Optional[str] = None
    descricao: Optional[str] = None
    data_criacao: Optional[str] = None
    caracteristicas: List[str] = field(default_factory=list)
    caracteristicas_privativa: List[str] = field(default_factory=list)
    caracteristicas_comum: List[str] = field(default_factory=list)
    fotos: List[str] = field(default_factory=list)
    link_maps: Optional[str] = None
    tipo_imovel: Optional[str] = None

    def to_dict(self) -> dict:
        return self.__dict__


class ZapScraperDadosImovelAsync:
    """Extrator assíncrono de dados detalhados de anúncios no Zap Imóveis."""

    MAX_RETRIES = 3
    RETRY_DELAY = 2  # segundos

    def __init__(self, url: str, headless: bool = True, proxy: Optional[dict] = None):
        self.url = url
        self.headless = headless
        self.proxy = proxy
        self._playwright = None
        self._browser = None
        self._pw_cm = None
        self._context: Optional[BrowserContext] = None
        self._user_agent = random.choice(USER_AGENTS)

    async def __aenter__(self):
        # Browser só é iniciado sob demanda (_ensure_browser) se o curl_cffi falhar.
        self._playwright = None
        self._browser = None
        self._pw_cm = None
        self._context = None
        return self

    async def _ensure_browser(self):
        if self._browser is not None:
            return
        try:
            self._pw_cm = Stealth().use_async(async_playwright())
            self._playwright = await self._pw_cm.__aenter__()
            self._browser = await self._playwright.chromium.launch(
                headless=self.headless,
                args=['--disable-blink-features=AutomationControlled']
            )
            viewport_w = random.randint(1850, 1980)
            viewport_h = random.randint(1020, 1120)
            context_kwargs = dict(
                viewport={"width": viewport_w, "height": viewport_h},
                user_agent=self._user_agent,
                locale="pt-BR",
                timezone_id="America/Sao_Paulo",
                device_scale_factor=random.choice([1, 1.25, 1.5, 2]),
                has_touch=False,
            )
            if self.proxy:
                context_kwargs["proxy"] = self.proxy
            self._context = await self._browser.new_context(**context_kwargs)
        except Exception as e:
            logger.error("Erro ao inicializar navegador: %s", e)
            raise

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        try:
            if self._context:
                await asyncio.wait_for(self._context.close(), timeout=10)
            if self._browser:
                await asyncio.wait_for(self._browser.close(), timeout=10)
            if self._pw_cm:
                await asyncio.wait_for(self._pw_cm.__aexit__(exc_type, exc_val, exc_tb), timeout=10)
        except Exception as e:
            logger.error("Erro ao fechar recursos: %s", e)


    async def _safe_get_text(
        self,
        page: Page,
        selector: str,
        is_testid: bool = False,
        multiple: bool = False,
        timeout: int = 3000,
    ) -> Optional[str] | List[str]:
        try:
            locator = (
                page.get_by_test_id(selector) if is_testid else page.locator(selector)
            )

            if multiple:
                texts = await locator.all_text_contents()
                return [t.strip() for t in texts if t.strip()]

            text = await locator.first.text_content(timeout=timeout)
            return text.strip() if text else None

        except Exception as e:
            logger.debug("Elemento não encontrado [%s]: %s", selector, e)
            return [] if multiple else None

    async def _extrair_iptu(self, page: Page) -> Optional[str]:
        try:
            valor = await (
                page.locator("div.value-item", has_text="IPTU")
                .locator("p.value-item__value")
                .text_content(timeout=3000)
            )
            return valor.strip() if valor else None
        except Exception:
            return await self._safe_get_text(page, "iptu", is_testid=True)

    async def _extrair_preco_via_jsonld(self, page: Page) -> Optional[str]:
        """Extrai o preço via JSON-LD (fallback robusto quando o CSS selector falha).

        Espelho do VivaReal: bloco @type == "Product" → offers.price.
        """
        try:
            scripts = page.locator('script[type="application/ld+json"]')
            count = await scripts.count()
            for i in range(count):
                content = await scripts.nth(i).inner_text(timeout=2000)
                data = json.loads(content)
                if data.get("@type") == "Product":
                    price = data.get("offers", {}).get("price")
                    if price is not None:
                        valor = f"R$ {price:,.0f}".replace(",", "X").replace(".", ",").replace("X", ".")
                        logger.debug("Preço extraído via JSON-LD: %s", valor)
                        return valor
        except Exception as e:
            logger.debug("Falha ao extrair preço via JSON-LD: %s", e)
        return None

    async def _extrair_preco_css_ou_jsonld(self, page: Page, url: str) -> Optional[str]:
        """Preço em cascata: CSS atual → JSON-LD → primeiro R$ do texto.

        A trava do fallback de texto depende da operação (venda ≥ 20000,
        aluguel ≥ 500) para não gravar condomínio/IPTU como preço.
        """
        valor = await self._safe_get_text(page, ".value-item__value-highlight .value-item__value")
        if valor:
            return valor
        valor = await self._extrair_preco_via_jsonld(page)
        if valor:
            return valor
        try:
            u = (url or "").lower()
            minimo = 500 if ("aluguel" in u or "alugar" in u) else 20000
            body = await page.locator("body").inner_text()
            m = re.search(r"R\$\s*([\d.,]+)", body)
            if m:
                n = int(re.sub(r"[^\d]", "", m.group(1)))
                if n >= minimo:
                    return m.group(0).strip()
        except Exception:
            logger.debug("Falha ao extrair preço via texto do body")
        return None

    @staticmethod
    def _tipo_do_slug(url: str) -> Optional[str]:
        """Tipo pelo slug: /imovel/venda-sobrados-3-quartos-... → 'Sobrados'.

        No Zap a operação vem primeiro (venda/aluguel) e o tipo é o SEGUNDO
        token, frequentemente no plural (sobrados, apartamentos).
        Mantém o cru (com plural); normalizar_tipo_imovel resolve no downstream
        ('sobrado' in 'sobrados' → casa, por substring).
        """
        try:
            m = re.search(
                r"/imovel/(?:venda|aluguel|alugar|locacao|locação|temporada)-([a-z]+)-",
                url or "", re.I,
            )
            if not m:
                return None
            s = m.group(1).capitalize()
            return s if 3 <= len(s) <= 20 else None
        except Exception:
            return None

    async def _extrair_tipo_imovel(self, page: Page, url: str) -> Optional[str]:
        """Tipo do anúncio em cascata (mesmo padrão Chaves/VivaReal).

        1) realtyType ancorado no id da URL > 2) primeiro objeto >
        3) string resolvida > 4) slug > 5) ld+json (@type → Casa/Apartamento/Terreno).
        Retorna o valor cru; normalizar_tipo_imovel normaliza no downstream.
        """
        def valido(s):
            return s is not None and 2 < len(s) < 60 and not s.startswith("$")

        m_id = re.search(r"/id-(\d+)", url or "", re.I)
        page_id = m_id.group(1) if m_id else None
        try:
            html = await page.content()
        except Exception:
            return self._tipo_do_slug(url)

        if page_id:
            m = re.search(
                r'"id"\s*:\s*' + page_id + r'([\s\S]{0,3000}?)'
                r'("realtyType"\s*:\s*"([^"]+)"|"realtyType"\s*:\s*\{[^}]*"name"\s*:\s*"([^"]+)")',
                html,
            )
            nome = (m.group(3) or m.group(4)) if m else None
            if valido(nome):
                return nome
        m2 = re.search(r'"realtyType"\s*:\s*\{\s*"name"\s*:\s*"([^"]+)"', html)
        if m2 and valido(m2.group(1)):
            return m2.group(1)
        m2 = re.search(r'"realtyType"\s*:\s*"([^"]+)"', html)
        if m2 and valido(m2.group(1)):
            return m2.group(1)
        slug = self._tipo_do_slug(url)
        if slug:
            return slug
        try:
            scripts = page.locator('script[type="application/ld+json"]')
            count = await scripts.count()
            for i in range(count):
                content = await scripts.nth(i).inner_text(timeout=2000)
                mobj = re.search(r'"itemOffered"\s*:\s*\{([^{}]*)', content)
                t = mobj and re.search(r'"@type"\s*:\s*"([^"]+)"', mobj.group(1))
                if t:
                    v = t.group(1)
                    if re.search(r"SingleFamilyResidence|^House$", v, re.I):
                        return "Casa"
                    if re.search(r"Apartment", v, re.I):
                        return "Apartamento"
                    if re.search(r"Land", v, re.I):
                        return "Terreno"
                    return v
        except Exception:
            logger.debug("Falha ao extrair tipo via JSON-LD")
        return None

    async def _extrair_links_imagens(self, page: Page) -> List[str]:
        links = []
        try:
            await page.wait_for_selector('[data-testid="carousel-photos"]', timeout=10000)
            #await page.wait_for_timeout(2000)

            carousel = page.locator('[data-testid="carousel-photos"]')
            if await carousel.count():
                await carousel.scroll_into_view_if_needed()
                #await page.wait_for_timeout(1000)

            sources = page.locator(
                '[data-testid="carousel-photos"] picture source[srcset*="resizedimgs"]'
            )
            count = await sources.count()
            for i in range(count):
                srcset = await sources.nth(i).get_attribute("srcset")
                if srcset:
                    url_alta_res = srcset.split(",")[-1].strip().split(" ")[0]
                    links.append(url_alta_res)

            if not links:
                html = await page.content()
                img_urls = re.findall(r'"image"\s*:\s*\[(.*?)\]', html, re.S)
                if img_urls:
                    urls = re.findall(r'"([^"]+)"', img_urls[0])
                    links = urls

            logger.info(f"Encontradas {len(links)} imagens")
        except Exception as e:
            logger.error("Erro ao extrair imagens: %s", e)

        return links

    async def _extrair_link_maps(self, page: Page) -> Optional[str]:
        try:
            return await page.locator('iframe[data-testid="map-iframe"]').get_attribute("src")
        except Exception as e:
            logger.debug("Erro ao extrair link maps: %s", e)
            return None

    _ATRIBUTOS_BASICOS = re.compile(
        r"^\s*(\d+([.,]\d+)?\s*m[²2]|\d+\s*(quarto|banheiro|vaga|su[ií]te)s?)\s*$",
        re.I,
    )

    async def _expandir_lista_caracteristicas(self, page: Page, painel) -> None:
        btn = painel.locator('button[data-cy="ldp-TextCollapse-btn"]').first
        try:
            if await btn.count() == 0:
                return
            texto = (await btn.inner_text(timeout=1500)).lower()
            if "mostrar mais" in texto:
                await btn.click()
                await page.wait_for_timeout(400)
        except Exception:
            return

    async def _itens_amenities(self, painel) -> List[str]:
        textos = await painel.locator(
            'ul[data-testid="amenities-list"] li span.amenities-item-text'
        ).all_text_contents()
        vistos = set()
        itens = []
        for texto in textos:
            limpo = texto.strip()
            if not limpo or limpo in vistos:
                continue
            vistos.add(limpo)
            itens.append(limpo)
        return itens

    async def _extrair_caracteristicas(self, page: Page) -> tuple[List[str], List[str]]:
        priv, comum = [], []
        try:
            aba_imovel = page.locator("#unitAmenities")
            if await aba_imovel.count():
                await aba_imovel.click()
                painel = page.locator("#panel-unitAmenities")
                await painel.wait_for(state="visible", timeout=5000)
                await self._expandir_lista_caracteristicas(page, painel)
                priv = await self._itens_amenities(painel)

            aba_condo = page.locator("#sectionAmenities")
            if await aba_condo.count():
                await aba_condo.click()
                painel = page.locator("#panel-sectionAmenities")
                await painel.wait_for(state="visible", timeout=5000)
                await self._expandir_lista_caracteristicas(page, painel)
                comum = await self._itens_amenities(painel)

            if not priv and not comum:
                secao = page.locator("#amenities-section")
                if await secao.count():
                    await self._expandir_lista_caracteristicas(page, secao)
                    priv = await self._itens_amenities(secao)

            if not priv and not comum:
                html = await page.content()
                m_priv = re.search(r'"privativeItems"\s*:\s*\[(.*?)\]', html, re.S)
                if m_priv:
                    priv = re.findall(r'"name"\s*:\s*"([^"]+)"', m_priv.group(1))
                m_com = re.search(r'"commonItems"\s*:\s*\[(.*?)\]', html, re.S)
                if m_com:
                    comum = re.findall(r'"name"\s*:\s*"([^"]+)"', m_com.group(1))
        except Exception as e:
            logger.debug("Erro ao extrair caracteristicas privativa/comum: %s", e)

        priv = [p for p in priv if p and not self._ATRIBUTOS_BASICOS.match(p)]
        comum = [c for c in comum if c]
        return priv, comum

    async def _extrair_dados_da_pagina(self, page: Page) -> DadosImovel:
        """Extrai todos os dados de uma página já carregada."""
        # Dispara todas as extrações em paralelo
        (
            titulo, metragem, banheiros, vagas, quartos,
            valor_venda, condominio, endereco, iptu,
            descricao, data_criacao, caracteristicas, fotos, link_maps,
            tipo_imovel,
        ) = await asyncio.gather(
            self._safe_get_text(page, "h1.text-neutral-130, h2.text-neutral-130"),
            self._safe_get_text(page, "p.font-secondary:has-text('m²')"),
            self._safe_get_text(page, "xpath=//p[text()='Banheiros']/following-sibling::div/p"),
            self._safe_get_text(page, "xpath=//p[text()='Vagas']/following-sibling::div/p"),
            self._safe_get_text(page, "xpath=//p[text()='Quartos']/following-sibling::div/p"),
            self._extrair_preco_css_ou_jsonld(page, self.url),
            self._safe_get_text(page, "condoFee", is_testid=True),
            self._safe_get_text(page, "location-address", is_testid=True),
            self._extrair_iptu(page),
            self._safe_get_text(page, "description-content", is_testid=True),
            self._safe_get_text(page, "listing-created-date", is_testid=True),
            self._safe_get_text(
                page,
                'ul[data-testid="amenities-list"] li span.amenities-item-text',
                multiple=True,
            ),
            self._extrair_links_imagens(page),
            self._extrair_link_maps(page),
            self._extrair_tipo_imovel(page, self.url),
        )
        priv, comum = await self._extrair_caracteristicas(page)

        return DadosImovel(
            valor_imovel=valor_venda,
            metragem=metragem,
            url=self.url,
            data_criacao=data_criacao,
            banheiros=banheiros,
            vagas=vagas,
            quartos=quartos,
            condominio=condominio,
            endereco=endereco,
            iptu=iptu,
            titulo=titulo,
            descricao=descricao,
            caracteristicas=caracteristicas,
            caracteristicas_privativa=priv,
            caracteristicas_comum=comum,
            link_maps=link_maps,
            fotos=fotos,
            tipo_imovel=tipo_imovel,
        )

    def _parse_html_ssr(self, html: str) -> Optional[DadosImovel]:
        """Extrai DadosImovel direto do HTML SSR do ZAP (DOM + ld+json + RSC)."""
        from bs4 import BeautifulSoup

        if any(m in html[:4000] for m in ("Attention Required", "Just a moment")):
            return None

        soup = BeautifulSoup(html, "html.parser")
        unesc = html.replace(r'\"', '"')

        def txt_sel(sel: str) -> Optional[str]:
            el = soup.select_one(sel)
            return el.get_text(" ", strip=True) if el else None

        def txt_testid(tid: str) -> Optional[str]:
            el = soup.find(attrs={"data-testid": tid})
            return el.get_text(" ", strip=True) if el else None

        titulo = txt_sel("h1.text-neutral-130, h2.text-neutral-130") or txt_sel("h1")
        endereco = txt_testid("location-address")
        descricao = txt_testid("description-content")
        data_criacao = txt_testid("listing-created-date")
        condominio = txt_testid("condoFee")

        # IPTU
        iptu = txt_testid("iptu")
        if not iptu:
            m_iptu = re.search(r'"yearlyIptu"\s*:\s*"?(\d+)"?', unesc)
            if m_iptu:
                iptu = f"R$ {m_iptu.group(1)}"

        # Preço via DOM / ld+json / RSC
        valor_venda = txt_testid("price-info-value")
        if not valor_venda:
            for s in soup.find_all("script", type="application/ld+json"):
                st = (s.string or s.get_text() or "").strip()
                if not st:
                    continue
                try:
                    data = json.loads(st)
                    offers = data.get("offers") if isinstance(data, dict) else None
                    if isinstance(offers, dict) and offers.get("price"):
                        valor_venda = f"R$ {offers['price']}"
                        break
                except Exception:
                    pass
        if not valor_venda:
            m_pr = re.search(r'"price"\s*:\s*"?(\d{4,})"?', unesc)
            if m_pr:
                valor_venda = f"R$ {m_pr.group(1)}"

        # Se não encontrou nem título nem preço, sinaliza falha para acionar fallback Playwright
        if not titulo and not valor_venda:
            return None

        # Metragem / quartos / banheiros / vagas
        metragem = None
        for p in soup.select("p.font-secondary"):
            t = p.get_text(" ", strip=True)
            if "m²" in t:
                metragem = t
                break
        if not metragem:
            m_a = re.search(r'"usableAreas"\s*:\s*\[\s*"?(\d+)"?', unesc)
            if m_a:
                metragem = f"{m_a.group(1)} m²"

        def spec_by_label(label: str, rsc_key: str) -> Optional[str]:
            for p in soup.find_all("p"):
                if p.get_text(strip=True) == label:
                    sib = p.find_next_sibling("div")
                    if sib:
                        t = sib.get_text(" ", strip=True)
                        if t:
                            return t
            m_k = re.search(rf'"{rsc_key}"\s*:\s*\[\s*"?(\d+)"?', unesc)
            return m_k.group(1) if m_k else None

        quartos = spec_by_label("Quartos", "bedrooms")
        banheiros = spec_by_label("Banheiros", "bathrooms")
        vagas = spec_by_label("Vagas", "parkingSpaces")

        if not data_criacao:
            m_dt = re.search(r'"createdAt"\s*:\s*"([^"]+)"', unesc)
            if m_dt:
                data_criacao = m_dt.group(1)

        if not condominio:
            m_cf = re.search(r'"monthlyCondoFee"\s*:\s*"?(\d+)"?', unesc)
            if m_cf:
                condominio = f"R$ {m_cf.group(1)}"

        # Características
        caracteristicas = [
            sp.get_text(" ", strip=True)
            for sp in soup.select('ul[data-testid="amenities-list"] li span.amenities-item-text')
            if sp.get_text(" ", strip=True)
        ]
        priv, comum = [], []
        m_priv = re.search(r'"privativeItems"\s*:\s*\[(.*?)\]', unesc, re.S)
        if m_priv:
            priv = [x.strip() for x in re.findall(r'"name"\s*:\s*"([^"]+)"', m_priv.group(1)) if x.strip()]
        m_com = re.search(r'"commonItems"\s*:\s*\[(.*?)\]', unesc, re.S)
        if m_com:
            comum = [x.strip() for x in re.findall(r'"name"\s*:\s*"([^"]+)"', m_com.group(1)) if x.strip()]
        if not caracteristicas and not priv:
            m_am = re.search(r'"amenities"\s*:\s*\[([^\]]*)\]', unesc)
            if m_am:
                caracteristicas = [x.strip() for x in re.findall(r'"([^"]+)"', m_am.group(1)) if x.strip()]

        # Fotos: prioriza ld+json (fotos únicas do anúncio principal); fallback resizedimgs deduplicado por arquivo
        fotos = []
        for s in soup.find_all("script", type="application/ld+json"):
            st = (s.string or "").strip()
            if not st:
                continue
            try:
                d = json.loads(st)
                imgs = d.get("image") if isinstance(d, dict) else None
                if isinstance(imgs, list) and imgs:
                    fotos = [u for u in imgs if isinstance(u, str) and u.startswith("http")]
                    break
                if isinstance(imgs, str) and imgs.startswith("http"):
                    fotos = [imgs]
                    break
            except Exception:
                pass
        if not fotos:
            vistos_id = set()
            for img_url in re.findall(r'https://resizedimgs\.zapimoveis\.com\.br/[^"\'\\\s]+', unesc):
                chave = img_url.rsplit("/", 1)[-1]
                if chave not in vistos_id:
                    vistos_id.add(chave)
                    fotos.append(img_url)

        # Link maps
        link_maps = None
        iframe = soup.select_one('iframe[src*="maps"]')
        if iframe and iframe.get("src"):
            link_maps = iframe["src"]
        else:
            m_lat = re.search(r'"lat"\s*:\s*(-?\d+\.\d+)', unesc)
            m_lon = re.search(r'"lon"\s*:\s*(-?\d+\.\d+)', unesc)
            if m_lat and m_lon:
                link_maps = f"https://www.google.com/maps?q={m_lat.group(1)},{m_lon.group(1)}"

        # Tipo de imóvel (unitTypes / URL slug)
        tipo_imovel = None
        m_ut = re.search(r'"unitTypes"\s*:\s*\[\s*"([^"]+)"', unesc)
        if m_ut:
            tipo_map = {
                "APARTMENT": "Apartamento",
                "HOME": "Casa",
                "CONDOMINIUM": "Casa de Condomínio",
                "TWO_STORY_HOUSE": "Sobrado",
                "PENTHOUSE": "Cobertura",
                "KITNET": "Kitnet",
                "FLAT": "Flat",
                "RESIDENTIAL_ALLOTMENT_LAND": "Terreno",
                "ALLOTMENT_LAND": "Terreno",
                "COMMERCIAL_PROPERTY": "Comercial",
            }
            tipo_imovel = tipo_map.get(m_ut.group(1).upper(), m_ut.group(1))
        if not tipo_imovel:
            m_slug = re.search(r"/imovel/(?:venda|aluguel)-([a-z-]+?)-(?:\d+-quartos?|com-|em-)", self.url, re.I)
            if m_slug:
                tipo_imovel = " ".join(w.capitalize() for w in m_slug.group(1).split("-"))

        return DadosImovel(
            valor_imovel=valor_venda,
            metragem=metragem,
            url=self.url,
            data_criacao=data_criacao,
            banheiros=banheiros,
            vagas=vagas,
            quartos=quartos,
            condominio=condominio,
            endereco=endereco,
            iptu=iptu,
            titulo=titulo,
            descricao=descricao,
            caracteristicas=caracteristicas,
            caracteristicas_privativa=priv,
            caracteristicas_comum=comum,
            link_maps=link_maps,
            fotos=fotos,
            tipo_imovel=tipo_imovel,
        )

    def _extrair_curl_sync(self) -> Optional[DadosImovel]:
        try:
            from curl_cffi import requests as cr
        except ImportError:
            return None
        try:
            resp = cr.get(self.url, impersonate="chrome", timeout=25)
            if resp.status_code != 200:
                return None
            return self._parse_html_ssr(resp.text)
        except Exception as e:
            logger.debug("curl_cffi ZAP item erro (%s): %s", self.url, e)
            return None

    async def extrair(self) -> DadosImovel:
        """
        Acessa a URL e extrai os dados (modo primário: curl_cffi; fallback: Playwright).

        Returns:
            DadosImovel com os dados extraídos.
        """
        if not self.proxy:
            dados_curl = await asyncio.to_thread(self._extrair_curl_sync)
            if dados_curl is not None:
                logger.info("Dados ZAP extraídos via curl_cffi")
                return dados_curl
            logger.debug("curl_cffi falhou para %s; caindo para Playwright.", self.url)

        await self._ensure_browser()
        for tentativa in range(1, self.MAX_RETRIES + 1):
            page = await self._context.new_page()
            try:
                await page.add_init_script(ANTI_DETECT_JS)
                logger.info("Tentativa %d/%d — %s", tentativa, self.MAX_RETRIES, self.url)
                # Mesmo motivo da listagem: networkidle nunca assenta no ZAP.
                try:
                    await page.goto(self.url, wait_until="domcontentloaded", timeout=45000)
                except Exception as e:
                    logger.warning("goto lento na página do imóvel (%s); tentando extrair assim mesmo", str(e)[:80])
                # Garante que o bloco principal do anúncio já está no DOM antes
                # de disparar as ~15 extrações em paralelo (cada uma com timeout
                # de 3s, o que somava falhas em cascata quando a página atrasava).
                try:
                    await page.wait_for_selector(
                        "h1.text-neutral-130, h2.text-neutral-130, "
                        "[data-testid='description-content'], "
                        "[data-testid='location-address']",
                        timeout=15000,
                    )
                except Exception:
                    logger.debug("Seletores principais não apareceram em 15s: %s", self.url)
                dados = await self._extrair_dados_da_pagina(page)
                logger.info("Dados extraídos com sucesso")
                return dados

            except Exception as e:
                logger.warning("Erro na tentativa %d: %s", tentativa, e)
                if tentativa < self.MAX_RETRIES:
                    await asyncio.sleep(self.RETRY_DELAY * tentativa)  # non-blocking sleep
                else:
                    logger.error("Todas as tentativas falharam para: %s", self.url)
                    return DadosImovel(url=self.url)

            finally:
                await page.close()

if __name__ == "__main__":
    async def main():
        urls = ['https://www.zapimoveis.com.br/imovel/venda-apartamento-3-quartos-com-elevador-campestre-santo-andre-sp-62m2-id-2818274726/?source=ranking%2Crp',
            'https://www.zapimoveis.com.br/imovel/venda-casa-de-condominio-2-quartos-com-piscina-alphaville-nova-esplanada-votorantim-sp-226m2-id-2866295152/?source=ranking%2Crp',
            'https://www.zapimoveis.com.br/imovel/venda-casa-3-quartos-com-jardim-butanta-zona-oeste-sao-paulo-sp-350m2-id-2763317088/?source=ranking%2Crp',
            'https://www.zapimoveis.com.br/imovel/venda-apartamento-2-quartos-com-piscina-bom-retiro-sao-paulo-65m2-id-2863929162/?source=ranking%2Crp',
            'https://www.zapimoveis.com.br/imovel/venda-casa-3-quartos-redencao-manaus-198m2-id-2750221407/?source=ranking%2Crp',
            'https://www.zapimoveis.com.br/imovel/venda-apartamento-2-quartos-com-espaco-gourmet-pinheiros-sao-paulo-95m2-id-2863933126/?source=ranking%2Crp',
            'https://www.zapimoveis.com.br/imovel/venda-apartamento-3-quartos-com-piscina-cidade-moncoes-sao-paulo-98m2-id-2857696093/?source=ranking%2Crp',
        ]

        # Cria um scraper por URL e roda todos em paralelo
        async def scrape(url: str) -> DadosImovel:
            async with ZapScraperDadosImovelAsync(url, headless=True) as scraper:
                return await scraper.extrair()

        resultados = await asyncio.gather(*[scrape(url) for url in urls])

        import json
        for dados in resultados:
            print(json.dumps(dados.to_dict(), indent=4, ensure_ascii=False))

    asyncio.run(main())