
def simulate_merge(batch, batch_data):
    enriched_results = []
    for enriched_lead in batch_data:
        # Encontrar o lead original para não perder campos como cidade, nicho, etc.
        original_lead = next((l for l in batch if (l.get('empresa') or l.get('Empresa')) == enriched_lead.get('empresa')), {})
        
        # Mesclar: original <- enriched
        merged_lead = {**original_lead, **enriched_lead}
        
        # Padronizar chaves para minúsculo
        merged_lead = {k.lower(): v for k, v in merged_lead.items()}
        
        enriched_results.append(merged_lead)
    return enriched_results

# Test data
original_batch = [
    {"Empresa": "Test Co", "Telefone": "123", "Cidade": "Fortaleza", "Nicho": "Tech"},
    {"Empresa": "Other Co", "Telefone": "456", "Cidade": "Recife", "Nicho": "Sales"}
]

ai_response = [
    {"empresa": "Test Co", "decisor": "John Doe", "dores": ["High cost"]},
    {"empresa": "Other Co", "decisor": "Jane Smith", "dores": ["Slow process"]}
]

results = simulate_merge(original_batch, ai_response)

print("Merged results:")
import json
print(json.dumps(results, indent=2))

# Assertions
assert results[0]['cidade'] == "Fortaleza"
assert results[0]['nicho'] == "Tech"
assert results[0]['decisor'] == "John Doe"
assert results[1]['cidade'] == "Recife"
assert results[1]['decisor'] == "Jane Smith"

print("\nVerification SUCCESSFUL: Fields preserved and keys normalized.")
