import time
import json
import os
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options

def save_instagram_cookies():
    print("\n" + "="*50)
    print("INSTRUÇÕES PARA SALVAR COOKIES DO INSTAGRAM:")
    print("1. Uma janela do Chrome vai abrir.")
    print("2. Faça o login manualmente na sua conta.")
    print("3. APÓS estar logado (vendo o seu feed), volte aqui.")
    print("4. O script vai detectar o login e salvar os cookies.")
    print("="*50 + "\n")

    chrome_options = Options()
    chrome_options.add_argument("--window-size=1200,800")
    chrome_options.add_argument("--lang=pt-BR")
    # Não usar headless para que o usuário possa interagir
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)
    
    try:
        driver.get("https://www.instagram.com/accounts/login/")
        
        print("Aguardando login manual... (Você tem 5 minutos)")
        
        # Loop para verificar se o login foi concluído (baseado na URL)
        timeout = 300 # 5 minutos
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            current_url = driver.current_url
            if "instagram.com" in current_url and "login" not in current_url:
                print("\nLogin detectado! Aguardando 5 segundos para estabilizar sessão...")
                time.sleep(5)
                
                cookies = driver.get_cookies()
                with open("ig_cookies.json", "w") as f:
                    json.dump(cookies, f)
                
                print("\nSUCESSO: Cookies salvos em 'ig_cookies.json'!")
                print("Agora o robô principal usará essa sessão automaticamente.")
                return True
            
            time.sleep(2)
            
        print("\nTIMEOUT: O login não foi detectado dentro do tempo limite.")
        return False
        
    except Exception as e:
        print(f"\nERRO: {e}")
        return False
    finally:
        driver.quit()

if __name__ == "__main__":
    save_instagram_cookies()
