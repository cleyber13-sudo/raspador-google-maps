import os
from dotenv import load_dotenv
from social_scraper import SocialScraper

def test_instagram_extraction():
    load_dotenv()
    print("Iniciando teste de extração do Instagram...")
    user = os.getenv("INSTAGRAM_USER")
    pw = os.getenv("INSTAGRAM_PW")
    scraper = SocialScraper(headless=False, user=user, password=pw) # Visível para podermos acompanhar o teste
    
    # Perfil de exemplo do screenshot do usuário (com múltiplos links)
    test_url = "https://www.instagram.com/adamantocontabilidade/"
    
    try:
        data = scraper.extract_instagram_data(test_url)
        
        if data:
            print("\n--- Resultado do Teste ---")
            print(f"URL: {data.get('url')}")
            print(f"WhatsApp encontrado: {data.get('whatsapp')}")
            print(f"Bio extraída (primeiros 100 caracteres): {data.get('bio')[:100]}...")
            print("--------------------------\n")
            
            if data.get('whatsapp'):
                print("SUCESSO: Contato de WhatsApp extraído corretamente!")
            else:
                print("AVISO: Perfil acessado, mas nenhum WhatsApp foi identificado na bio.")
        else:
            print("FALHA: Não foi possível extrair dados do perfil.")
            
    except Exception as e:
        print(f"ERRO durante o teste: {e}")
    finally:
        scraper.close()

if __name__ == "__main__":
    test_instagram_extraction()
