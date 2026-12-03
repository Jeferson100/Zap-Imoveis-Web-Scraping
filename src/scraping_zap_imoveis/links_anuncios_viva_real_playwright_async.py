import asyncio
import logging
import random
import re
import warnings
from typing import Optional
from playwright.async_api import async_playwright
from playwright_stealth import Stealth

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


class VivaRealScraperLinksAsync:

    def __init__(self, headless: bool = True, proxy: Optional[dict] = None):
        self.headless = headless
        self.proxy = proxy
        self._playwright = None
        self._browser = None
        self._context = None
        self._pw_cm = None
        self._user_agent = random.choice(USER_AGENTS)

    async def __aenter__(self):
        # Browser só é iniciado sob demanda (_ensure_browser) se o curl_cffi falhar.
        self._playwright = None
        self._browser = None
        self._context = None
        self._pw_cm = None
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

    def _get_links_curl_sync(self, url: str) -> list[str]:
        try:
            from bs4 import BeautifulSoup
            from curl_cffi import requests as cr
        except ImportError:
            return []

        try:
            resp = cr.get(url, impersonate="chrome", timeout=25)
            if resp.status_code != 200:
                logger.warning("curl_cffi VivaReal links status %s para %s", resp.status_code, url)
                return []
            html = resp.text
            if any(m in html[:4000] for m in ("Attention Required", "Just a moment")):
                logger.warning("curl_cffi VivaReal links bloqueado por Cloudflare para %s", url)
                return []

            links = set()
            soup = BeautifulSoup(html, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a["href"]
                if "/imovel/" in href:
                    if href.startswith("/"):
                        href = "https://www.vivareal.com.br" + href
                    links.add(href.split("?")[0])

            unesc = html.replace(r'\"', '"')
            for m in re.findall(r'((?:https://www\.vivareal\.com\.br)?/imovel/[a-z0-9-]+-id-\d+/?)', unesc, re.I):
                full = m if m.startswith("http") else "https://www.vivareal.com.br" + m
                links.add(full)

            return sorted(links)
        except Exception as e:
            logger.warning("curl_cffi VivaReal links erro para %s: %s", url, e)
            return []

    async def get_links(self, url: str, retries=3) -> list[str]:
        if not self.proxy:
            links_curl = await asyncio.to_thread(self._get_links_curl_sync, url)
            if links_curl:
                logger.info("Links VivaReal obtidos via curl_cffi (%d) para %s", len(links_curl), url)
                return links_curl
            logger.warning("curl_cffi sem links para %s. Caindo para Playwright.", url)

        await self._ensure_browser()
        for i in range(retries):
            page = await self._context.new_page()
            try:
                await page.add_init_script(ANTI_DETECT_JS)
                await self._navegar(page, url)
                await self._rolar(page)
                seletores = ['li[data-cy="rp-property-cd"] a[href*="/imovel/"]', 'a[href*="/imovel/"]']
                links = []
                for seletor in seletores:
                    try:
                        await page.wait_for_selector(seletor, timeout=15000)
                        links = await page.locator(seletor).evaluate_all("nodes => nodes.map(n => n.href)")
                        if links:
                            break
                    except Exception:
                        continue
                if links:
                    logger.info("Links encontrados para a URL %s", url)
                    return list(set(links))
                logger.warning(f"Tentativa {i+1}: Nenhum link encontrado na {url}")
            except Exception as e:
                logger.error(f"Tentativa {i+1} falhou para {url}: {e}")
            finally:
                await page.close()
            if i + 1 < retries:
                await asyncio.sleep(random.uniform(3, 6))
        return []

    async def _navegar(self, page, url: str) -> None:
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        except Exception as e:
            logger.warning("goto lento em %s (%s); tentando ler o DOM mesmo assim", url, str(e)[:80])

    async def _rolar(self, page) -> None:
        await asyncio.sleep(random.uniform(1, 2))
        try:
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight / 3)")
            await asyncio.sleep(random.uniform(0.5, 1.5))
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight * 2 / 3)")
            await asyncio.sleep(random.uniform(0.5, 1.5))
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        except Exception as e:
            logger.debug("Scroll falhou (página ainda carregando?): %s", e)


if __name__ == "__main__":
    async def main():
        link = "https://www.vivareal.com.br/venda/santa-catarina/joinville/?onde=%2CSanta+Catarina%2CJoinville%2C%2C%2C%2C%2Ccity%2CBR%3ESanta+Catarina%3ENULL%3EJoinville%2C-26.304376%2C-48.846374%2C&pagina=1"
        async with VivaRealScraperLinksAsync(headless=True) as scanner:
            links = await scanner.get_links(link)
            print(f"Total de links: {len(links)}")
            if links:
                print(f"Primeiro link: {links[0]}")

    asyncio.run(main())
