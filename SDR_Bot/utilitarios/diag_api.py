import os
import google.generativeai as genai
from dotenv import load_dotenv

def diagnostic():
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    
    if not api_key:
        print("ERRO: GEMINI_API_KEY não encontrada no .env")
        return

    print(f"Chave encontrada (Início): {api_key[:8]}...{api_key[-4:]}")
    
    try:
        # Tentar configurar explicitamente com REST para evitar problemas de gRPC/Firewall
        genai.configure(api_key=api_key, transport='rest')
        
        print("\n--- Listando Modelos Disponíveis ---")
        available_models = []
        for m in genai.list_models():
            if 'generateContent' in m.supported_generation_methods:
                print(f"Modelo: {m.name}")
                available_models.append(m.name)
        
        if not available_models:
            print("AVISO: Nenhum modelo com 'generateContent' foi encontrado para esta chave.")
        else:
            print("\n--- Testando modelo gemini-1.5-flash ---")
            try:
                model = genai.GenerativeModel('gemini-1.5-flash')
                response = model.generate_content("Olá, teste rápido.")
                print(f"Sucesso no teste! Resposta: {response.text[:20]}...")
            except Exception as e:
                print(f"Falha no teste do gemini-1.5-flash: {e}")

    except Exception as e:
        print(f"Erro geral no diagnóstico: {e}")

if __name__ == "__main__":
    diagnostic()
