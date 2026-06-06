import os
import asyncio
import httpx  # Faster than requests for async
import uvicorn
import diskcache as dc
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()
app = FastAPI()

# Cache results for 6 hours so you don't waste API credits
cache = dc.Cache("search_cache")

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

SERPAPI_KEY = os.getenv("SERPAPI_KEY")
GG_KEY = os.getenv("GLOBALGIVING_API_KEY")

async def fetch_serpapi(query: str):
    # Check cache first
    cache_key = f"serp_{query}"
    if cache_key in cache:
        return cache[cache_key]

    url = "https://serpapi.com/search"
    params = {"engine": "google", "q": f"{query} scholarship 2026", "api_key": SERPAPI_KEY, "num": 6}
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(url, params=params, timeout=10)
            data = response.json()
            results = [{
                "id": f"serp-{r.get('position')}",
                "title": r.get("title"),
                "organization": r.get("source", "Global"),
                "location": "International",
                "link": r.get("link"),
                "snippet": r.get("snippet")
            } for r in data.get("organic_results", [])]
            
            cache.set(cache_key, results, expire=21600) # Save for 6 hours
            return results
        except: return []

async def fetch_gg(query: str):
    cache_key = f"gg_{query}"
    if cache_key in cache: return cache[cache_key]

    url = "https://api.globalgiving.org/api/public/projectservice/all/projects/active"
    params = {"api_key": GG_KEY, "q": query}
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(url, params=params, headers={"Accept": "application/json"})
            data = response.json()
            projects = data.get('projects', {}).get('project', [])
            if isinstance(projects, dict): projects = [projects]
            
            results = [{
                "id": f"gg-{p.get('id')}",
                "title": p.get('title'),
                "organization": p.get('organization', {}).get('name'),
                "location": p.get('country'),
                "link": p.get('projectLink')
            } for p in projects[:3]]
            
            cache.set(cache_key, results, expire=21600)
            return results
        except: return []

@app.get("/api/all-opportunities")
async def get_opportunities(
    q: str = Query("computer science"), 
    type: str = Query("scholarship")
):
    # 1. Map 'type' to professional search intent
    # This ensures "IT" or "CS" searches return the right LEVEL of results
    if type == "job":
        # Targeted at entry-level career roles
        search_suffix = "junior associate entry level job hiring 2026"
    elif type == "internship":
        # Targeted at student/fresh graduate roles
        search_suffix = "summer internship 2026 for students"
    elif type == "scholarship":
        # Targeted at fully funded education
        search_suffix = "fully funded international scholarship 2026 2027"
    else:
        search_suffix = "opportunities 2026"

    # 2. Build the Final Query
    # Example: "Data Science" + "summer internship 2026 for students"
    full_query = f"{q} {search_suffix}"
    
    print(f"🚀 Broad Tech Search: {full_query}")

    # 3. Fetch from our optimized SerpApi & GlobalGiving logic
    # (Using the async gather we set up earlier for speed)
    serp_task = fetch_serpapi(full_query)
    gg_task = fetch_gg(q) 
    
    results = await asyncio.gather(serp_task, gg_task)
    flat_results = [item for sublist in results for item in sublist]
    
    return flat_results

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)