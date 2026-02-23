import requests
import json

def test_enrich_ig():
    url = "http://localhost:5000/api/enrich"
    # Lead de exemplo: Uma clínica que sabemos que tem IG e o Maps pegou o fixo
    leads = [
        {
            "Empresa": "Clínica Exemplo",
            "Telefone": "8530000000", # Fixo do Maps
            "Cidade": "Fortaleza/CE",
            "Nicho": "Clínica de Estética",
            "Website": "https://example.com/",
            "Reviews": ["Ótimo atendimento"]
        }
    ]
    
    print("Enviando solicitação de enriquecimento...")
    try:
        response = requests.post(url, json={"leads": leads})
        if response.status_code == 200:
            print("Sucesso!")
            print(json.dumps(response.json(), indent=2, ensure_ascii=False))
        else:
            print(f"Erro: {response.status_code}")
            print(response.text)
    except Exception as e:
        print(f"Erro ao conectar: {e}")

if __name__ == "__main__":
    test_enrich_ig()
