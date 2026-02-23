import os
import requests
from dotenv import load_dotenv

load_dotenv(override=True)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

def check_supabase():
    if not SUPABASE_URL or not SUPABASE_KEY:
        print("Supabase credentials not found.")
        return

    url = f"{SUPABASE_URL}/rest/v1/leads?select=*&order=id.desc&limit=2"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}"
    }
    
    try:
        res = requests.get(url, headers=headers)
        if res.status_code == 200:
            data = res.json()
            print(f"Number of leads in Supabase: {len(data)}")
            if data:
                import json
                print("Last lead sample:")
                print(json.dumps(data[0], indent=2))
        else:
            print(f"Error fetching from Supabase: {res.status_code}")
            print(res.text)
    except Exception as e:
        print(f"Exception: {e}")

if __name__ == '__main__':
    check_supabase()
