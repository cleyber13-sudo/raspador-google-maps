from main import GoogleMapsScraper
import json

def reproduce():
    bot = GoogleMapsScraper(nicho="escrtorio de contabilidade", cidade="belo horizonte", estado="MG", headless=True)
    results = bot.run("escrtorio de contabilidade em belo horizonte MG", scroll_times=1)
    
    print(f"Captured {len(results)} leads.")
    if results:
        for idx, lead in enumerate(results):
            print(f"Lead {idx+1}:")
            print(f"  Empresa: '{lead.get('Empresa')}'")
            print(f"  Cidade: '{lead.get('Cidade')}'")
            print(f"  Telefone: '{lead.get('Telefone')}'")
    else:
        print("No leads captured.")

if __name__ == '__main__':
    reproduce()
