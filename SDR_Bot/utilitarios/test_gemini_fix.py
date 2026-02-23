import os
import google.generativeai as genai
from dotenv import load_dotenv

def test_fix():
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    genai.configure(api_key=api_key, transport='rest')
    
    models_to_test = ["gemini-2.0-flash", "gemini-1.5-flash"]
    
    for name in models_to_test:
        print(f"\n--- Testando modelo {name} ---")
        try:
            model = genai.GenerativeModel(name)
            response = model.generate_content("Responda apenas 'OK' se estiver funcionando.")
            print(f"Sucesso! Resposta: {response.text.strip()}")
        except Exception as e:
            print(f"Falha no {name}: {e}")

if __name__ == "__main__":
    test_fix()
