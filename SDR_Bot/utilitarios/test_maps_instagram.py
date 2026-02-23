import time
from main import GoogleMapsScraper

def test_extraction():
    # Nichos e cidades com alta probabilidade de ter Instagram
    test_cases = [
        {"nicho": "Clínica de Estética", "cidade": "Fortaleza", "estado": "CE"},
        {"nicho": "Escritório de Advocacia", "cidade": "Fortaleza", "estado": "CE"}
    ]
    
    for case in test_cases:
        print(f"\n--- Testando: {case['nicho']} em {case['cidade']} ---")
        bot = GoogleMapsScraper(nicho=case['nicho'], cidade=case['cidade'], estado=case['estado'], headless=False)
        query = f"{case['nicho']} em {case['cidade']} {case['estado']}"
        
        try:
            # Pegamos apenas 1 lead para depurar bem o HTML
            results = bot.run(query, scroll_times=1)
            
            for lead in results:
                print(f"Lead: {lead['Empresa']}")
                print(f"  Instagram: {lead['instagram']}")
                print(f"  Website: {lead['Website']}")
        except Exception as e:
            print(f"Erro no teste: {e}")

if __name__ == "__main__":
    test_extraction()
