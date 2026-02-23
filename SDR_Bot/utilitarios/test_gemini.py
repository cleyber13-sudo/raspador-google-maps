import os
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv(override=True)

api_key = os.getenv("GEMINI_API_KEY")

def test_gemini():
    if not api_key:
        print("GEMINI_API_KEY is not set.")
        return

    genai.configure(api_key=api_key)
    model_names = ["gemini-2.0-flash", "gemini-1.5-flash"]
    
    for name in model_names:
        print(f"Testing model: {name}")
        try:
            model = genai.GenerativeModel(name)
            response = model.generate_content("Responda apenas 'OK'")
            print(f"  Response: {response.text}")
        except Exception as e:
            print(f"  Error with {name}: {e}")

if __name__ == '__main__':
    test_gemini()
