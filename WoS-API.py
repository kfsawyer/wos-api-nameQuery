import time
import requests
import pandas as pd

# --- CONFIGURATION ---
API_KEY = "485e4a7c9d2a79e621258a3258802b209a7ad04c"
BASE_URL = "https://api.clarivate.com/apis/wos-starter/v1/documents"

# List of authors to query. 
# Note: WoS usually expects "Lastname F" or "Lastname, Firstname" format.
AUTHORS = [
    "Aubert, Ronald",
    "Baier, Rosa",
    "Balk, Ethan",
    "Barnett, Michael L.",
    "Belanger, Emmanuelle",
    "Bilinski, Alyssa",
    "Burke Bryant, Elizabeth",
    "Buxbaum, Jason",
    "Cameron, Elizabeth",
    "Clark, Melissa",
    "Couch, Elyse",
    "Moyo, Patience",
    "Feinberg, Emily",
    "Friedhoff, Stefanie",
    "Fuse Brown, Erin",
    "Gadbois, Emily",
    "Galarraga, Omar",
    "Gantenberg, Jason",
    "Geng, Fangli",
    "Gozalo, Pedro",
    "Haroon, Janjua",
    "Harrison, Jill",
    "Harvey, Michael",
    "Hayes, Kaleen",
    "James, Wilmot",
    "Kim, Daeho",
    "Kosar, Cyrus",
    "Lima, Julie",
    "Marr, Jeffrey",
    "McCreedy, Ellen",
    "Mehrotra, Ateev",
    "Meyers, David",
    "Mor, Vincent",
    "Murray, Roslyn",
    "Papanicolas, Irene",
    "Paul, Dakota",
    "Popp, Jonah",
    "Rahman, Momotazur",
    "Resnik, Linda",
    "Riester, Melissa",
    "Rivera-Hernandez, Maricruz",
    "Rivkees, Scott",
    "Rooke-Ley, Hayden",
    "Ryan, Andrew M.",
    "Saloner, Brendan",
    "Shireman, Theresa",
    "Silverstein, Michael",
    "Singh, Yashaswini",
    "Spencer, Craig A.",
    "Sullivan, Jennifer",
    "Tobin-Tyler, Elizabeth",
    "Trikalinos, Thomas",
    "Trivedi, Amal",
    "Trivedi, Nisha",
    "Whaley, Christopher",
    "White, Elizabeth M.",
    "Wilcock, Andrew",
    "Wilson, Ira B.",
    "Wouters, Olivier J."
]

PUBLICATION_YEAR = 2025
ORGANIZATION = "Brown University"
OUTPUT_FILE = "/Users/kelseysawyer/Desktop/Projects/code/WoS-API/brown_authors_publications_2025.xlsx"
# ---------------------

def fetch_wos_publications(author, api_key):
    """Queries the WoS Starter API for a specific author, year, and institution."""
    headers = {
        "X-ApiKey": api_key,
        "Accept": "application/json"
    }
    
    # Constructing the WoS advanced search query
    query = f'AU=("{author}") AND OG="{ORGANIZATION}" AND PY={PUBLICATION_YEAR}'
    
    params = {
        "q": query,
        "limit": 50,  # Max limit per page for Starter API is usually 50
        "page": 1
    }
    
    all_records = []
    
    while True:
        try:
            response = requests.get(BASE_URL, headers=headers, params=params)
            
            # Handle rate limiting gently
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
            
            # Check if there are more pages
            metadata = data.get("metadata", {})
            total_hits = metadata.get("total", 0)
            
            if len(all_records) >= total_hits:
                break
                
            params["page"] += 1
            time.sleep(0.5)  # Polite pause between pagination calls
            
        except requests.exceptions.RequestException as e:
            print(f"Error querying author {author}: {e}")
            break
            
    return all_records

def parse_records(hits, target_author):
    """Extracts specific fields from the JSON response safely."""
    parsed_list = []
    
    for item in hits:
        uid = item.get("uid", "")
        
        # Handle title safely (ensuring it's treated as a string)
        title_data = item.get("title", "No Title")
        title = title_data if isinstance(title_data, str) else str(title_data)
        
        # Extract Journal/Source name safely
        source = item.get("source", {})
        journal = "Unknown Journal"
        if isinstance(source, dict):
            # Change "title" to "sourceTitle"
            journal = source.get("sourceTitle", "Unknown Journal")
        elif isinstance(source, str):
            journal = source
            
        # --- BULLETPROOF DOI EXTRACTION ---
        doi = "N/A"
        if "doi" in item and item["doi"]:
            doi = item["doi"]
        else:
            identifiers = item.get("identifiers")
            if isinstance(identifiers, dict):
                # Handles dict format: {"doi": "10.xxx/xxx"}
                doi = identifiers.get("doi", "N/A")
            elif isinstance(identifiers, list):
                # Handles list format
                for i in identifiers:
                    if isinstance(i, dict) and i.get("type") == "doi":
                        doi = i.get("value", "N/A")
                        break
                    elif isinstance(i, str) and ("10." in i or "/" in i):
                        doi = i
                        break

        # --- BULLETPROOF AUTHOR EXTRACTION ---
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
            "DOI": doi,
            "All Authors": formatted_authors,
            "Year": PUBLICATION_YEAR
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
        
        # NOTE: We now deduplicate by BOTH Author AND UID. 
        # This ensures that if two Brown authors on your list co-authored a paper, 
        # it will successfully show up in BOTH of their tabs!
        df.drop_duplicates(subset=["Target Author Query", "WoS UID"], inplace=True)
        
        print("\nWriting data to Excel tabs...", flush=True)
        
        # Open the Excel Writer
        with pd.ExcelWriter(OUTPUT_FILE, engine='openpyxl') as writer:
            for author in AUTHORS:
                # Filter the master dataframe for just this author
                author_df = df[df["Target Author Query"] == author]
                
                if not author_df.empty:
                    # Clean up the author name because Excel tabs can't exceed 31 chars
                    # and can't contain special characters like /, \, ?, *, :
                    tab_name = author.replace("*","").replace("/","").replace("\\","").replace("?","").replace(":","")
                    tab_name = tab_name[:31] 
                    
                    # Write this author's dataframe to their specific tab
                    author_df.to_excel(writer, sheet_name=tab_name, index=False)
        
        print(f"\nSuccess! Multi-tab Excel file saved as '{OUTPUT_FILE}'", flush=True)
    else:
        print("\nNo records found for the given criteria.", flush=True)

if __name__ == "__main__":
    main()