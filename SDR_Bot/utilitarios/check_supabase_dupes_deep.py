import os
import requests
from dotenv import load_dotenv
from collections import Counter

load_dotenv(override=True)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

def check_duplicates():
    if not SUPABASE_URL or not SUPABASE_KEY:
        return

    all_phones = []
    limit = 1000
    offset = 0
    
    while True:
        url = f"{SUPABASE_URL}/rest/v1/leads?select=telefone&limit={limit}&offset={offset}"
        headers = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}
        res = requests.get(url, headers=headers)
        if res.status_code != 200:
            break
        data = res.json()
        if not data:
            break
        all_phones.extend([l.get('telefone') for l in data if l.get('telefone')])
        if len(data) < limit:
            break
        offset += limit

    print(f"Total leads with phone: {len(all_phones)}")
    counts = Counter(all_phones)
    dupes = {k: v for k, v in counts.items() if v > 1}
    
    if dupes:
        print(f"Number of unique phones with duplicates: {len(dupes)}")
        print(f"Total extra records due to phone duplicates: {sum(v-1 for v in dupes.values())}")
        print("\nTop duplicates:")
        for tel, count in sorted(dupes.items(), key=lambda x: x[1], reverse=True)[:5]:
            print(f"- {tel}: {count} occurrences")
    else:
        print("No duplicate phone numbers found.")

if __name__ == '__main__':
    check_duplicates()
