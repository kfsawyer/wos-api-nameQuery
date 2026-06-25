import os
import time
import requests
from dotenv import load_dotenv

# Load variables from the .env file
load_dotenv()

# --- CONFIGURATION ---
#this needs a .env file with an API key specified - e.g. CLARIVATE_API_KEY=(your number)
API_KEY = os.getenv("CLARIVATE_API_KEY")
BASE_URL = "https://api.clarivate.com/apis/wos-starter/v1/documents"

if not API_KEY:
    raise ValueError("ERROR: CLARIVATE_API_KEY not found. Did you create your .env file?")

# Your list of target Web of Science IDs
WOS_IDS = [
    "WOS:001416644000001",
    "WOS:001270483200001",
    "WOS:000636121800001",
    "WOS:000617300400019",
]

OUTPUT_FILE = "/Users/kelseysawyer/Desktop/Projects/code/WoS-API/wos_output.ris"

# ---------------------

def fetch_by_wos_ids_batch(id_chunk, api_key):
    """Queries the WoS Starter API for a batch of up to 50 specific UIDs with robust rate limit handling."""
    headers = {
        "X-ApiKey": api_key,
        "Accept": "application/json"
    }
    
    # Formats the list elegantly into: UT=("001146..." OR "001150...")
    # We strip "WOS:" out for the search query to ensure broad index matching
    clean_chunk = [uid.replace("WOS:", "") for uid in id_chunk]
    formatted_ids = " OR ".join([f'"{uid}"' for uid in clean_chunk])
    query = f"UT=({formatted_ids})"
    
    params = {
        "q": query,
        "limit": 50,
        "page": 1
    }
    
    try:
        response = requests.get(BASE_URL, headers=headers, params=params)
        
        # HEAVY RATE LIMIT HANDLING
        if response.status_code == 429:
            print("\n[!] Heavy Rate Limit hit! Your API token window is full.", flush=True)
            print(" -> Cooling down for 60 seconds to allow the window to reset...", flush=True)
            time.sleep(60)
            return fetch_by_wos_ids_batch(id_chunk, api_key) # Retry cleanly
            
        response.raise_for_status()
        return response.json().get("hits", [])
        
    except requests.exceptions.RequestException as e:
        print(f"\n[!] Error querying batch: {e}", flush=True)
        return []

def convert_to_ris_block(item):
    """Converts a single WoS JSON record into a VOSviewer-optimized RIS block."""
    ris_lines = []
    
    doctype = item.get("doctype", "Article")
    if "Review" in doctype:
        ris_lines.append("TY  - REVR")
    else:
        ris_lines.append("TY  - JOUR")
    
    title_data = item.get("title", "")
    title = title_data if isinstance(title_data, str) else str(title_data)
    if title:
        ris_lines.append(f"TI  - {title}")
        
    names = item.get("names", {})
    if isinstance(names, dict):
        authors_list = names.get("authors", [])
        if isinstance(authors_list, list):
            for a in authors_list:
                if isinstance(a, dict) and a.get("displayName"):
                    ris_lines.append(f"AU  - {a.get('displayName')}")
                elif isinstance(a, str):
                    ris_lines.append(f"AU  - {a}")
                    
    source = item.get("source", {})
    pub_year = None
    
    if isinstance(source, dict):
        journal = source.get("sourceTitle")
        volume = source.get("volume")
        issue = source.get("issue")
        pub_year = source.get("publishYear")
        
        # Intelligent Page Handling
        pages_data = source.get("pages")
        pages_string = ""
        if isinstance(pages_data, dict):
            if pages_data.get("begin") == pages_data.get("range"):
                pages_string = pages_data.get("begin", "")
            elif pages_data.get("begin") and pages_data.get("end"):
                pages_string = f"{pages_data.get('begin')}-{pages_data.get('end')}"
            else:
                pages_string = pages_data.get("range", "")
        elif isinstance(pages_data, str):
            pages_string = pages_data
            
        if journal:
            ris_lines.append(f"JO  - {journal}")
        if volume:
            ris_lines.append(f"VL  - {volume}")
        if issue:
            ris_lines.append(f"IS  - {issue}")
        if pages_string:
            ris_lines.append(f"SP  - {pages_string}")  
            
    if not pub_year:
        pub_year = item.get("pubYear")
    if pub_year:
        ris_lines.append(f"PY  - {pub_year}")
        
    identifiers = item.get("identifiers")
    if isinstance(identifiers, list):
        for i in identifiers:
            if isinstance(i, dict) and i.get("type") == "doi":
                ris_lines.append(f"DO  - {i.get('value')}")
                break
                
    # Keywords Split Multi-Line logic
    keywords_obj = item.get("keywords", {})
    if isinstance(keywords_obj, dict):
        kw_list = keywords_obj.get("authorKeywords", [])
        if isinstance(kw_list, list):
            for kw in kw_list:
                if kw and isinstance(kw, str):
                    if ";" in kw:
                        sub_keywords = [k.strip() for k in kw.split(";") if k.strip()]
                        for sub_kw in sub_keywords:
                            ris_lines.append(f"KW  -  {sub_kw}")
                    else:
                        ris_lines.append(f"KW  -  {kw.strip()}")
                elif isinstance(kw, dict) and kw.get("value"):
                    val = kw.get("value", "")
                    if ";" in val:
                        sub_keywords = [k.strip() for k in val.split(";") if k.strip()]
                        for sub_kw in sub_keywords:
                            ris_lines.append(f"KW  -  {sub_kw}")
                    else:
                        ris_lines.append(f"KW  -  {val.strip()}")
                
    uid = item.get("uid")
    if uid:
        ris_lines.append(f"AN  - {uid}")
        
    ris_lines.append("ER  - ")
    return "\n".join(ris_lines) + "\n\n"

def main():
    # Slice the 18,000 list into chunks of 50 to maximize speed and efficiency
    chunk_size = 50
    chunks = [WOS_IDS[i:i + chunk_size] for i in range(0, len(WOS_IDS), chunk_size)]
    
    print(f"Starting optimized batch retrieval for {len(WOS_IDS)} IDs across {len(chunks)} calls...", flush=True)
    
    processed_uids = set()
    ris_output_content = ""
    
    for idx, chunk in enumerate(chunks, 1):
        print(f"[{idx}/{len(chunks)}] Fetching batch of {len(chunk)} items...", end="", flush=True)
        raw_hits = fetch_by_wos_ids_batch(chunk, API_KEY)
        print(f" -> Retrieved {len(raw_hits)} hits.", flush=True)
        
        for item in raw_hits:
            uid = item.get("uid")
            if uid and uid not in processed_uids:
                processed_uids.add(uid)
                ris_output_content += convert_to_ris_block(item)
                
        # Be polite to the API. 1 second per batch is fast but safe.
        time.sleep(1) 
        
    if ris_output_content:
        try:
            with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
                f.write(ris_output_content)
            print(f"\nSuccess! RIS file written cleanly with {len(processed_uids)} records.", flush=True)
        except OSError as e:
            print(f"\nFile write error: {e}", flush=True)
    else:
        print("\nNo records were parsed successfully.", flush=True)

if __name__ == "__main__":
    main()