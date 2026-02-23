import os
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv(override=True)

genai.configure(api_key=os.getenv("GEMINI_API_KEY"), transport='rest')

try:
    print("--- Modelos Disponíveis ---")
    for m in genai.list_models():
        if 'generateContent' in m.supported_generation_methods:
            print(f"Nome: {m.name}, Display: {m.display_name}")
except Exception as e:
    print(f"Erro ao listar modelos: {e}")
