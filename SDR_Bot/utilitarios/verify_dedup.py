
def simulate_dedup(results, all_results):
    new_results = []
    for lead in results:
        # Standardize for comparison
        tel_key = lead.get("telefone", "").replace("\D", "")
        # Deduplicar localmente na lista global da tarefa
        if any((l.get("telefone") == tel_key and tel_key) or 
               (l.get("empresa", "").lower() == lead["empresa"].lower() and not tel_key)
               for l in all_results + new_results):
            continue
        new_results.append(lead)
    return new_results

# Test 1: Unique leads
all_results = []
batch1 = [
    {"empresa": "A", "telefone": "123"},
    {"empresa": "B", "telefone": "456"}
]
res1 = simulate_dedup(batch1, all_results)
all_results.extend(res1)
assert len(all_results) == 2

# Test 2: Repeat same lead
batch2 = [
    {"empresa": "A", "telefone": "123"}, # Duplicate phone
    {"empresa": "C", "telefone": "789"}
]
res2 = simulate_dedup(batch2, all_results)
all_results.extend(res2)
assert len(all_results) == 3
assert all_results[-1]["empresa"] == "C"

# Test 3: Same name, no phone
batch3 = [
    {"empresa": "A", "telefone": ""},
    {"empresa": "D", "telefone": ""}
]
res3 = simulate_dedup([{"empresa": "A", "telefone": ""}], all_results)
assert len(res3) == 0 # Should skip because 'A' exists

print("Verification SUCCESSFUL: Deduplication logic works as expected.")
