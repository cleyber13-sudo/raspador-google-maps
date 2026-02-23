import requests
import time

def test_fast_flow():
    # 1. Testar Status do Servidor
    try:
        res = requests.get("http://localhost:5000/api/status")
        print(f"Status do Servidor: {res.status_code}")
    except:
        print("Servidor não está rodando!")
        return

    # 2. Testar Enriquecimento IA (O novo motor principal)
    # Usaremos uma empresa conhecida para ver se a IA descobre o site/IG
    lead = {
        "Empresa": "Reinventary Estética",
        "Cidade": "Fortaleza",
        "Nicho": "Clínica de Estética",
        "Telefone": "8599999999",
        "Website": "Não identificado",
        "instagram": "Não identificado"
    }
    
    print("\nTestando Enriquecimento IA para 'Reinventary Estética'...")
    res = requests.post("http://localhost:5000/api/enrich", json={"leads": [lead]})
    if res.status_code == 200:
        data = res.json()[0]
        print(f"AI Website Detectado: {data.get('website')}")
        print(f"AI Instagram Detectado: {data.get('instagram')}")
        print(f"AI Decisor: {data.get('decisor')}")
    else:
        print(f"Erro no enriquecimento: {res.status_code}")
        print(res.text)

if __name__ == "__main__":
    test_fast_flow()
