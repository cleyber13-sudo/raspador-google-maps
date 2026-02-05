import time
import random
import pandas as pd
from urllib.parse import quote
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

# --- CONFIGURAÇÃO DE SELETORES (POM LIGHT) ---
# Facilita a manutenção se o Google mudar as classes
class Selectors:
    FEED = "div[role='feed']"
    ARTICLE = "div[role='article']"
    TITLE_ATTR = "aria-label"
    # Seletores de texto dentro do article
    PHONE_FORMAT_CHARS = ["(", ")", "-"] 

# --- CONFIGURAÇÕES DO ALVO ---
TARGET_NICHO = "Clinica Odontologica" 
TARGET_CIDADE = "São Paulo"
TARGET_ESTADO = "SP"
NOME_ARQUIVO_SAIDA = f"Leads_{TARGET_NICHO.replace(' ', '_')}_{TARGET_CIDADE}.xlsx"

class GoogleMapsScraper:
    def __init__(self, nicho="Clinica Odontologica", cidade="São Paulo", headless=False):
        self.nicho = nicho
        self.cidade = cidade
        self.headless = headless
        self.driver = self._get_driver()
        self.wait = WebDriverWait(self.driver, 15)

    def _get_driver(self):
        # ... (código existente)
        chrome_options = Options()
        if self.headless:
            chrome_options.add_argument("--headless")
        chrome_options.add_argument("--lang=pt-BR")
        chrome_options.add_argument("--window-size=1366,768")
        chrome_options.add_argument("--disable-notifications")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        service = Service(ChromeDriverManager().install())
        return webdriver.Chrome(service=service, options=chrome_options)

    def human_delay(self, min_sec=2, max_sec=5):
        """Atraso aleatório para simular comportamento humano."""
        time.sleep(random.uniform(min_sec, max_sec))

    def scroll_feed(self, times=5, delay=2):
        """Rola o feed lateral com vezes e delay controlados."""
        try:
            print(f"Rolando feed {times} vezes com delay de {delay}s...")
            feed = self.wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, Selectors.FEED)))
            
            for _ in range(times):
                feed.send_keys(Keys.PAGE_DOWN)
                time.sleep(delay) # Usamos o delay solicitado pelo usuário
        except Exception as e:
            print(f"Aviso na rolagem: {e}")

    def extract_leads(self):
        # ... (código interno de extração mantido)
        leads = []
        cards = self.driver.find_elements(By.CSS_SELECTOR, Selectors.ARTICLE)
        print(f"Encontrados {len(cards)} possíveis leads. Iniciando extração...")

        for card in cards:
            try:
                nome = card.get_attribute(Selectors.TITLE_ATTR)
                if not nome: continue
                
                raw_text = card.text.split('\n')
                telefone = "Não identificado"
                
                import re
                for line in raw_text:
                    # Busca padrão de telefone: (XX) XXXX-XXXX ou (XX) XXXXX-XXXX
                    match = re.search(r'\(\d{2}\)\s?\d{4,5}-\d{4}', line)
                    if match:
                        telefone = match.group()
                        break
                
                leads.append({
                    "Empresa": nome,
                    "Telefone": telefone,
                    "Cidade": self.cidade,
                    "Nicho": self.nicho,
                    "Info": " | ".join(raw_text[:5])
                })
            except Exception:
                continue
        return leads

    def run(self, query, scroll_times=5, scroll_delay=2):
        url = f"https://www.google.com.br/maps/search/{quote(query)}"
        print(f"Acessando: {url}")
        
        try:
            self.driver.get(url)
            self.human_delay(5, 7)
            
            self.scroll_feed(scroll_times, scroll_delay) 
            leads = self.extract_leads()
            
            # Removido save_data automático para focar no retorno da API
            return leads
                
        finally:
            print("Encerrando driver...")
            self.driver.quit()

if __name__ == "__main__":
    search_query = f"{TARGET_NICHO} em {TARGET_CIDADE} {TARGET_ESTADO}"
    bot = GoogleMapsScraper(nicho=TARGET_NICHO, cidade=TARGET_CIDADE, headless=False)
    results = bot.run(search_query)
