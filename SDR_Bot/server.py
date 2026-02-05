from flask import Flask, request, jsonify
from flask_cors import CORS
import threading
import json
import os
import google.generativeai as genai
from dotenv import load_dotenv
from main import GoogleMapsScraper 
from urllib.parse import quote

# Carregar variáveis de ambiente
load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

app = Flask(__name__)
CORS(app)

# Armazenamento temporário de resultados (em memória para simplicidade)
extraction_status = {
    "running": False,
    "last_results": [],
    "error": None
}

def run_scraper_task(nicho, cidade, estado, volume, delay):
    global extraction_status
    try:
        extraction_status["running"] = True
        extraction_status["error"] = None
        
        query = f"{nicho} em {cidade} {estado}"
        bot = GoogleMapsScraper(nicho=nicho, cidade=cidade, headless=True)
        
        # O número de rolagens (volume) impacta a quantidade de leads
        # Google Maps carrega ~10-20 novos leads por rolagem de página.
        # Ajustado para ser mais agressivo: volume / 2
        scroll_times = (volume // 2) if volume > 10 else 5
        
        results = bot.run(query, scroll_times=scroll_times, scroll_delay=delay)
        
        extraction_status["last_results"] = results
    except Exception as e:
        extraction_status["error"] = str(e)
    finally:
        extraction_status["running"] = False

@app.route('/api/scrape', methods=['POST'])
def start_scrape():
    data = request.json
    nicho = data.get('nicho', 'Clinica Odontologica')
    cidade = data.get('cidade', 'São Paulo')
    estado = data.get('estado', 'SP')
    volume = int(data.get('volume', 20)) # Padrão 20 leads
    delay = float(data.get('delay', 2.0))   # Padrão 2s
    
    if extraction_status["running"]:
        return jsonify({"error": "Já existe uma extração em curso"}), 400
    
    thread = threading.Thread(target=run_scraper_task, args=(nicho, cidade, estado, volume, delay))
    thread.start()
    
    return jsonify({"message": "Extração iniciada", "status": "running"})

@app.route('/api/status', methods=['GET'])
def get_status():
    return jsonify(extraction_status)

@app.route('/api/enrich', methods=['POST'])
def enrich_leads():
    data = request.json
    leads = data.get('leads', [])
    
    if not leads:
        return jsonify({"error": "Nenhum lead para enriquecer"}), 400
        
    try:
        model = genai.GenerativeModel("gemini-1.5-flash")
        
        # Criar prompt otimizado para extração em lote
        leads_str = json.dumps(leads, ensure_ascii=False)
        prompt = f"""
        Analise a seguinte lista de leads extraídos do Google Maps. Para cada lead:
        1. Identifique se o telefone é 'Celular', 'Fixo' ou 'Não identificado'.
        2. Identifique 2 a 3 'Dores' (problemas ou necessidades) prováveis desse negócio baseando-se no nicho e nas informações (campo Info).
        3. Se possível, identifique o nome de um decisor (dono, gerente etc).

        Retorne EXATAMENTE um array JSON com a mesma quantidade de itens, mantendo os campos originais e ADICIONANDO:
        'tipo_tel', 'dores' (array de strings), 'decisor'.
        
        Lista de leads: {leads_str}
        """
        
        response = model.generate_content(prompt)
        # Limpar a resposta da IA de possíveis blocos de código markdown
        clean_text = response.text.strip('```json').strip('```').strip()
        enriched_data = json.loads(clean_text)
        
        return jsonify(enriched_data)
        
    except Exception as e:
        print(f"Erro IA: {e}")
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)
