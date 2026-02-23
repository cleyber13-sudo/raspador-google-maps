import requests
import json

def test_status_endpoint():
    url = "http://localhost:5000/api/status"
    try:
        res = requests.get(url)
        if res.status_code == 200:
            data = res.json()
            results = data.get('last_results', [])
            print(f"API /api/status returned {len(results)} leads.")
            if results:
                for i, lead in enumerate(results):
                    name = lead.get('empresa') or lead.get('Empresa')
                    tel = lead.get('telefone') or lead.get('Telefone')
                    print(f"{i+1}. Name: {name} | Tel: {tel}")
            else:
                print("No last_results in status.")
        else:
            print(f"Error: {res.status_code}")
    except Exception as e:
        print(f"Exception: {e}")

if __name__ == '__main__':
    test_status_endpoint()
