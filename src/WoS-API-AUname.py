import os
import time
import requests
import pandas as pd
from dotenv import load_dotenv

# Load variables from the .env file
load_dotenv()

# --- CONFIGURATION ---
#this needs a .env file with an API key specified - e.g. CLARIVATE_API_KEY=(your number)
API_KEY = os.getenv("CLARIVATE_API_KEY")
BASE_URL = "https://api.clarivate.com/apis/wos-starter/v1/documents"

if not API_KEY:
    raise ValueError("ERROR: CLARIVATE_API_KEY not found. Did you create your .env file?")

# Insert your list of author names here!
AUTHORS = [
    "Elwy, Anashua Rani",
    "Elwy, Rani",
    "Elwy, RA",
]
#Specify publication range if applicable
PUBLICATION_YEAR = "2020-2026"
#Specify Brown University if applicable. This will cut down on false results but could also exclude publications from newer hires from different organizations. 
ORGANIZATION = "Brown University"
#This is the filepath where the resulting spreadsheet will go. Change the spreadsheet name as desired.
OUTPUT_FILE = "/Users/kelseysawyer/Desktop/Projects/BioMed_Analytics/psychiatry-fix-2020-26.xlsx"
# ---------------------

def fetch_wos_publications(author, api_key):
    """Queries the WoS Starter API for a specific author, year range, and institution."""
    headers = {
        "X-ApiKey": api_key,
        "Accept": "application/json"
    }
    
    query = f'AU=("{author}") AND OG="{ORGANIZATION}" AND PY={PUBLICATION_YEAR}'
    
    params = {
        "q": query,
        "limit": 50,  
        "page": 1
    }
    
    all_records = []
    
    while True:
        try:
            response = requests.get(BASE_URL, headers=headers, params=params)
            
            if response.status_code == 429:
                print("Rate limit reached. Sleeping for 5 seconds...")
                time.sleep(5)
                continue
                
            response.raise_for_status()
            data = response.json()
            
            hits = data.get("hits", [])
            if not hits:
                break
                
            all_records.extend(hits)
            
            metadata = data.get("metadata", {})
            total_hits = metadata.get("total", 0)
            
            if len(all_records) >= total_hits:
                break
                
            params["page"] += 1
            time.sleep(0.5) 
            
        except requests.exceptions.RequestException as e:
            print(f"Error querying author {author}: {e}")
            break
            
    return all_records

def parse_records(hits, target_author):
    """Extracts base and enriched fields from the JSON response safely."""
    parsed_list = []
    
    for item in hits:
        uid = item.get("uid", "")
        
        # Base metadata
        title_data = item.get("title", "No Title")
        title = title_data if isinstance(title_data, str) else str(title_data)
        
        # Document Type
        doc_types = item.get("types", [])
        doc_type = ", ".join(doc_types) if isinstance(doc_types, list) else str(doc_types)
        
        # Times cited
        times_cited = 0
        citations_list = item.get("citations", [])
        if isinstance(citations_list, list):
            for citation_entry in citations_list:
                if isinstance(citation_entry, dict) and citation_entry.get("db") == "WOS":
                    times_cited = citation_entry.get("count", 0)
                    break
        
        # Keywords
        keywords_data = item.get("keywords", {}).get("authorKeywords", [])
        keywords = ", ".join(keywords_data) if isinstance(keywords_data, list) else ""

        # Journal / Source breakdowns
        source = item.get("source", {})
        journal = "Unknown Journal"
        pub_year = "N/A"
        volume = "N/A"
        issue = "N/A"
        pages = "N/A"
        issn = "N/A"
        
        if isinstance(source, dict):
            journal = source.get("sourceTitle", "Unknown Journal")
            pub_year = source.get("publishYear", "N/A")
            volume = source.get("volume", "N/A")
            issue = source.get("issue", "N/A")
            issn = source.get("issn", "N/A") if source.get("issn") else source.get("eissn", "N/A")
            
            pages_dict = source.get("pages", {})
            if isinstance(pages_dict, dict):
                pages = pages_dict.get("range", "N/A")
        elif isinstance(source, str):
            journal = source
            
        # --- DOI & PMID EXTRACTION ---
        doi = "N/A"
        pmid = "N/A"
        identifiers = item.get("identifiers")
        
        if "doi" in item and item["doi"]:
            doi = item["doi"]
            
        if isinstance(identifiers, dict):
            if doi == "N/A":
                doi = identifiers.get("doi", "N/A")
            pmid = identifiers.get("pmid", "N/A")
        elif isinstance(identifiers, list):
            for i in identifiers:
                if isinstance(i, dict):
                    if i.get("type") == "doi":
                        doi = i.get("value", "N/A")
                    elif i.get("type") == "pmid":
                        pmid = i.get("value", "N/A")

        # --- AUTHOR EXTRACTION ---
        formatted_authors = "Unknown"
        names = item.get("names", {})
        if isinstance(names, dict):
            authors_list = names.get("authors", [])
            if isinstance(authors_list, list):
                authors_parts = []
                for a in authors_list:
                    if isinstance(a, dict) and a.get("displayName"):
                        authors_parts.append(a.get("displayName"))
                    elif isinstance(a, str):
                        authors_parts.append(a)
                if authors_parts:
                    formatted_authors = ", ".join(authors_parts)
                    
        parsed_list.append({
            "Target Author Query": target_author,
            "WoS UID": uid,
            "Title": title,
            "Journal": journal,
            "Doc Type": doc_type,
            "Times Cited": times_cited,
            "DOI": doi,
            "PMID": pmid,
            "Volume": volume,
            "Issue": issue,
            "Pages": pages,
            "ISSN": issn,
            "All Authors": formatted_authors,
            "Author Keywords": keywords,
            "Year": pub_year
        })
        
    return parsed_list

def main():
    all_extracted_data = []
    print(f"Starting WoS Starter API query for {len(AUTHORS)} authors...", flush=True)
    
    for author in AUTHORS:
        print(f"Fetching data for: {author}...", flush=True)
        raw_hits = fetch_wos_publications(author, API_KEY)
        print(f"-> Found {len(raw_hits)} publications.", flush=True)
        
        if raw_hits:
            parsed_data = parse_records(raw_hits, author)
            all_extracted_data.extend(parsed_data)
            
        time.sleep(1)
        
    if all_extracted_data:
        df = pd.DataFrame(all_extracted_data)
        df.drop_duplicates(subset=["Target Author Query", "WoS UID"], inplace=True)
        
        print("\nWriting data to Excel tabs...", flush=True)
        
        with pd.ExcelWriter(OUTPUT_FILE, engine='openpyxl') as writer:
            for author in AUTHORS:
                author_df = df[df["Target Author Query"] == author]
                
                if not author_df.empty:
                    tab_name = author.replace("*","").replace("/","").replace("\\","").replace("?","").replace(":","")
                    tab_name = tab_name[:31] 
                    author_df.to_excel(writer, sheet_name=tab_name, index=False)
        
        print(f"\nSuccess! Multi-tab Excel file saved as '{OUTPUT_FILE}'", flush=True)
    else:
        print("\nNo records found for the given criteria.", flush=True)

if __name__ == "__main__":
    main()