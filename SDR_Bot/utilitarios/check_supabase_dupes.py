import os
import requests
from dotenv import load_dotenv
from collections import Counter
import json

load_dotenv(override=True)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

def check_supabase_dupes():
    if not SUPABASE_URL or not SUPABASE_KEY:
        print("Credentials missing.")
        return

    url = f"{SUPABASE_URL}/rest/v1/leads?select=empresa,telefone&limit=100"
    headers = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}
    
    res = requests.get(url, headers=headers)
    if res.status_code == 200:
        data = res.json()
        print(f"Total leads in sample: {len(data)}")
        
        counts = Counter([(l.get('empresa'), l.get('telefone')) for l in data])
        dupes = {k: v for k, v in counts.items() if v > 1}
        
        if dupes:
            print("\nDuplicates found in Supabase:")
            for (name, tel), count in dupes.items():
                print(f"  - Count: {count} | Name: {name} | Tel: {tel}")
        else:
            print("\nNo duplicates found in Supabase sample.")
            if data:
                print("Last 10 leads names:")
                for l in data[:10]:
                    print(f"  - {l.get('empresa')}")
    else:
        print(f"Error: {res.status_code}")

if __name__ == '__main__':
    check_supabase_dupes()
