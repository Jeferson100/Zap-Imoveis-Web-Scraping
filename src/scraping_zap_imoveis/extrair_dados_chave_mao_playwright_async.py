import asyncio
import json
import re
import logging
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright, BrowserContext, Page
from playwright_stealth import Stealth
from dataclasses import dataclass, field
from typing import Optional, List

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


@dataclass
class DadosImovel:
    """Estrutura de dados de um imóvel."""
    url: str
    titulo: Optional[str] = None
    metragem: Optional[str] = None
    metragem_total: Optional[str] = None
    metragem_util: Optional[str] = None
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


class ChavesNaMaoScraperAsync:
    MAX_RETRIES = 3
    RETRY_DELAY = 2  # segundos

    def __init__(self, headless: bool = True):
        self.headless = headless
        self._playwright = None
        self._browser = None
        self._pw_cm = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None

    async def __aenter__(self):
        try:
            self._pw_cm = Stealth().use_async(async_playwright())
            self._playwright = await self._pw_cm.__aenter__()
            self._browser = await self._playwright.chromium.launch(headless=self.headless)
            self._context = await self._browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                )
            )
            return self
        except Exception as e:
            logger.error("Erro ao inicializar navegador: %s", e)
            await self.__aexit__(type(e), e, e.__traceback__)
            raise

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._context:
            try:
                await asyncio.wait_for(self._context.close(), timeout=10)
            except Exception:
                pass
            self._context = None
        if self._browser:
            try:
                await asyncio.wait_for(self._browser.close(), timeout=10)
            except Exception:
                pass
            self._browser = None
        if self._pw_cm:
            try:
                await asyncio.wait_for(self._pw_cm.__aexit__(exc_type, exc_val, exc_tb), timeout=10)
            except Exception:
                pass
            self._pw_cm = None
            self._playwright = None
        elif self._playwright:
            try:
                await asyncio.wait_for(self._playwright.stop(), timeout=10)
            except Exception:
                pass
            self._playwright = None

    async def _get_text(self, seletor: str, timeout: int = 3000) -> str | None:
        try:
            element = self._page.locator(seletor).first
            text = await element.inner_text(timeout=timeout)
            return text.strip()
        except Exception:
            return None

    async def _get_attr(self, seletor: str, atributo: str, timeout: int = 3000) -> str | None:
        try:
            return await self._page.locator(seletor).first.get_attribute(atributo, timeout=timeout)
        except Exception:
            return None

    def _limpar_valor(self, valor: str | None) -> str:
        if not valor or any(x in str(valor) for x in ["-", "—", "Consulte", "$undefined"]):
            return "0"
        return "".join(filter(str.isdigit, str(valor))) or "0"

    def _normalizar_valor_monetario(self, valor: str | None) -> str | None:
        if valor is None:
            return None
        v = str(valor).strip()
        if not v or any(x in v for x in ["$undefined", "Consulte"]):
            return None
        v = re.sub(r"[^\d.,]", "", v)
        if not v:
            return None
        if "," in v and "." in v:
            v = v.replace(".", "").replace(",", ".")
        elif "," in v:
            v = v.replace(",", ".")
        elif "." in v:
            partes = v.split(".")
            if len(partes[-1]) == 3 and len(partes) > 1:
                v = v.replace(".", "")
        try:
            return str(int(float(v)))
        except Exception:
            return re.sub(r"[^0-9]", "", v) or None

    async def _extrair_valor_imovel(self) -> str | None:
        """Mantido para compatibilidade com testes unitários e fallbacks."""
        try:
            scripts = await self._page.locator('script[type="application/ld+json"]').all_inner_texts()
            for script in scripts:
                if not script:
                    continue
                match = re.search(r'"price"\s*:\s*"?([\d.,]+)"?', script, re.I)
                if match:
                    return self._normalizar_valor_monetario(match.group(1))
                match = re.search(r'"rawPrice"\s*:\s*"?([\d.,]+)"?', script, re.I)
                if match:
                    return self._normalizar_valor_monetario(match.group(1))
                match = re.search(r'"price"\s*:\s*"([^"]+)"', script, re.I)
                if match:
                    return self._normalizar_valor_monetario(match.group(1))
        except Exception:
            pass

        try:
            body_text = await self._page.locator('body').inner_text()
            padroes = [
                r'(?i)(?:preço|valor do imóvel|valor)\s*[:\-]?\s*R\$\s*([\d\.\,]+)',
                r'(?i)aluguel\s*[:\-]?\s*R\$\s*([\d\.\,]+)\s*(?:/mês)?',
                r'(?i)aluguel\s*\+\s*condomínio\s*R\$\s*([\d\.\,]+)',
            ]
            for padrao in padroes:
                match = re.search(padrao, body_text)
                if match:
                    return self._normalizar_valor_monetario(match.group(1))
        except Exception:
            pass

        valor_raw = await self._get_text('span.style_clamp__m7txb')
        if valor_raw:
            return self._normalizar_valor_monetario(valor_raw)

        return None

    @staticmethod
    def _tipo_do_slug(url: str) -> Optional[str]:
        """Tipo pelo slug da URL (.../terreno-a-venda-...-sc-... → 'Terreno')."""
        try:
            m = re.search(r"/imovel/([a-z-]+?)-a-venda-", url or "", re.I)
            if not m:
                return None
            s = " ".join(w.capitalize() for w in m.group(1).split("-"))
            return s if 2 < len(s) < 40 else None
        except Exception:
            return None

    def _extrair_tipo_imovel_html(self, unesc: str, url: str, item_ld: dict) -> Optional[str]:
        """Tipo do anúncio em cascata: slug da URL > ld+json @type > realtyType (RSC)."""
        slug = self._tipo_do_slug(url)
        if slug:
            return slug

        t = item_ld.get("@type") if isinstance(item_ld, dict) else None
        if t and t != "Accommodation":
            if re.search(r"SingleFamilyResidence|^House$", t, re.I):
                return "Casa"
            if re.search(r"Apartment", t, re.I):
                return "Apartamento"
            if re.search(r"Land", t, re.I):
                return "Terreno"
            return t

        def valido(s):
            return (
                s is not None
                and 2 < len(s) < 60
                and not s.startswith("$")
                and s.strip().lower() not in ("residencial", "comercial")
            )

        m_id = re.search(r"/id-(\d+)", url or "", re.I)
        page_id = m_id.group(1) if m_id else None

        if page_id:
            m = re.search(
                r'"id"\s*:\s*' + page_id + r'([\s\S]{0,3000}?)'
                r'("realtyType"\s*:\s*"([^"]+)"|"realtyType"\s*:\s*\{[^}]*"name"\s*:\s*"([^"]+)")',
                unesc,
            )
            nome = (m.group(3) or m.group(4)) if m else None
            if valido(nome):
                return nome

        m2 = re.search(r'"realtyType"\s*:\s*\{\s*"name"\s*:\s*"([^"]+)"', unesc)
        if m2 and valido(m2.group(1)):
            return m2.group(1)
        m2 = re.search(r'"realtyType"\s*:\s*"([^"]+)"', unesc)
        if m2 and valido(m2.group(1)):
            return m2.group(1)

        return None

    def parse_html(self, html: str, url: str) -> DadosImovel:
        """Extrai todos os campos diretamente do HTML SSR (ld+json + RSC + DOM)."""
        soup = BeautifulSoup(html, "html.parser")
        unesc = html.replace(r'\"', '"')

        # 1) application/ld+json -> RealEstateListing
        listing: dict = {}
        about: dict = {}
        offers: dict = {}
        item: dict = {}
        for s in soup.find_all("script", type="application/ld+json"):
            txt = (s.string or s.get_text() or "").strip()
            if not txt:
                continue
            try:
                data = json.loads(txt)
            except Exception:
                continue
            nodes = (
                data.get("@graph", [data])
                if isinstance(data, dict)
                else (data if isinstance(data, list) else [])
            )
            for node in nodes:
                if isinstance(node, dict) and node.get("@type") == "RealEstateListing":
                    listing = node
                    about = node.get("about") or {}
                    offers = about.get("offers") or {}
                    item = offers.get("itemOffered") or {}
                    break
            if listing:
                break

        # 2) Titulo
        h1 = soup.find("h1")
        titulo = listing.get("name") or (h1.get_text(" ", strip=True) if h1 else None)

        # 3) Valor do imovel
        valor_imovel = self._normalizar_valor_monetario(offers.get("price"))
        if not valor_imovel:
            m = re.search(r'"rawPrice"\s*:\s*(\d+)', unesc)
            if m:
                valor_imovel = m.group(1)
        if not valor_imovel:
            body_text = soup.get_text(" ", strip=True)
            for padrao in (
                r'(?i)(?:preço|valor do imóvel|valor)\s*[:\-]?\s*R\$\s*([\d\.\,]+)',
                r'(?i)aluguel\s*[:\-]?\s*R\$\s*([\d\.\,]+)\s*(?:/mês)?',
            ):
                m = re.search(padrao, body_text)
                if m:
                    valor_imovel = self._normalizar_valor_monetario(m.group(1))
                    break

        # 4) Metragens (RSC desescapado + ld+json floorSize)
        total = util = None
        m_area = re.search(r'"area"\s*:\s*\{([^}]{0,200})\}', unesc)
        if m_area:
            blk = m_area.group(1)
            mt = re.search(r'"total"\s*:\s*"([^"]+)"', blk)
            mu = re.search(r'"useful"\s*:\s*"([^"]+)"', blk)
            if mt and mt.group(1) not in ("$undefined", "", "0"):
                total = mt.group(1)
            if mu and mu.group(1) not in ("$undefined", "", "0"):
                util = mu.group(1)
        if not util:
            fs = (item.get("floorSize") or {}).get("value")
            if fs and str(fs) != "0":
                util = str(fs)
        metragem_total = f"{total} m²" if total else None
        metragem_util = f"{util} m²" if util else None
        metragem = metragem_util or metragem_total

        # 5) Quartos, banheiros e vagas
        q_raw = item.get("numberOfBedrooms")
        if q_raw is None:
            q_raw = item.get("numberOfRooms")
        quartos = str(q_raw) if q_raw is not None else None

        b_raw = item.get("numberOfBathroomsTotal")
        banheiros = str(b_raw) if b_raw is not None else "0"

        vagas = None
        for sp in soup.find_all("span", class_=re.compile(r"featureText", re.I)):
            mv = re.search(r"(\d+)\s*(?:vagas?|garagen?s?)", sp.get_text(" ", strip=True), re.I)
            if mv:
                vagas = mv.group(1)
                break
        if not vagas:
            desc_short = about.get("description") or ""
            mv = re.search(r"(\d+)\s*(?:garagen?s?|vagas?)", desc_short, re.I)
            if mv:
                vagas = mv.group(1)

        # 6) Condominio e IPTU (bloco prices do RSC)
        condominio = "0"
        iptu = "0"
        m_prices = re.search(r'"prices"\s*:\s*\{([^}]{0,300}"condominiumFee"[^}]{0,300})\}', unesc)
        if m_prices:
            pblk = m_prices.group(1)
            mc = re.search(r'"condominiumFee"\s*:\s*"([^"]+)"', pblk)
            mi = re.search(r'"iptuValue"\s*:\s*"([^"]+)"', pblk)
            if mc:
                condominio = self._normalizar_valor_monetario(mc.group(1)) or "0"
            if mi:
                iptu = self._normalizar_valor_monetario(mi.group(1)) or "0"

        # 7) Endereco (mantém formato "..., Bairro, Cidade/UF" esperado pela limpeza)
        addr = item.get("address") or {}
        street = str(addr.get("streetAddress") or "").strip()
        locality = str(addr.get("addressLocality") or "").strip()
        region = str(addr.get("addressRegion") or "").strip()
        partes_end = []
        if street:
            partes_end.append(street)
        if locality and region:
            partes_end.append(f"{locality}/{region}")
        elif locality:
            partes_end.append(locality)
        elif region:
            partes_end.append(region)
        endereco = ", ".join(partes_end) or None

        # 8) Descricao e data de criacao
        p_desc = soup.find("p", attrs={"aria-label": re.compile(r"descri", re.I)})
        descricao = (p_desc.get_text(" ", strip=True) if p_desc else None) or listing.get("description")
        data_criacao = listing.get("datePosted")

        # 9) Caracteristicas privativa / comum (RSC desescapado)
        priv, comum = [], []
        m_priv = re.search(r'"privativeItems"\s*:\s*\[(.*?)\]', unesc, re.S)
        if m_priv:
            priv = [x.strip() for x in re.findall(r'"name"\s*:\s*"([^"]+)"', m_priv.group(1)) if x.strip()]
        m_com = re.search(r'"commonItems"\s*:\s*\[(.*?)\]', unesc, re.S)
        if m_com:
            comum = [x.strip() for x in re.findall(r'"name"\s*:\s*"([^"]+)"', m_com.group(1)) if x.strip()]

        # 10) Fotos (ld+json full-res 1200x800; fallback galeria no DOM)
        imgs = about.get("image") or []
        if isinstance(imgs, str):
            imgs = [imgs]
        fotos = [u for u in imgs if isinstance(u, str) and u.startswith("http")]
        if not fotos:
            gal = soup.find(id=re.compile(r"^gallery-"))
            if gal:
                fotos = [
                    u for u in (img.get("src") or img.get("data-src") for img in gal.find_all("img"))
                    if isinstance(u, str) and u.startswith("http")
                ]

        # 11) Link do mapa a partir das coordenadas do ld+json
        geo = item.get("geo") or {}
        lat, lng = geo.get("latitude"), geo.get("longitude")
        link_maps = (
            f"https://www.google.com/maps?q={lat},{lng}"
            if (lat is not None and lng is not None)
            else None
        )

        # 12) Tipo de imovel
        tipo_imovel = self._extrair_tipo_imovel_html(unesc, url, item)

        return DadosImovel(
            url=url,
            titulo=titulo,
            metragem=metragem,
            metragem_total=metragem_total,
            metragem_util=metragem_util,
            valor_imovel=valor_imovel,
            quartos=quartos,
            banheiros=banheiros,
            vagas=vagas,
            endereco=endereco,
            descricao=descricao,
            data_criacao=data_criacao,
            condominio=condominio,
            iptu=iptu,
            caracteristicas=[],
            caracteristicas_privativa=priv,
            caracteristicas_comum=comum,
            fotos=fotos,
            link_maps=link_maps,
            tipo_imovel=tipo_imovel,
        )

    async def extrair_chave_mao(self, url: str) -> dict:
        """Abre uma aba dedicada no contexto compartilhado, lê o HTML SSR e extrai os dados."""
        for tentativa in range(1, self.MAX_RETRIES + 1):
            page = await self._context.new_page()
            try:
                logger.info(f"Tentativa {tentativa}/{self.MAX_RETRIES} — {url}")
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                html = await page.content()
                dados = self.parse_html(html, url)
                logger.info("Dados extraídos com sucesso")
                return dados.to_dict()
            except Exception as e:
                logger.warning(f"Erro na tentativa {tentativa} ({url}): {e}")
                if tentativa < self.MAX_RETRIES:
                    await asyncio.sleep(self.RETRY_DELAY * tentativa)
                else:
                    logger.error(f"Falha total: {url}")
                    return DadosImovel(url=url).to_dict()
            finally:
                try:
                    await page.close()
                except Exception:
                    pass


if __name__ == "__main__":
    async def main():
        url = "https://www.chavesnamao.com.br/imovel/apartamento-a-venda-4-quartos-com-garagem-sc-joinville-anita-garibaldi-773m2-RS8331300/id-35482958/"
        async with ChavesNaMaoScraperAsync(headless=True) as scraper:
            dados = await scraper.extrair_chave_mao(url)
            print(dados)

    asyncio.run(main())
