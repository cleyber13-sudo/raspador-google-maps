import os
import requests
from dotenv import load_dotenv

load_dotenv(override=True)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

def check_supabase_stats():
    if not SUPABASE_URL or not SUPABASE_KEY:
        print("Credentials missing.")
        return

    # Total count
    url = f"{SUPABASE_URL}/rest/v1/leads?select=id"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Range-Unit": "items"
    }
    
    # Supabase returns count in header if requested, but let's just fetch all IDs for a small DB
    # Or use Prefer: count=exact
    headers["Prefer"] = "count=exact"
    
    res = requests.get(f"{SUPABASE_URL}/rest/v1/leads?select=*", headers=headers)
    if res.status_code in [200, 206]:
        total = res.headers.get("Content-Range", "").split("/")[-1]
        print(f"Total leads in Supabase: {total}")
        
        # Count by status
        leads = res.json()
        statuses = {}
        for lead in leads:
            s = lead.get('status', 'Novo')
            statuses[s] = statuses.get(s, 0) + 1
        
        print("\nCount by Status:")
        for s, count in statuses.items():
            print(f"- {s}: {count}")
            
        # Count by Nicho (sample)
        niches = {}
        for lead in leads:
            n = lead.get('nicho', 'Unknown')
            niches[n] = niches.get(n, 0) + 1
        
        print("\nCount by Nicho (top 5):")
        sorted_niches = sorted(niches.items(), key=lambda x: x[1], reverse=True)
        for n, count in sorted_niches[:5]:
            print(f"- {n}: {count}")

    else:
        print(f"Error fetching stats: {res.status_code} - {res.text}")

if __name__ == '__main__':
    check_supabase_stats()
