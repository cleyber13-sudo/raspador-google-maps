import re
import time
import json
import os
import random
import functools
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

print = functools.partial(print, flush=True)

class SocialScraper:
    def __init__(self, headless=True, user=None, password=None):
        self.headless = headless
        self.user = user
        self.password = password
        self.driver = None
        self.is_logged_in = False

    def _get_driver(self):
        chrome_options = Options()
        if self.headless:
            # Observação: Instagram às vezes bloqueia headless puro. 
            # Usaremos alguns argumentos para tentar contornar.
            chrome_options.add_argument("--headless=new")
        chrome_options.add_argument("--lang=pt-BR")
        chrome_options.add_argument("--window-size=1366,768")
        chrome_options.add_argument("--disable-notifications")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        
        chrome_options.page_load_strategy = 'eager'
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=chrome_options)
        driver.set_page_load_timeout(30)
        driver.set_script_timeout(15)
        return driver

    def extract_instagram_data(self, url):
        """Visita um perfil do Instagram e extrai dados da bio, focando no WhatsApp."""
        if not url or "instagram.com" not in url:
            return None

        print(f"Iniciando raspagem do Instagram: {url}")
        if not self.driver:
            self.driver = self._get_driver()
            # Tentar login se as credenciais foram fornecidas
            if self.user and self.password and not self.is_logged_in:
                self.login()

        try:
            self.driver.get(url)
            wait = WebDriverWait(self.driver, 10)
            
            # Tentar fechar o modal de login (Login Wall) que bloqueia a bio
            self._handle_login_wall()
            
            # Tentar expandir múltiplos links se houver
            self._expand_multiple_links()
            
            # Tentar encontrar a bio e links de forma exaustiva
            bio_text = ""
            try:
                # Espera reduzida
                wait.until(EC.presence_of_element_located((By.TAG_NAME, "header")))
                self.driver.execute_script("window.scrollBy(0, 200);")
                time.sleep(0.5)
                
                header = self.driver.find_element(By.TAG_NAME, "header")
                bio_text = header.text
                
                # Coletar texto de todos os spans e divs dentro do cabeçalho para não perder nada
                elements = header.find_elements(By.CSS_SELECTOR, "span, div, a")
                for el in elements:
                    txt = el.text.strip()
                    if txt and txt not in bio_text:
                        bio_text += "\n" + txt
            except Exception as e:
                print(f"Erro ao localizar bio via seletores: {e}")
                bio_text = self.driver.find_element(By.TAG_NAME, "body").text

            # 1. Procurar por links de contato (WhatsApp direto ou agregadores)
            whatsapp_num = None
            try:
                # Buscar todos os links da página (incluindo os do modal se estiver aberto)
                # O Instagram usa redes de redirecionamento, então precisamos ser exaustivos
                all_links = self.driver.find_elements(By.TAG_NAME, "a")
                print(f"Total de links encontrados na página: {len(all_links)}")
                
                for link in all_links:
                    try:
                        href = link.get_attribute("href")
                        if not href: continue
                        
                        # WhatsApp Direto ou Encodado em Redirect
                        if any(x in href for x in ["wa.me", "whatsapp.com"]):
                            print(f"Link de WhatsApp detectado: {href}")
                            # 1. Tentar capturar número direto
                            num_match = re.search(r'(?:wa\.me|phone|send\?phone)(?:%2F|/|%3D|=|/|@2F|/|)(?:55)?(\d{10,13})', href)
                            if num_match:
                                whatsapp_num = num_match.group(1)
                                print(f"Sucesso: WhatsApp extraído do link: {whatsapp_num}")
                                break
                            # 2. Se for link de mensagem (token), logar para análise
                            elif "/message/" in href or "wa.me/m/" in href:
                                print(f"Aviso: Link de WhatsApp usa token/mensagem: {href}")
                        
                        # Agregadores conhecidos
                        elif any(x in href for x in ["lnk.bio", "linktr.ee", "canva.site", "bit.ly", "heylink.me"]):
                            print(f"Agregador detectado: {href}")
                            num_match = re.search(r'(?:wa|whatsapp)/(\d{10,13})', href)
                            if num_match:
                                whatsapp_num = num_match.group(1)
                                break
                    except Exception as e:
                        print(f"  [AVISO] Erro ao processar link: {e}")
                        continue
                    
                if not whatsapp_num:
                    print("Debug: Nenhum WhatsApp encontrado nos links principais. Links encontrados:")
                    for i, l in enumerate(all_links[:15]): # Logar os primeiros 15 para não lotar o log
                        try: print(f"Link {i}: {l.get_attribute('href')} | texto: {l.text}")
                        except: pass
            except Exception as e:
                print(f"Erro ao buscar links de contato: {e}")

            # 2. Busca exaustiva em diálogos (modais)
            if not whatsapp_num:
                try:
                    dialogs = self.driver.find_elements(By.XPATH, "//div[@role='dialog'] | //div[@role='presentation']")
                    if dialogs:
                        print(f"Buscando em {len(dialogs)} modais abertos...")
                        # Tirar print para ver o que tem no modal
                        self.driver.save_screenshot("instagram_modal_links.png")
                        
                        for dialog in dialogs:
                            d_links = dialog.find_elements(By.TAG_NAME, "a")
                            print(f"Encontrados {len(d_links)} links dentro do modal.")
                            for dl in d_links:
                                href = dl.get_attribute("href")
                                txt = dl.text
                                print(f"Link no modal: {href} | Texto: {txt}")
                                
                                if href and any(x in href for x in ["wa.me", "whatsapp.com", "wa.link"]):
                                    num_match = re.search(r'(?:wa\.me|phone|send\?phone|wa\.link/)(?:%2F|/|%3D|=|/|@2F|/|)(?:55)?(\d{10,13})', href)
                                    if num_match:
                                        whatsapp_num = num_match.group(1)
                                        print(f"Sucesso: WhatsApp encontrado no modal: {whatsapp_num}")
                                        break
                                
                                # Tentar achar número no texto do link do modal
                                clean_txt = txt.replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
                                num_match = re.search(r'(?:55)?(?:\d{2})9?\d{8}', clean_txt)
                                if num_match:
                                    whatsapp_num = num_match.group()
                                    print(f"Sucesso: WhatsApp encontrado no texto do link do modal: {whatsapp_num}")
                                    break
                            if whatsapp_num: break
                except Exception as e:
                    print(f"Erro na busca interna do modal: {e}")

            # 3. Procurar por padrões de telefone no texto capturado da bio
            if not whatsapp_num:
                # Regex mais robusta para telefones BR no texto
                # Inclui agora busca no texto de todos os links (caso o link do WA tenha o número no texto mas não no href)
                full_text_to_search = bio_text
                try:
                    all_text_elements = self.driver.find_elements(By.XPATH, "//div[contains(@role, 'dialog')]//span | //div[contains(@role, 'dialog')]//div")
                    for el in all_text_elements:
                        full_text_to_search += "\n" + el.text
                except Exception as e:
                    print(f"  [AVISO] Erro ao extrair texto de modal: {e}")

                clean_bio = full_text_to_search.replace(" ", "").replace("(", "").replace(")", "").replace("-", "").replace(".", "")
                print(f"Analisando texto limpo expandido: {clean_bio[:100]}...")
                
                phone_match = re.search(r'(?:55)?(?:\d{2})9?\d{8}', clean_bio)
                if phone_match:
                    whatsapp_num = phone_match.group()
                    print(f"WhatsApp encontrado via regex no texto: {whatsapp_num}")
            
            # Limpeza e formatação final
            if whatsapp_num:
                whatsapp_num = re.sub(r'\D', '', whatsapp_num)
                if len(whatsapp_num) == 10 or len(whatsapp_num) == 11:
                    whatsapp_num = f"55{whatsapp_num}"
                elif len(whatsapp_num) > 11 and not whatsapp_num.startswith("55"):
                    # Se tiver 12 ou 13 dígitos e não começar com 55, pode ser DDI de outro país ou erro
                    pass 
                elif len(whatsapp_num) == 13 and whatsapp_num.startswith("55"):
                    pass # Já está no formato correto

            print(f"Resultado Final - WhatsApp: {whatsapp_num}")
            return {
                "whatsapp": whatsapp_num,
                "bio": bio_text[:500],
                "url": url
            }

        except Exception as e:
            print(f"Erro ao raspar Instagram {url}: {e}")
            return None
    
    def _handle_login_wall(self):
        """Tenta remover/fechar modais de login de forma rápida."""
        try:
            # Seletores mais eficientes
            close_selectors = [
                 "svg[aria-label='Fechar']", 
                 "svg[aria-label='Close']",
                 "button._abl-",
                 "div[role='dialog'] button"
            ]
            
            for selector in close_selectors:
                elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                for el in elements:
                    if el.is_displayed():
                        self.driver.execute_script("arguments[0].click();", el)
                        return
        except Exception as e:
            print(f"  [AVISO] Erro ao fechar login wall: {e}")

        # 2. Fallback: Remover overlays via JS se o botão falhar
        self.driver.execute_script("""
            const overlays = document.querySelectorAll('div[role="presentation"], div[role="dialog"]');
            overlays.forEach(el => {
                const txt = el.innerText.toLowerCase();
                if (txt.includes('entrar') || txt.includes('login') || txt.includes('cadastre-se')) {
                    el.remove();
                }
            });
            document.body.style.overflow = 'auto';
            document.documentElement.style.overflow = 'auto';
        """)

    def _expand_multiple_links(self):
        """Tenta encontrar e clicar no botão que expande múltiplos links na bio."""
        try:
            print("Tentando expandir múltiplos links...")
            time.sleep(1)
            
            # 1. Tentar pelo XPATH específico baseado no HTML fornecido pelo usuário
            # Busca um botão que tenha o SVG de link e o texto 'mais'
            try:
                xpath_link_btn = "//button[.//svg[contains(@aria-label, 'link') or contains(@aria-label, 'Link')] and .//div[contains(text(), 'mais') or contains(text(), 'more')]]"
                target_btns = self.driver.find_elements(By.XPATH, xpath_link_btn)
                
                if not target_btns:
                    # Alternativa: botão que contém 'e mais' e não está na área de destaques
                    xpath_link_btn = "//header//button[.//div[contains(text(), 'e mais') or contains(text(), '+')]]"
                    target_btns = self.driver.find_elements(By.XPATH, xpath_link_btn)

                for btn in target_btns:
                    try:
                        txt = btn.text.lower().strip()
                        # Verificar se o pai do botão é o header e não a seção de destaques
                        # Geralmente os destaques estão em uma seção com role='menuitem' ou similar
                        parent_html = self.driver.execute_script("return arguments[0].innerHTML;", btn).lower()
                        
                        print(f"Botão de links bio detectado: '{txt}'. Clicando...")
                        self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn)
                        time.sleep(1)
                        self.driver.execute_script("arguments[0].click();", btn)
                        
                        # Esperar e verificar se apareceu um modal (role='dialog')
                        time.sleep(2)
                        dialogs = self.driver.find_elements(By.XPATH, "//div[@role='dialog'] | //div[@role='presentation']")
                        if dialogs:
                            d_txt = dialogs[0].text.lower()
                            # Se abrir o modal errado (destaques), fechar e continuar procurando
                            if any(x in d_txt for x in ["stories", "histórias", "destaques", "highlights"]):
                                print("Modal de destaques aberto por engano. Fechando...")
                                try:
                                    # Tentar achar botão de fechar (frequentemente o primeiro botão do modal)
                                    dialogs[0].find_elements(By.TAG_NAME, "button")[0].click()
                                except:
                                    self.driver.execute_script("arguments[0].remove();", dialogs[0])
                                time.sleep(1)
                                continue
                                
                            print("Modal de links aberto com sucesso!")
                            return True
                    except Exception as e:
                        print(f"  [AVISO] Erro ao expandir link: {e}")
                        continue
            except Exception as e:
                print(f"  [AVISO] Erro no XPATH de links: {e}")

            # Fallback: Caso o XPATH exato falhe, tentar busca genérica porém filtrada
            possible_texts = ["e mais", "mais", "link"]
            all_elements = self.driver.find_elements(By.XPATH, "//header//button | //header//div[@role='button']")
            
            for el in all_elements:
                try:
                    txt = el.text.lower().strip()
                    if any(p in txt for p in possible_texts) and 0 < len(txt) < 50:
                        if "seguidor" in txt or "seguindo" in txt: continue
                        
                        print(f"Tentando expandir via fallback: '{txt}'")
                        self.driver.execute_script("arguments[0].click();", el)
                        time.sleep(4)
                        if self.driver.find_elements(By.XPATH, "//div[@role='dialog']"):
                            return True
                except Exception as e:
                    print(f"  [AVISO] Erro no fallback de link: {e}")
                    continue
            
            # Se não funcionou, tentar clicar no último link do header (geralmente é o agregador/link tree)
            try:
                header_links = self.driver.find_elements(By.CSS_SELECTOR, "header section a")
                if header_links:
                    last_link = header_links[-1]
                    print(f"Tentando clicar no último link do header: {last_link.text}")
                    self.driver.execute_script("arguments[0].click();", last_link)
                    time.sleep(3)
                    return True
            except: pass
            
            return False
        except Exception as e:
            print(f"Erro ao tentar expandir links: {e}")
            return False

    def save_cookies(self, path="ig_cookies.json"):
        """Salva os cookies do driver em um arquivo JSON."""
        try:
            with open(path, "w") as f:
                json.dump(self.driver.get_cookies(), f)
            print(f"Cookies salvos em {path}")
            return True
        except Exception as e:
            print(f"Erro ao salvar cookies: {e}")
            return False

    def load_cookies(self, path="ig_cookies.json"):
        """Carrega os cookies do arquivo JSON para o driver."""
        if not os.path.exists(path):
            print("Nenhum arquivo de cookies encontrado.")
            return False
            
        try:
            # Precisamos estar em algum domínio do Instagram para adicionar cookies dele
            if "instagram.com" not in self.driver.current_url:
                self.driver.get("https://www.instagram.com/")
                time.sleep(2)
                
            with open(path, "r") as f:
                cookies = json.load(f)
                
            for cookie in cookies:
                # O Selenium às vezes reclama de 'expiry' com casas decimais ou outros campos
                if 'expiry' in cookie:
                    cookie['expiry'] = int(cookie['expiry'])
                try:
                    self.driver.add_cookie(cookie)
                except Exception as e:
                    print(f"  [AVISO] Erro ao adicionar cookie: {e}")
                    continue
                
            print(f"Cookies carregados de {path}")
            self.driver.refresh()
            time.sleep(5)
            
            # Verificar se estamos logados (ausência de botões de login)
            if "login" not in self.driver.current_url:
                self.is_logged_in = True
                print("Sessão via cookies validada com sucesso!")
                return True
            return False
        except Exception as e:
            print(f"Erro ao carregar cookies: {e}")
            return False

    def login(self, force_manual=False):
        """Realiza login no Instagram usando cookies primeiro, e credenciais se necessário."""
        
        # 1. Tentar primeiro via cookies para ser rápido e seguro
        if not force_manual:
            if self.load_cookies():
                return True

        if not self.user or not self.password:
            print("AVISO: Credenciais não configuradas no .env e sessão de cookies falhou.")
            return False
            
        print(f"Iniciando tentativa de login manual para: {self.user}")
        try:
            self.driver.get("https://www.instagram.com/accounts/login/")
            time.sleep(5) # Espera inicial para carregar recursos
            
            # 1. Tentar aceitar cookies/consentimento se aparecer
            try:
                cookie_btns = self.driver.find_elements(By.XPATH, "//button[contains(text(), 'Permitir todos') or contains(text(), 'Allow all') or contains(text(), 'Aceitar')]")
                for btn in cookie_btns:
                    if btn.is_displayed():
                        print("Aceitando banner de cookies...")
                        btn.click()
                        time.sleep(2)
                        break
            except: pass

            wait = WebDriverWait(self.driver, 30)
            
            # 2. Localizar campo de usuário (busca exaustiva, incluindo iframes)
            def find_user_field():
                # Tentar no contexto principal
                inputs = self.driver.find_elements(By.TAG_NAME, "input")
                for inp in inputs:
                    try:
                        name = inp.get_attribute("name")
                        if name == "username": return inp
                    except: continue
                
                # Tentar em todos os iframes
                iframes = self.driver.find_elements(By.TAG_NAME, "iframe")
                for i, frame in enumerate(iframes):
                    try:
                        self.driver.switch_to.frame(frame)
                        print(f"Buscando no iframe {i}...")
                        inputs = self.driver.find_elements(By.TAG_NAME, "input")
                        for inp in inputs:
                            if inp.get_attribute("name") == "username": return inp
                        self.driver.switch_to.default_content() # Volta se não achar
                    except: 
                        self.driver.switch_to.default_content()
                        continue
                return None

            print("Buscando campos de entrada (inclusive em iframes)...")
            user_input = find_user_field()
                
            if not user_input:
                # Tentar seletor direto fixo como última esperança
                try:
                    user_input = self.driver.find_element(By.CSS_SELECTOR, "input[name='username']")
                except: pass

            if not user_input:
                print("ERRO: Não foi possível localizar o campo de usuário.")
                return False

            print("Focando no campo de usuário...")
            self.driver.execute_script("arguments[0].scrollIntoView();", user_input)
            time.sleep(1)
            self.driver.execute_script("arguments[0].click();", user_input)
            time.sleep(1)
            user_input.send_keys(Keys.CONTROL + "a")
            user_input.send_keys(Keys.DELETE)
            time.sleep(1)
            
            # Digitação visível letra por letra
            print(f"Digitando usuário letra por letra...")
            for char in str(self.user):
                user_input.send_keys(char)
                time.sleep(random.uniform(0.2, 0.4))
            
            time.sleep(1)
            # Tentar achar senha no mesmo contexto que achou o usuário
            pw_input = None
            try:
                pw_input = self.driver.find_element(By.NAME, "password")
            except:
                # Se mudou de contexto (iframe), precisamos voltar
                self.driver.switch_to.default_content()
                user_input = find_user_field() # Isso vai re-entrar no iframe se necessário
                try: pw_input = self.driver.find_element(By.NAME, "password")
                except: pass
                
            if pw_input:
                print("Focando no campo de senha...")
                self.driver.execute_script("arguments[0].click();", pw_input)
                time.sleep(1)
                pw_input.send_keys(Keys.CONTROL + "a")
                pw_input.send_keys(Keys.DELETE)
                time.sleep(1)
                
                print(f"Digitando senha letra por letra...")
                for char in str(self.password):
                    pw_input.send_keys(char)
                    time.sleep(random.uniform(0.2, 0.4))
            
            time.sleep(2)
            # Clicar no botão 'Entrar' (mesmo contexto)
            try:
                login_btn = self.driver.find_element(By.CSS_SELECTOR, "button[type='submit']")
                print("Clicando no botão 'Entrar'...")
                self.driver.execute_script("arguments[0].click();", login_btn)
            except:
                 self.driver.execute_script("document.querySelector('button[type=\"submit\"]').click();")
            
            # Voltar ao contexto principal para o resto da raspagem
            self.driver.switch_to.default_content()
            
            # Aguardar o login ser processado
            time.sleep(12)
            
            if "login" not in self.driver.current_url:
                self.is_logged_in = True
                print("Login concluído com sucesso!")
                self.save_cookies() # Salvar sessão para uso futuro
                
                # Tentar fechar popups chatos pós-login
                for _ in range(2):
                    try:
                        btns = self.driver.find_elements(By.XPATH, "//button[contains(text(), 'Agora não') or contains(text(), 'Not Now')]")
                        for b in btns:
                            if b.is_displayed(): b.click()
                            time.sleep(2)
                    except: pass
                return True
            else:
                print("Falha ao transicionar após o login. Verifique se há verificação de 2 fatores ou senha errada.")
                return False
        except Exception as e:
            print(f"Erro durante o processo de login: {e}")
            return False

    def close(self):
        if self.driver:
            self.driver.quit()
            self.driver = None

if __name__ == "__main__":
    # Teste rápido
    import os
    from dotenv import load_dotenv
    load_dotenv()
    
    user = os.getenv("INSTAGRAM_USER")
    pw = os.getenv("INSTAGRAM_PW")
    
    scraper = SocialScraper(headless=False, user=user, password=pw)
    # Exemplo do screenshot do usuário
    res = scraper.extract_instagram_data("https://www.instagram.com/edilsonbrasil_adv/")
    print(res)
    scraper.close()
