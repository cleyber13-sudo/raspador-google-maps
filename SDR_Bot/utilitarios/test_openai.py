import os
import json
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv(override=True)

def test_openai_direct():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("ERRO: OPENAI_API_KEY não encontrada no .env")
        return

    client = OpenAI(api_key=api_key)
    
    leads_str = "- Empresa: Orcontabil, Cidade: Belo Horizonte, Reviews: Ótima empresa | Recomendo\n"
    prompt = f"Analise leads e retorne JSON array com chaves minúsculas (empresa, telefone, website, instagram, tipo_tel, decisor, email, dores): {leads_str}"

    print("Testando OpenAI (GPT-4o-mini)...")
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}
        )
        content = response.choices[0].message.content
        data = json.loads(content)
        print("Resposta recebida com sucesso:")
        print(json.dumps(data, indent=2))
        
        # Verificar se os campos esperados estão presentes
        if isinstance(data, dict) and any(isinstance(v, list) for v in data.values()):
            leads = next(v for v in data.values() if isinstance(v, list))
            if leads and 'empresa' in leads[0]:
                print("\nSUCESSO: OpenAI está configurada e respondendo corretamente!")
            else:
                print("\nAVISO: Resposta recebida mas formato inesperado.")
        elif isinstance(data, list) and len(data) > 0 and 'empresa' in data[0]:
             print("\nSUCESSO: OpenAI está configurada e respondendo corretamente!")
        else:
             print("\nAVISO: Resposta recebida mas formato não reconhecido.")
             
    except Exception as e:
        print(f"ERRO ao testar OpenAI: {e}")

if __name__ == '__main__':
    test_openai_direct()
