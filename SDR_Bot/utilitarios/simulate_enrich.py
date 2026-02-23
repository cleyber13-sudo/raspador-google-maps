
def simulate_logic(original_leads, ai_response):
    enriched_results = []
    # Simplified simulation of the server behavior
    batch_size = 5
    for i in range(0, len(original_leads), batch_size):
        batch = original_leads[i:i+batch_size]
        # Simulate AI response matching the batch size
        # (In reality AI might return more or less)
        for enriched_lead in ai_response[i:i+batch_size]:
            # The current server logic:
            original_lead = next((l for l in batch if (l.get('empresa') or l.get('Empresa')) == enriched_lead.get('empresa')), {})
            merged_lead = {**original_lead, **enriched_lead}
            merged_lead = {k.lower(): v for k, v in merged_lead.items()}
            enriched_results.append(merged_lead)
    return enriched_results

# Test data with different names
leads = [
    {"Empresa": "A", "Telefone": "1"},
    {"Empresa": "B", "Telefone": "2"},
    {"Empresa": "C", "Telefone": "3"}
]

# Case 1: AI returns correct names
ai_ok = [
    {"empresa": "A", "decisor": "D1"},
    {"empresa": "B", "decisor": "D2"},
    {"empresa": "C", "decisor": "D3"}
]

# Case 2: AI returns same name for all (Lazy AI)
ai_bad = [
    {"empresa": "A", "decisor": "D1"},
    {"empresa": "A", "decisor": "D1"},
    {"empresa": "A", "decisor": "D1"}
]

print("Case 1 (OK):")
for r in simulate_logic(leads, ai_ok):
    print(f"  Name: {r.get('empresa')} | Decisor: {r.get('decisor')}")

print("\nCase 2 (AI repeated 'A'):")
for r in simulate_logic(leads, ai_bad):
    print(f"  Name: {r.get('empresa')} | Decisor: {r.get('decisor')}")
