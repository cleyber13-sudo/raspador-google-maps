import os
import google.generativeai as genai
import json
from dotenv import load_dotenv

load_dotenv(override=True)

genai.configure(api_key=os.getenv("GEMINI_API_KEY"), transport='rest')

def test_enrich():
    leads = [
        {"empresa": "3a contabilidade", "cidade": "Fortaleza", "reviews": ["Atendimento excelente", "Rapidez no processo"]}
    ]
    
    leads_str = ""
    for lead in leads:
        revs = lead.get('reviews', [])
        leads_str += f"- Empresa: {lead.get('empresa')}, Cidade: {lead.get('cidade')}, Reviews: {' | '.join(revs)}\n"

    prompt = (
        "Atue como um Especialista em Inteligência Comercial e SDR. Sua tarefa é enriquecer os leads fornecidos.\n"
        "Para cada lead (baseado no nome da empresa, cidade e reviews), identifique ou estime:\n"
        "1. 'decisor': O nome provável do proprietário, sócio ou gerente principal.\n"
        "2. 'dores': Uma lista de 3 desafios/necessidades reais que essa empresa pode ter (ex: 'Baixa visibilidade online', 'Processos manuais', 'Falta de automação').\n"
        "3. 'reclamacao': Resumo de 1 frase de problemas citados em reviews. Se não houver, use 'Sem reclamações recorrentes'.\n"
        "4. 'tipo_tel': Se o telefone parece ser 'Celular' ou 'Fixo'.\n"
        "Retorne APENAS um JSON array puro com estas chaves minúsculas: empresa, telefone, website, instagram, tipo_tel, decisor, email, dores, reclamacao.\n\n"
        f"Leads para processar:\n{leads_str}"
    )
    
    print("--- PROMPT ---")
    print(prompt)
    print("--- FIM PROMPT ---")
    
    try:
        print("Tentando Gemini (gemini-1.5-flash)...")
        model = genai.GenerativeModel("gemini-1.5-flash")
        res = model.generate_content(prompt)
        print("\n--- RESPOSTA AI (Gemini) ---")
        print(res.text)
        data = json.loads(res.text.strip('```json').strip('```').strip())
        print("\n--- JSON PARSADO ---")
        print(json.dumps(data, indent=2, ensure_ascii=False))
    except Exception as gemini_e:
        print(f"\nAVISO: Gemini falhou: {gemini_e}")
        try:
            from openai import OpenAI
            print("\nTentando OpenAI (gpt-4o-mini)...")
            client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"}
            )
            content = response.choices[0].message.content
            print("\n--- RESPOSTA AI (OpenAI) ---")
            print(content)
            data = json.loads(content)
            # Normalizar se vier { "leads": [...] }
            if isinstance(data, dict) and 'leads' in data: data = data['leads']
            elif isinstance(data, dict) and not isinstance(data, list): data = [data]
            
            print("\n--- JSON PARSADO (OpenAI) ---")
            print(json.dumps(data, indent=2, ensure_ascii=False))
        except Exception as openai_e:
            print(f"\nERRO: OpenAI também falhou: {openai_e}")

if __name__ == '__main__':
    test_enrich()
