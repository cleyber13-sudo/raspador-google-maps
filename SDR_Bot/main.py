import time
import random
import re
import functools
from urllib.parse import quote
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

print = functools.partial(print, flush=True)


class GoogleMapsScraper:
    def __init__(self, nicho="", cidade="", estado="", headless=True):
        self.nicho = nicho
        self.cidade = cidade
        self.estado = estado
        self.headless = headless
        self.driver = self._get_driver()
        self.wait = WebDriverWait(self.driver, 10)
        self.processed_ids = set()

    def _get_driver(self):
        chrome_options = Options()
        if self.headless:
            chrome_options.add_argument("--headless")
        chrome_options.add_argument("--lang=pt-BR")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.page_load_strategy = 'eager'  # Não esperar recursos secundários
        chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=chrome_options)
        driver.set_page_load_timeout(30)
        driver.set_script_timeout(15)
        return driver

    def scroll_feed(self, times=3, delay=2, progress_callback=None):
        try:
            feed_selector = "div[role='feed']"
            self.wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, feed_selector)))
            for i in range(times):
                self.driver.execute_script(f'document.querySelector("{feed_selector}").scrollTop += 2000')
                if progress_callback:
                    progress_callback(i + 1, times)
                time.sleep(delay)
        except Exception as e:
            print(f"Aviso no scroll: {e}")

    def extract_leads(self, progress_callback=None, modo_rapido=True):
        leads = []
        article_selector = "div[role='article']"
        cards = self.driver.find_elements(By.CSS_SELECTOR, article_selector)
        total = len(cards)

        phone_regex = r'(?:\(?\d{2}\)?\s?)?9?\d{4}[-\s]?\d{4}'

        for idx, card in enumerate(cards):
            try:
                # Gerar ID para evitar re-processar o mesmo elemento
                card_id = card.get_attribute("aria-label") or card.text[:50]
                if card_id in self.processed_ids:
                    continue

                if progress_callback:
                    progress_callback(idx + 1, total)

                nome = card.get_attribute("aria-label")
                if not nome or len(nome) < 3:
                    try:
                        title_elem = card.find_element(By.CSS_SELECTOR, "div.qBF1Pd")
                        nome = title_elem.text
                    except Exception as e:
                        print(f"  [AVISO] Não foi possível extrair nome do card {idx}: {e}")

                if not nome:
                    continue

                text_lines = card.text.split('\n')
                telefone = "Não identificado"
                nota_google = "Não identificado"
                avaliacoes_google = "Não identificado"
                categoria_google = "Não identificado"

                for num, line in enumerate(text_lines):
                    # Telefone regex filter
                    match = re.search(phone_regex, line)
                    if match and telefone == "Não identificado":
                        if len(re.sub(r'\D', '', match.group())) >= 8:
                            telefone = match.group()
                            
                    # Rating, reviews and category parsing: "4.8 (120) · Clínica"
                    rating_match = re.search(r'(\d[\.,]\d)\s*\(([\d\.kK]+)\)', line)
                    if rating_match and nota_google == "Não identificado":
                        nota_google = rating_match.group(1)
                        avaliacoes_google = rating_match.group(2)
                        if '·' in line:
                            parts = line.split('·')
                            if len(parts) > 1:
                                categoria_google = parts[1].strip()
                        elif num + 1 < len(text_lines):
                            next_line = text_lines[num+1]
                            if len(next_line) > 3 and not re.search(phone_regex, next_line):
                                categoria_google = next_line.strip()

                # Otimização: A verificação N+1 no Supabase foi removida.
                # A deduplicação agora ocorre apenas em memória durante a raspagem,
                # economizando até N chamadas sadias por Scroll.

                website = "Não identificado"
                instagram = "Não identificado"

                # Tentar achar links SEM clicar (muito mais rápido)
                try:
                    links = card.find_elements(By.TAG_NAME, "a")
                    for l in links:
                        href = l.get_attribute("href")
                        if not href:
                            continue
                        href_l = href.lower()
                        if "instagram.com" in href_l:
                            instagram = href.split('?')[0]
                        elif any(x in href_l for x in ["facebook.com", "google.com"]):
                            continue
                        else:
                            website = href
                except Exception as e:
                    print(f"  [AVISO] Erro ao extrair links do card {nome}: {e}")

                # Se NÃO for modo rápido e ainda não achamos links, aí sim clica
                if not modo_rapido and (website == "Não identificado" or instagram == "Não identificado"):
                    try:
                        self.driver.execute_script("arguments[0].click();", card)
                        time.sleep(2.5) # Tempo ligeiramente maior para o painel lateral abrir
                        details = self.driver.find_elements(By.CSS_SELECTOR, "div[role='main']")
                        for panel in details:
                            if not panel.is_displayed():
                                continue
                            
                            # A prova real de que este é o painel de detalhes da empresa (e não a lista pai)
                            # é que ele possui uma tag <h1> com o nome do local.
                            h1_tags = panel.find_elements(By.TAG_NAME, "h1")
                            if not h1_tags:
                                continue
                                
                            titulo_painel = h1_tags[0].text.lower()
                            
                            # Validar se o título do painel tem alguma relação com o nome clicado
                            # (Usamos split para garantir que funciona mesmo com acentos conflitantes)
                            primeiro_nome = nome.lower().split()[0]
                            if primeiro_nome in titulo_painel or titulo_painel in nome.lower():
                                links = panel.find_elements(By.TAG_NAME, "a")
                                for l in links:
                                    try:
                                        href = l.get_attribute("href")
                                        if not href:
                                            continue
                                        href_l = href.lower()
                                        if "instagram.com" in href_l and instagram == "Não identificado":
                                            instagram = href.split('?')[0]
                                        elif "authority" in (l.get_attribute("data-item-id") or "") or "external_url" in href_l:
                                            if "google.com" not in href_l and "facebook.com" not in href_l and website == "Não identificado":
                                                website = href
                                    except:
                                        continue
                                break
                    except Exception as e:
                        print(f"  [AVISO] Erro ao clicar no card lateral: {e}")

                # Chaves padronizadas em minúsculo
                leads.append({
                    "empresa": nome,
                    "telefone": telefone,
                    "nota_google": nota_google,
                    "avaliacoes_google": avaliacoes_google,
                    "categoria_google": categoria_google,
                    "cidade": self.cidade.title(),
                    "estado": self.estado.upper(),
                    "nicho": self.nicho.title(),
                    "website": website,
                    "instagram": instagram,
                    "reviews": text_lines[:5]
                })
                self.processed_ids.add(card_id)
                print(f"  [OK] {nome}")

            except Exception as e:
                print(f"  [AVISO] Erro ao processar card {idx}: {e}")

        return leads

    def run(self, query, scroll_times=3, scroll_delay=2, max_leads=0, modo_rapido=True, progress_callback=None, extraction_callback=None):
        all_leads = {}
        try:
            self.driver.get(f"https://www.google.com.br/maps/search/{quote(query)}")
            time.sleep(5)

            # Seletores para a área de feed rolável
            feed_selectors = ["div[role='feed']", "div.m6QErb.DxyBCb.kA9KIf.dS8LSu", "div.m6QErb.Wyo4Qe.kvVfLd.msS5D"]
            scrollable_element = None

            for selector in feed_selectors:
                try:
                    el = self.driver.find_element(By.CSS_SELECTOR, selector)
                    if el.is_displayed():
                        scrollable_element = el
                        break
                except Exception:
                    continue

            for i in range(scroll_times):
                if progress_callback:
                    progress_callback(i + 1, scroll_times)

                if scrollable_element:
                    self.driver.execute_script("arguments[0].scrollTop += 2000", scrollable_element)
                else:
                    self.driver.find_element(By.TAG_NAME, "body").send_keys(Keys.PAGE_DOWN)

                time.sleep(scroll_delay)

                # Extrair a cada 3 scrolls para reduzir overhead
                if (i + 1) % 3 == 0 or (i + 1) == scroll_times:
                    print(f"Lote de scroll {i + 1}: Extraindo visíveis...")
                    current_batch = self.extract_leads(modo_rapido=modo_rapido)
                    for lead in current_batch:
                        tel_key = re.sub(r'\D', '', str(lead.get("telefone")))
                        key = tel_key if (tel_key and len(tel_key) > 5) else lead.get("empresa")

                        if key not in all_leads:
                            all_leads[key] = lead
                            if extraction_callback:
                                extraction_callback(len(all_leads), scroll_times * 4)

                # Parar se atingiu o volume desejado
                if max_leads > 0 and len(all_leads) >= max_leads:
                    print(f"Volume desejado atingido ({len(all_leads)}/{max_leads} leads).")
                    break

                # Se encontrar o final da lista
                if "Você chegou ao fim da lista" in self.driver.page_source:
                    print("Fim da lista alcançado.")
                    break

            return list(all_leads.values())
        finally:
            self.driver.quit()


if __name__ == "__main__":
    bot = GoogleMapsScraper(nicho="Teste", cidade="Fortaleza", headless=False)
    res = bot.run("Clínicas em Fortaleza", scroll_times=1)
    print(res)
