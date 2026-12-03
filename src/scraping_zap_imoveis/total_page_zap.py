import random
from playwright.async_api import async_playwright
from playwright_stealth import Stealth
import logging
import warnings
import asyncio
import re
import math

warnings.filterwarnings("ignore")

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

class TotalPageZap:
    MAX_RETRIES = 2

    def __init__(self, headless=True):
        self.headless = headless
        self._user_agent = random.choice(USER_AGENTS)

    async def get_total_pages(self, url: str, imoveis_por_pagina: int = 30) -> int:
        total = await asyncio.to_thread(self._get_total_pages_curl_sync, url, imoveis_por_pagina)
        if total is not None:
            logger.info("Total de páginas ZAP obtido via curl_cffi: %s", total)
            return total
        logger.warning("curl_cffi falhou no cálculo de páginas do ZAP. Caindo para Playwright.")
        return await self._get_total_pages_playwright(url, imoveis_por_pagina=imoveis_por_pagina)

    def _get_total_pages_curl_sync(self, url: str, imoveis_por_pagina: int = 30):
        try:
            from bs4 import BeautifulSoup
            from curl_cffi import requests as cr
        except ImportError:
            return None

        for tentativa in range(1, self.MAX_RETRIES + 1):
            try:
                resp = cr.get(url, impersonate="chrome", timeout=25)
                if resp.status_code != 200:
                    logger.warning("curl_cffi ZAP total_pages status %s (tentativa %s)", resp.status_code, tentativa)
                    continue
                html = resp.text
                if any(m in html[:4000] for m in ("Attention Required", "Just a moment")):
                    logger.warning("curl_cffi ZAP bloqueado por Cloudflare (tentativa %s)", tentativa)
                    continue
                soup = BeautifulSoup(html, "html.parser")
                el = soup.select_one('[data-cy="rp-searchTitle-txt"]')
                if el:
                    texto_limpo = el.get_text(" ", strip=True).replace(".", "").replace(",", "")
                    numeros = re.findall(r"\d+", texto_limpo)
                    if numeros:
                        total_imoveis = int(numeros[0])
                        total_paginas = math.ceil(total_imoveis / imoveis_por_pagina)
                        logger.info("Detectado (curl_cffi): %d imóveis -> %d páginas.", total_imoveis, total_paginas)
                        return min(max(total_paginas, 1), 100)
            except Exception as e:
                logger.warning("curl_cffi ZAP total_pages erro (tentativa %s): %s", tentativa, e)
        return None

    async def _get_total_pages_playwright(self, url: str, imoveis_por_pagina: int = 30) -> int:
        async with Stealth().use_async(async_playwright()) as p:
            browser = await p.chromium.launch(
                headless=self.headless,
                args=['--disable-blink-features=AutomationControlled']
            )
            viewport_w = random.randint(1850, 1980)
            viewport_h = random.randint(1020, 1120)
            context = await browser.new_context(
                viewport={"width": viewport_w, "height": viewport_h},
                user_agent=self._user_agent,
                locale="pt-BR",
                timezone_id="America/Sao_Paulo",
                device_scale_factor=random.choice([1, 1.25, 1.5, 2]),
                has_touch=False,
            )
            page = await context.new_page()
            await page.add_init_script(ANTI_DETECT_JS)
    
            try:
                logger.info(f"Acessando Zap para calcular páginas: {url[:50]}...")
                
                # O conteúdo é SSR; o wait_for em rp-searchTitle-txt abaixo é
                # quem garante que o contador renderizou. 'networkidle' ficava
                # pendurado nas requisições de ads/analytics e estourava 60s,
                # derrubando este passo no fallback de 50 páginas.
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                except Exception as e:
                    logger.warning("goto lento no cálculo de páginas (%s); seguindo para o contador", str(e)[:80])

                # Seletor baseado no data-cy (mais estável no Zap)
                locator_total = page.locator('[data-cy="rp-searchTitle-txt"]')
                
                # Espera o texto aparecer
                await locator_total.wait_for(state="visible", timeout=20000)
                
                texto_total = await locator_total.inner_text()
                
                # Limpeza: remove pontos e vírgulas para não quebrar o Regex
                # Ex: "1.288 Imóveis..." -> "1288 Imóveis..."
                texto_limpo = texto_total.replace('.', '').replace(',', '')
                numeros = re.findall(r'\d+', texto_limpo)
                
                if numeros:
                    total_imoveis = int(numeros[0])
                    
                    # O Zap costuma carregar 24 por padrão, mas pode variar
                    total_paginas = math.ceil(total_imoveis / imoveis_por_pagina)
                    
                    logger.info(f"Detectado: {total_imoveis} imóveis -> {total_paginas} páginas.")
                    
                    # O Zap tem um hard limit de 100 páginas na interface web
                    return min(total_paginas, 100)
                
                logger.warning("Nenhum número encontrado no título. Retornando padrão 1.")
                return 50

            except Exception as e:
                logger.error(f"Erro ao capturar total de páginas: {e}")
                return 50
            finally:
                await browser.close()

# --- EXEMPLO DE USO ---
if __name__ == "__main__":
    # Sua URL de Joinville com filtros de área
    URL_TESTE = "https://www.zapimoveis.com.br/aluguel/imoveis/sc+joinville/?onde=%2CSanta+Catarina%2CJoinville%2C%2C%2C%2C%2Ccity%2CBR%3ESanta+Catarina%3ENULL%3EJoinville%2C-26.304376%2C-48.846374%2C&areaMaxima=100&areaMinima=10"
    
    scraper_total = TotalPageZap(headless=True)
    total = asyncio.run(scraper_total.get_total_pages(URL_TESTE))
    
    print(f"\n>>> Total de páginas para processar: {total}")