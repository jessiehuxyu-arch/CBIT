import streamlit as st
import pandas as pd
import re
import json
from urllib.parse import quote_plus, urlparse, parse_qs, unquote
from html.parser import HTMLParser
from datetime import date

st.set_page_config(page_title="CBIT v0.8.0 | Campaign Budget Intelligence", page_icon="◈", layout="wide")

DEFAULT_BUDGET = 2_000_000
CATEGORIES = [
    "Media & Advertising", "Creator & Influencer Marketing", "Creative & Production",
    "Experiential & Events", "Partnerships", "Digital Products",
    "Research & Measurement", "Operations & Logistics", "Other"
]
COLUMNS = ["Category", "Activity", "Quantity", "Unit", "Fixed cost (USD)",
           "Variable unit cost (USD)", "Cost type", "Evidence status", "Source URL",
           "Cost rationale", "Calculation assumptions", "Research price candidates",
           "Detailed calculation", "Quantity rationale", "Model low (USD)", "Model base (USD)",
           "Model high (USD)", "Pricing model", "Source price unit", "Price validation note"]
EMPTY = pd.DataFrame(columns=COLUMNS)

# These are deliberately zero-priced templates. CBIT must not imply that these
# are market quotations. Users can enter researched prices or retain zero until sourced.
ACTIVITY_RULES = [
    {"keys":["paid social", "social media advertising", "digital advertising", "media buying", "paid media"], "category":"Media & Advertising", "activity":"Paid social media advertising", "unit":"campaign month", "why":"Media spend is normally modelled from platform forecast, target impressions, CPM/CPC and campaign duration."},
    {"keys":["influencer", "creator", "kol", "key opinion leader"], "category":"Creator & Influencer Marketing", "activity":"Creator partnerships", "unit":"creator", "why":"Creator fees depend on audience size, engagement, deliverables, usage rights, exclusivity and market."},
    {"keys":["video", "photography", "film production", "content production", "reels"], "category":"Creative & Production", "activity":"Video / photography production", "unit":"video / package", "why":"Production costs depend on shoot days, crew, locations, editing, revisions, talent and usage rights."},
    {"keys":["ota", "online travel agency", "digital pass", "booking platform", "platform integration", "klook", "kkday"], "category":"Digital Products", "activity":"OTA / booking platform partnership", "unit":"platform", "why":"Separate integration/setup, commission, payment fees and ongoing platform costs; do not assume all apply."},
    {"keys":["rebate", "visitor incentive", "cashback", "overnight incentive", "subsidy"], "category":"Partnerships", "activity":"Visitor accommodation incentive", "unit":"eligible claim", "why":"Claims × subsidy per eligible claim. Confirm eligibility, claim cap, funding source and additionality."},
    {"keys":["event", "activation", "pop-up", "festival", "workshop", "guided tour"], "category":"Experiential & Events", "activity":"Experience / event activation", "unit":"event / tour", "why":"Separate venue, permits, staffing, production, insurance, guide fees and per-participant materials."},
    {"keys":["transport", "taxi", "shuttle", "transfer", "departure", "bus", "private hire"], "category":"Operations & Logistics", "activity":"Local transport service", "unit":"trip / vehicle-day", "why":"Build from actual fare/tariff or supplier quote, route distance, waiting time, tolls, operating hours and trip volume."},
    {"keys":["research", "survey", "evaluation", "measurement", "market study"], "category":"Research & Measurement", "activity":"Research / evaluation workstream", "unit":"study / respondent", "why":"Specify sample size, recruitment method, incentive, fieldwork, analysis and reporting."},
    {"keys":["pr", "public relations", "media relations", "press"], "category":"Media & Advertising", "activity":"PR / media relations", "unit":"campaign / activation", "why":"Scope agency retainer, media event, press materials, monitoring and campaign duration separately."},
    {"keys":["website", "landing page", "microsite", "digital itinerary"], "category":"Digital Products", "activity":"Website / digital itinerary", "unit":"site / month", "why":"Separate design/build, localisation, hosting, maintenance, analytics and content updates."},
    {"keys":["staff", "staffing", "campaign manager", "operations team", "coordination"], "category":"Operations & Logistics", "activity":"Campaign staffing and coordination", "unit":"staff-month", "why":"Staff-months × monthly loaded cost; clarify employment duration and overheads."},
    {"keys":["print", "brochure", "leaflet", "poster", "collateral", "merchandise", "souvenir"], "category":"Creative & Production", "activity":"Printed materials / merchandise", "unit":"copy / item", "why":"Separate artwork/setup from unit production, delivery, storage and wastage."},
    {"keys":["hotel", "accommodation", "resort", "hostel", "room night", "room-night"], "category":"Partnerships", "activity":"Accommodation partnership / room-night support", "unit":"room-night", "why":"Separate room rate, negotiated discount, subsidy and visitor-paid amount. Only the funded discount/subsidy is a programme cost."},
    {"keys":["itinerary", "route design", "personalised", "personalized", "translation", "korean-language"], "category":"Experiential & Events", "activity":"Itinerary development and localisation", "unit":"route / language", "why":"Include research, route testing, translation, design and updates."},
]


def init_state():
    defaults = {
        "budget": DEFAULT_BUDGET, "contingency": 10.0, "items": EMPTY.copy(),
        "proposal_rows": None, "proposal_text": "", "pending_mode": None,
        "research_results": {}, "budget_history": [], "proposal_counter": 0,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def money(x):
    return f"${float(x):,.2f}"


def normalise_frame(df):
    df = df.copy()
    for col in COLUMNS:
        if col not in df.columns:
            if col == "Quantity": df[col] = 0
            elif col in ["Fixed cost (USD)", "Variable unit cost (USD)"]: df[col] = 0.0
            else: df[col] = ""
    return df[COLUMNS]


def infer_campaign_scale(text, activity, unit):
    """Produce an editable planning quantity from explicit proposal details or transparent campaign defaults."""
    lower = text.lower()
    # Prefer quantities explicitly stated in the proposal when the unit is recognisable.
    explicit_patterns = {
        "creator": [r"(\d+)\s+(?:korean\s+)?(?:content\s+)?creators?", r"(\d+)\s+influencers?", r"(\d+)\s+kol"],
        "video / package": [r"(\d+)\s+(?:short[- ]form\s+)?videos?", r"(\d+)\s+reels?"],
        "staff-month": [r"(\d+)\s+(?:campaign\s+)?months?"],
        "respondent": [r"(\d[\d,]*)\s+respondents?", r"sample\s+(?:size\s+)?(?:of\s+)?(\d[\d,]*)"],
        "copy / item": [r"(\d[\d,]*)\s+(?:copies|brochures|leaflets|items)"],
        "eligible claim": [r"(\d[\d,]*)\s+(?:eligible\s+)?claims?"],
        "platform": [r"(\d+)\s+platforms?"],
        "event / tour": [r"(\d+)\s+(?:events?|tours?|activations?)"],
    }
    for pattern in explicit_patterns.get(unit, []):
        m = re.search(pattern, lower)
        if m:
            value = int(m.group(1).replace(",", ""))
            if value > 0:
                return value, f"Proposal explicitly states {value} {unit}(s); quantity extracted from the submitted text."
    # Transparent defaults for a 12-month destination campaign. These are planning assumptions, not facts.
    defaults = {
        "Paid social media advertising": (12, "12 campaign months assumed for a 12-month campaign; adjust to the actual media flighting plan."),
        "Creator partnerships": (10, "10 creators assumed as an initial Korean-market seeding cohort; scale according to creator tiers and reach targets."),
        "Video / photography production": (6, "6 video/content packages assumed to support launch, itinerary themes and campaign refreshes."),
        "OTA / booking platform partnership": (2, "2 platform partners assumed for initial distribution; confirm actual commercial partners."),
        "Visitor accommodation incentive": (11700, "11,700 claims is a provisional maximum based on the previously discussed HK$4.68m pool ÷ HK$400 per claim; only use if that scheme remains in scope."),
        "Experience / event activation": (6, "6 activations/tours assumed across the 12-month campaign; refine against itinerary calendar."),
        "Local transport service": (60, "60 vehicle-days assumed for a limited pilot (e.g. 3 vehicles × 20 operating days); not a full-year service commitment."),
        "Research / evaluation workstream": (400, "400 respondents assumed as an initial planning sample; confirm research design and statistical requirements."),
        "PR / media relations": (2, "2 campaign waves assumed (launch and mid-campaign); agency retainer scope requires confirmation."),
        "Website / digital itinerary": (1, "1 landing page / itinerary hub assumed; hosting and maintenance should be costed separately by month."),
        "Campaign staffing and coordination": (12, "12 staff-months assumed for one full-time equivalent over a 12-month campaign; revise for actual staffing model."),
        "Printed materials / merchandise": (2000, "2,000 copies/items assumed for a pilot distribution run; confirm print specification and distribution plan."),
        "Accommodation partnership / room-night support": (500, "500 supported room-nights assumed as a pilot volume; do not treat the full room rate as subsidy cost."),
        "Itinerary development and localisation": (3, "3 core itineraries assumed for outdoor, wellness and culture-led interests; Korean localisation included in scope only if priced."),
    }
    return defaults.get(activity, (1, f"Provisional quantity of 1 {unit}; insufficient scale information in proposal. User review required."))


def fit_quantities_to_budget(frame, available_direct_budget):
    """Preserve fixed/project commitments; adjust variable volume only."""
    out=normalise_frame(frame).copy()
    qty=pd.to_numeric(out["Quantity"],errors="coerce").fillna(0).clip(lower=0)
    fixed=pd.to_numeric(out["Fixed cost (USD)"],errors="coerce").fillna(0).clip(lower=0)
    rates=pd.to_numeric(out["Variable unit cost (USD)"],errors="coerce").fillna(0).clip(lower=0)
    budget=max(0.0,float(available_direct_budget))
    fixed_total=float(fixed.sum())
    if fixed_total>budget:
        return out,0.0,"fixed_commitments_exceed_budget"
    active=qty>0
    def candidate(factor):
        q=qty.copy()
        q.loc[active]=(qty.loc[active]*factor).apply(lambda x:max(1,int(x)))
        return q,fixed_total+float((q*rates).sum())
    min_q,min_total=candidate(0.0)
    if min_total>budget:
        return out,0.0,"minimum_variable_scope_exceeds_budget"
    low,high=0.0,1.0; best=None
    for _ in range(60):
        mid=(low+high)/2; q,total=candidate(mid)
        if total<=budget: best=(q,total,mid); low=mid
        else: high=mid
    if best is None: return out,0.0,"minimum_variable_scope_exceeds_budget"
    q,total,factor=best
    out["Quantity"]=q.astype(int)
    out["Quantity rationale"]=out["Quantity rationale"].fillna("").astype(str)+(
        f" Budget fit: variable quantity scaled to {factor:.1%} of original. Fixed/project costs preserved; reducing fixed scope requires explicit deliverable redesign and revised price evidence.")
    out["Calculation assumptions"]=out["Calculation assumptions"].fillna("").astype(str)+(
        " Budget fit preserves fixed costs; no automatic supplier discount or fixed-cost percentage reduction assumed.")
    return out,factor,"variable_quantity_adjusted" if factor<1 else "already_fits"


# Explicit fixed/variable decomposition assumptions. These shares are planning
# heuristics applied to a research-derived activity total; they are NOT supplier quotes.
# They ensure setup/design/coordination work is not silently treated as variable spend.
FIXED_COST_SHARES = {
    "Paid social media advertising": 0.10,
    "Creator partnerships": 0.15,
    "Video / photography production": 0.30,
    "OTA / booking platform partnership": 0.25,
    "Visitor accommodation incentive": 0.05,
    "Experience / event activation": 0.25,
    "Local transport service": 0.15,
    "Research / evaluation workstream": 0.30,
    "PR / media relations": 0.20,
    "Website / digital itinerary": 0.65,
    "Campaign staffing and coordination": 0.10,
    "Printed materials / merchandise": 0.20,
    "Accommodation partnership / room-night support": 0.10,
    "Itinerary development and localisation": 0.55,
}

def split_estimate_into_fixed_and_variable(model, activity, quantity):
    """Split a research-derived activity total into one-off and volume-driven parts.

    The total benchmark is preserved. The split ratio is an explicit modelling
    assumption, not a claim that the source separately quoted setup costs.
    """
    share = FIXED_COST_SHARES.get(activity, 0.20)
    total_base = float(model["base"]) * max(float(quantity), 0.0)
    total_low = float(model["low"]) * max(float(quantity), 0.0)
    total_high = float(model["high"]) * max(float(quantity), 0.0)
    fixed = total_base * share
    variable_unit = float(model["base"]) * (1.0 - share)
    return {
        "fixed": round(fixed, 2),
        "variable_unit": round(variable_unit, 2),
        "fixed_share": share,
        "total_base": round(total_base, 2),
        "total_low": round(total_low, 2),
        "total_high": round(total_high, 2),
        "fixed_low": round(total_low * share, 2),
        "fixed_high": round(total_high * share, 2),
    }


def detect_activities(text):
    lower = text.lower()
    found = []
    for rule in ACTIVITY_RULES:
        matched = [k for k in rule["keys"] if k in lower]
        if not matched:
            continue
        quantity, quantity_rationale = infer_campaign_scale(text, rule["activity"], rule["unit"])
        found.append({
            "Category": rule["category"], "Activity": rule["activity"],
            "Quantity": quantity, "Unit": rule["unit"],
            "Fixed cost (USD)": 0.0, "Variable unit cost (USD)": 0.0,
            "Cost type": "Fixed + variable", "Evidence status": "Unpriced — research required",
            "Source URL": "", "Cost rationale": rule["why"],
            "Calculation assumptions": "Unit prices require research and review.",
            "Quantity rationale": quantity_rationale,
        })
    return found


def get_tavily_api_key():
    """Read Tavily key from Streamlit secrets or environment."""
    import os
    key = os.getenv("TAVILY_API_KEY", "").strip()
    if key:
        return key
    try:
        return str(st.secrets.get("TAVILY_API_KEY", "")).strip()
    except Exception:
        return ""



def get_openai_api_key():
    import os
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if key: return key
    try: return str(st.secrets.get("OPENAI_API_KEY", "")).strip()
    except Exception: return ""


def llm_proposal_review(proposal_text, market):
    """Optional semantic proposal review. LLM may suggest scope/quantities, never prices."""
    key = get_openai_api_key()
    if not key:
        return None, "OPENAI_API_KEY not configured; phrase-based activity detection used."
    try:
        import requests
        allowed = [r["activity"] for r in ACTIVITY_RULES]
        prompt = {"market": market, "allowed_activity_names": allowed,
                  "proposal": proposal_text,
                  "instructions": "Return JSON only. Identify relevant activities, explicit or reasoned provisional quantities, deliverables, strategic priority (essential/high/medium/low), pricing model and missing information. Do not invent prices. Distinguish facts from assumptions.",
                  "schema": {"activities":[{"activity":"exact allowed name","quantity":"integer or null","quantity_rationale":"string","deliverables":["string"],"priority":"essential/high/medium/low","pricing_model":"project/per-unit/per-day/per-month/CPM/CPC/commission/claim/mixed/unknown"}],"objectives":["string"],"risks_or_missing_information":["string"]}}
        resp = requests.post("https://api.openai.com/v1/chat/completions",
            headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"},
            json={"model":"gpt-4.1-mini","temperature":0.1,"response_format":{"type":"json_object"},
                  "messages":[{"role":"system","content":"You are a cautious commercial analyst. Use only proposal evidence; never invent prices or claim internet research."},
                              {"role":"user","content":json.dumps(prompt,ensure_ascii=False)}]},timeout=45)
        resp.raise_for_status()
        obj=json.loads(resp.json()["choices"][0]["message"]["content"])
        cleaned=[]
        for x in obj.get("activities",[]):
            if x.get("activity") in allowed:
                try: x["quantity"]=int(x["quantity"]) if x.get("quantity") is not None else None
                except Exception: x["quantity"]=None
                if x["quantity"] is not None and x["quantity"] < 0: x["quantity"]=None
                cleaned.append(x)
        obj["activities"]=cleaned
        return obj,None
    except Exception as e:
        return None,f"AI review unavailable; phrase-based fallback used ({e})."


def infer_price_unit(context):
    """Only assign a unit when the text explicitly states a rate basis."""
    c=(context or "").lower()
    patterns=[
        (r"\b(per|each|/)\s*(creator|influencer|kol)\b","creator"),
        (r"\b(per|each|/)\s*(post|reel|video|deliverable)\b","deliverable"),
        (r"\b(per|each|/)\s*(respondent|survey response|interview)\b","respondent"),
        (r"\b(per|each|/)\s*(vehicle.?day|car.?day)\b","vehicle-day"),
        (r"\b(per|each|/)\s*(trip|ride|journey|transfer)\b","trip"),
        (r"\b(per|each|/)\s*(hour|hr)\b","hour"),
        (r"\b(per|each|/)\s*(day|daily)\b","day"),
        (r"\b(per|each|/)\s*(month|monthly)\b","month"),
        (r"\b(per|each|/)\s*(night|room.?night)\b","room-night"),
        (r"\b(per|each|/)\s*(person|visitor|guest|pax|claim)\b","person"),
        (r"\b(per|each|/)\s*(platform|integration)\b","platform"),
        (r"\b(per|each|/)\s*(event|tour|activation)\b","event"),
        (r"\b(per|each|/)\s*(copy|copies|brochure|leaflet|item)\b","copy"),
        (r"\b(per|each|/)\s*(word)\b","word"),
        (r"\b(per|each|/)\s*(click)\b","click"),
        (r"\b(per\s*1,?000 impressions|cpm|thousand impressions)\b","CPM"),
        (r"\b(per\s*project|project fee|fixed project fee|one.?off project)\b","project"),
        (r"\b(set.?up fee|setup fee|implementation fee|one.?off fee)\b","setup"),
        (r"\b(monthly retainer|monthly salary)\b","month"),
        (r"\b(creator|influencer|kol)\s+(rate|fee)\b","creator"),
        (r"\b(video|post|reel)\s+(rate|fee)\b","deliverable")]
    for pat,unit in patterns:
        if re.search(pat,c): return unit
    return "source unit unclear"


def activity_expected_units(activity):
    return {
        "Paid social media advertising":{"month"},
        "Creator partnerships":{"creator","deliverable","project"},
        "Video / photography production":{"deliverable","day","project","setup"},
        "OTA / booking platform partnership":{"platform","project","month"},
        "Visitor accommodation incentive":{"person","room-night"},
        "Experience / event activation":{"event","person","project"},
        "Local transport service":{"trip","vehicle-day","hour","day"},
        "Research / evaluation workstream":{"respondent","project","day"},
        "PR / media relations":{"month","project","event"},
        "Website / digital itinerary":{"project","setup","month"},
        "Campaign staffing and coordination":{"month","day"},
        "Printed materials / merchandise":{"copy"},
        "Accommodation partnership / room-night support":{"room-night","person"},
        "Itinerary development and localisation":{"project","setup","route","word"}
    }.get(activity,set())


def source_date_note(context):
    years=re.findall(r"\b(?:202[0-9]|201[5-9])\b",context or "")
    return ", ".join(dict.fromkeys(years)) if years else "Date not identified"

def search_web(query, max_results=5):
    """Search with Tavily API. No HTML scraping and no fabricated fallback results."""
    api_key = get_tavily_api_key()
    if not api_key:
        return [], (
            "Tavily API key is not configured. Add TAVILY_API_KEY to Streamlit Cloud "
            "App settings → Secrets, then restart the app. No live search was performed."
        )
    try:
        import requests
        response = requests.post(
            "https://api.tavily.com/search",
            json={
                "api_key": api_key,
                "query": query,
                "search_depth": "advanced",
                "topic": "general",
                "max_results": max_results,
                "include_answer": False,
                "include_raw_content": True,
            },
            timeout=30,
        )
        if response.status_code == 401:
            return [], "Tavily rejected the API key (401). Check that TAVILY_API_KEY is valid."
        if response.status_code == 429:
            return [], "Tavily rate limit or usage quota reached (429). Check your API plan and usage."
        response.raise_for_status()
        payload = response.json()
        results = []
        for item in payload.get("results", []):
            url = str(item.get("url", "")).strip()
            if not url.startswith(("https://", "http://")):
                continue
            results.append({
                "title": str(item.get("title", "Untitled source")).strip(),
                "url": url,
                "snippet": str(item.get("content", "")).strip(),
            })
        if not results:
            return [], "Tavily returned no usable results for this query. Try a more specific or broader search."
        return results, None
    except requests.exceptions.Timeout:
        return [], "Tavily search timed out. Try again."
    except requests.exceptions.RequestException as e:
        return [], f"Tavily network/API error: {e}"
    except (ValueError, KeyError) as e:
        return [], f"Could not read Tavily response: {e}"



def extract_web_pages(urls):
    """Use Tavily Extract to retrieve page text for evidence review."""
    api_key = get_tavily_api_key()
    if not api_key:
        return [], "Tavily API key is not configured."
    urls = list(dict.fromkeys([u for u in urls if str(u).startswith(("https://", "http://"))]))[:3]
    if not urls:
        return [], "No valid source URLs to extract."
    try:
        import requests
        response = requests.post(
            "https://api.tavily.com/extract",
            json={"api_key": api_key, "urls": urls, "extract_depth": "advanced", "include_images": False},
            timeout=45,
        )
        if response.status_code == 401:
            return [], "Tavily rejected the API key (401)."
        if response.status_code == 429:
            return [], "Tavily usage limit reached (429)."
        response.raise_for_status()
        payload = response.json()
        pages = []
        for item in payload.get("results", []):
            pages.append({
                "url": str(item.get("url", "")),
                "raw_content": str(item.get("raw_content", ""))[:18000],
                "title": str(item.get("title", "")),
            })
        return pages, None
    except Exception as e:
        return [], f"Page extraction failed: {e}"


PRICE_PATTERN = re.compile(
    r"(?i)(?:HK\$|HKD\s?|US\$|USD\s?|\$|KRW\s?|₩\s?|\bHKD\b\s*|\bUSD\b\s*)"
    r"\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|"
    r"(?:\b\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?\s*(?:HKD|USD|KRW)\b|₩\s*\d{1,3}(?:,\d{3})*)"
)


def find_price_candidates(text):
    """Find currency-like strings with nearby context; candidates need human verification."""
    if not text:
        return []
    found = []
    for match in PRICE_PATTERN.finditer(text):
        start, end = match.span()
        context = re.sub(r"\s+", " ", text[max(0, start-130):min(len(text), end+150)]).strip()
        candidate = {"match": match.group(0).strip(), "context": context}
        if candidate not in found:
            found.append(candidate)
        if len(found) >= 12:
            break
    return found



# Transparent, research-informed modelling. FX rates are editable planning assumptions,
# not live FX quotes. Only currency amounts actually found in retrieved source text
# are used as benchmark inputs; the app never fabricates a source price.
FX_TO_USD = {"HKD": 1/7.80, "USD": 1.0, "KRW": 1/1350.0}

def parse_price_candidate(candidate):
    raw=str(candidate.get("match",candidate.get("price","")))
    context=str(candidate.get("context",""))
    m=re.search(r"\d+(?:\.\d+)?",raw.replace(",",""))
    if not m: return None
    amount=float(m.group(0)); upper=raw.upper()
    if "HK$" in upper or "HKD" in upper: currency="HKD"
    elif "US$" in upper or "USD" in upper or ("$" in raw and "HK$" not in raw): currency="USD"
    elif "₩" in raw or "KRW" in upper: currency="KRW"
    else: return None
    if amount<1 or amount>100000000: return None
    unit=infer_price_unit(context)
    return {"amount":amount,"currency":currency,"unit":unit,"usd":amount*FX_TO_USD[currency],
            "raw":raw,"context":context,"url":candidate.get("url",""),"date_note":source_date_note(context)}


def build_research_estimate(price_notes, activity, quantity=1):
    """Use only unit-compatible source candidates; do not apply arbitrary fixed/variable ratios."""
    parsed=[parse_price_candidate(x) for x in price_notes]
    parsed=[x for x in parsed if x]
    if not parsed: return None
    expected=activity_expected_units(activity)
    compatible=[x for x in parsed if x["unit"] in expected]
    if not compatible:
        return {"unmatched":parsed,"compatible":[],"unit":"unit mismatch",
                "calculation":"Currency-like amounts were found, but no source pricing unit matches this activity. No cost populated.",
                "assumptions":"Manual review required. A price with an incompatible or unclear unit must not be used as a unit cost."}
    counts={}
    for x in compatible: counts[x["unit"]]=counts.get(x["unit"],0)+1
    chosen=sorted(counts,key=lambda u:(-counts[u],u))[0]
    pool=[x for x in compatible if x["unit"]==chosen]
    vals=sorted(x["usd"] for x in pool); mid=len(vals)//2
    base=vals[mid] if len(vals)%2 else (vals[mid-1]+vals[mid])/2
    low,high=base*.8,base*1.2
    urls=list(dict.fromkeys(x["url"] for x in pool if x.get("url")))
    fx="; ".join(f"{c}: USD conversion assumption {r}" for c,r in FX_TO_USD.items())
    if chosen in {"project","setup"}:
        fixed,variable,cost_type=base,0.0,"Fixed"
        formula=f"Fixed project/setup fee = median of {len(pool)} compatible source candidate(s) = ${base:,.2f}. Not multiplied by quantity."
        model_low,model_base,model_high=low,base,high
    else:
        fixed,variable,cost_type=0.0,base,"Variable"
        formula=f"Variable rate = median of {len(pool)} compatible source candidate(s) = ${base:,.2f} per {chosen}. {quantity:g} × ${base:,.2f} = ${quantity*base:,.2f}."
        model_low,model_base,model_high=low*quantity,base*quantity,high*quantity
    dates=", ".join(sorted(set(x["date_note"] for x in pool)))
    return {"low":model_low,"base":model_base,"high":model_high,"unit":chosen,"urls":urls,
            "fixed":fixed,"variable_unit":variable,"cost_type":cost_type,"compatible":pool,
            "unmatched":[x for x in parsed if x not in pool],
            "calculation":formula+f" FX assumptions: {fx}. Date signals: {dates}.",
            "assumptions":"Source-derived candidate; not automatically a verified quotation. Unit matched but geography, date, scope, tax and supplier applicability still require human review. Low/high are ±20% sensitivity bands, not confidence intervals. "+fx}


def research_and_extract(activity, market="Hong Kong"):
    """Search, extract up to three pages, and surface price candidates without auto-verifying them."""
    results, err = research_activity(activity, market)
    if err or not results:
        return results, [], err
    pages, extract_error = extract_web_pages([r["url"] for r in results[:3]])
    return results, pages, extract_error

def research_activity(activity, market="Hong Kong"):
    """Search for public pricing evidence. Results are leads, never automatically verified prices."""
    query_map = {
        "Local transport service": "Hong Kong Lantau taxi fare official fare table private hire transfer price",
        "Accommodation partnership / room-night support": "Hong Kong hotel room rate official booking price accommodation",
        "Creator partnerships": "South Korea influencer marketing creator rate card pricing benchmark",
        "Video / photography production": "Hong Kong video production price rate card quotation",
        "Paid social media advertising": "South Korea digital advertising CPM CPC benchmark report",
        "OTA / booking platform partnership": "online travel agency commission rate hotel activity supplier official",
        "Experience / event activation": "Hong Kong guided tour event activation supplier price",
        "Research / evaluation workstream": "Hong Kong market research survey fieldwork cost price",
        "Itinerary development and localisation": "Korean translation rate per word Hong Kong pricing",
        "Website / digital itinerary": "Hong Kong website development price quotation",
        "Campaign staffing and coordination": "Hong Kong marketing project manager salary monthly salary statistics",
        "Printed materials / merchandise": "Hong Kong printing price brochure unit price",
        "PR / media relations": "Hong Kong public relations agency retainer fee pricing",
    }
    specific = query_map.get(activity, f"{activity} price rate card quotation {market}")
    return search_web(f"{specific} {market}", max_results=3)


init_state()
st.title("◈ CBIT")
st.caption("Campaign Budget Intelligence Tool · v0.8.0 · Evidence-aware costing and proposal intelligence")

with st.sidebar:
    st.header("Project settings")
    st.session_state.budget = st.number_input("Budget ceiling (USD)", min_value=0, step=50000, value=int(st.session_state.budget))
    st.session_state.contingency = st.slider("Contingency (%)", 0.0, 30.0, float(st.session_state.contingency), step=0.5)
    st.divider()
    st.markdown("**Project**")
    st.text_input("Campaign name", "Hong Kong Nature & Culture Overnight Conversion", key="campaign_name")
    st.text_input("Primary market", "South Korea", key="primary_market")
    st.caption("New budgets start empty. Prices are not invented: research leads and assumptions are labelled separately.")

items = normalise_frame(st.session_state["items"])
fixed_total = pd.to_numeric(items["Fixed cost (USD)"], errors="coerce").fillna(0).sum() if len(items) else 0
variable_total = (pd.to_numeric(items["Quantity"], errors="coerce").fillna(0) * pd.to_numeric(items["Variable unit cost (USD)"], errors="coerce").fillna(0)).sum() if len(items) else 0
direct = float(fixed_total + variable_total)
cont = direct * st.session_state.contingency / 100
estimated = direct + cont
remaining = st.session_state.budget - estimated
util = estimated / st.session_state.budget * 100 if st.session_state.budget else 0
m1, m2, m3, m4 = st.columns(4)
m1.metric("Estimated total", money(estimated), f"{st.session_state.contingency:.1f}% contingency")
m2.metric("Direct expenditure", money(direct))
m3.metric("Budget remaining", money(remaining), delta=f"{remaining:,.0f}", delta_color="normal" if remaining >= 0 else "inverse")
m4.metric("Budget utilisation", f"{util:.1f}%")
if len(items) == 0:
    st.info("Your budget is empty. Import a proposal or add cost items manually in Budget Builder.")
elif estimated > st.session_state.budget:
    st.error("Budget ceiling exceeded. Reduce or restructure planned activities.")
else:
    st.progress(min(max(util / 100, 0), 1), text=f"{util:.1f}% of budget allocated (including contingency)")

builder, library, scenario, proposal, guide = st.tabs(["Budget builder", "Cost library & research", "Scenarios", "Proposal intake", "Method & audit"])

with builder:
    st.subheader("Build your campaign budget")
    st.caption("Each line shows fixed setup cost plus quantity × variable unit cost. Nothing is preloaded.")
    if len(st.session_state["items"]) == 0:
        st.info("No budget items yet. Go to Proposal Intake to import a proposal, or add a line below.")
    edited = st.data_editor(normalise_frame(st.session_state["items"]), num_rows="dynamic", use_container_width=True,
        key="budget_editor_v07", column_config={
            "Category": st.column_config.SelectboxColumn(options=CATEGORIES, required=True),
            "Quantity": st.column_config.NumberColumn(min_value=0, step=1),
            "Fixed cost (USD)": st.column_config.NumberColumn(min_value=0, step=100),
            "Variable unit cost (USD)": st.column_config.NumberColumn(min_value=0, step=100),
            "Cost type": st.column_config.SelectboxColumn(options=["Fixed", "Per unit", "Per day", "Per month", "CPM", "CPC", "CPA", "Fixed + variable"]),
            "Evidence status": st.column_config.SelectboxColumn(options=["Verified", "Supplier quotation", "Market benchmark", "Research lead — verify price",  "Modelled estimate — benchmark-derived", "Provisional estimate — unit unclear",
                "Provisional estimate — unit-matched benchmark", "Research lead — price unit mismatch",
                "Assumption", "Unpriced — research required"]),
        })
    st.session_state["items"] = normalise_frame(edited)
    calc = normalise_frame(edited)
    calc["Fixed subtotal (USD)"] = pd.to_numeric(calc["Fixed cost (USD)"], errors="coerce").fillna(0)
    calc["Variable subtotal (USD)"] = pd.to_numeric(calc["Quantity"], errors="coerce").fillna(0) * pd.to_numeric(calc["Variable unit cost (USD)"], errors="coerce").fillna(0)
    calc["Total (USD)"] = calc["Fixed subtotal (USD)"] + calc["Variable subtotal (USD)"]
    c1, c2, c3 = st.columns(3)
    c1.metric("Fixed costs", money(calc["Fixed subtotal (USD)"].sum()))
    c2.metric("Variable costs", money(calc["Variable subtotal (USD)"].sum()))
    c3.metric("Direct costs", money(calc["Total (USD)"].sum()))
    st.subheader("Detailed calculation breakdown")
    if len(calc):
        for idx, row in calc.iterrows():
            fixed = float(row["Fixed cost (USD)"] or 0)
            qty = float(row["Quantity"] or 0)
            rate = float(row["Variable unit cost (USD)"] or 0)
            subtotal = fixed + qty * rate
            with st.expander(f"{row['Activity']} · {money(subtotal)}", expanded=False):
                st.write(f"**Step 1 — Fixed component:** {money(fixed)}")
                st.write(f"**Step 2 — Variable component:** {qty:g} {row['Unit']} × {money(rate)} per {row['Unit']} = {money(qty * rate)}")
                st.write(f"**Step 3 — Activity total:** {money(fixed)} + {money(qty * rate)} = **{money(subtotal)}**")
                st.write("**Cost rationale:** " + str(row["Cost rationale"]))
                st.write("**Quantity rationale:** " + str(row.get("Quantity rationale", "Not specified; user review required.")))
                st.write("**Assumptions:** " + str(row["Calculation assumptions"]))
                st.write("**Research price candidates:** " + str(row.get("Research price candidates", "")))
                st.write("**Detailed calculation:** " + str(row.get("Detailed calculation", "")))
                if str(row.get("Model base (USD)", "")) not in ("", "nan", "None"):
                    st.write(f"**Research-informed range (USD):** Low {money(float(row['Model low (USD)']))} · Base {money(float(row['Model base (USD)']))} · High {money(float(row['Model high (USD)']))}")
                st.write("**Evidence status:** " + str(row["Evidence status"]))
                if str(row["Source URL"]).strip(): st.markdown(f"**Source:** [{row['Source URL']}]({row['Source URL']})")
    if len(calc):
        cat = calc.assign(_total=calc["Total (USD)"]).groupby("Category", dropna=False)["_total"].sum().sort_values(ascending=False)
        st.subheader("Budget by category")
        st.bar_chart(cat)
        st.dataframe(cat.reset_index(name="Total (USD)"), use_container_width=True, hide_index=True)
    st.download_button("Download budget CSV", calc.to_csv(index=False).encode("utf-8-sig"), file_name="CBIT_v073_budget.csv", mime="text/csv")
    st.download_button("Download calculation & evidence register", calc.to_csv(index=False).encode("utf-8-sig"), file_name="CBIT_v073_audit_register.csv", mime="text/csv")

with library:
    st.subheader("Cost library and internet research")
    st.write("Search results are research leads. Open the source and verify the actual price, unit, date, scope and applicability before entering it as verified.")
    if not get_tavily_api_key():
        st.warning("Live search is not configured yet. Add TAVILY_API_KEY in Streamlit Cloud → Manage app → Settings → Secrets. See deployment instructions below.")
    with st.form("research_form_v06"):
        research_query = st.text_input("What cost do you need to research?", "Lantau taxi fare / private transport service")
        research_market = st.text_input("Market / location", "Lantau Island, Hong Kong")
        research_type = st.selectbox("Preferred evidence", ["Official tariff / government source", "Supplier price / quotation", "Published market benchmark", "Any reliable source"])
        submitted = st.form_submit_button("Search the internet")
    if submitted:
        query = f"{research_query} {research_market} {research_type} price fare tariff official"
        results, err = search_web(query)
        pages, extract_error = extract_web_pages([r["url"] for r in results[:3]]) if results else ([], None)
        enriched = []
        for r in results:
            page = next((p for p in pages if p.get("url") == r.get("url")), {})
            candidates = find_price_candidates(page.get("raw_content", ""))
            r["price_candidates"] = candidates
            enriched.append(r)
        st.session_state.research_results[research_query] = enriched
        if err: st.warning(f"Live search could not be completed in this deployment: {err}. You can still use the search link below.")
        elif extract_error: st.warning(extract_error)
        elif not results: st.warning("No search results were returned. Try a broader query.")
    if research_query in st.session_state.research_results:
        results = st.session_state.research_results[research_query]
        for r in results:
            st.markdown(f"**[{r['title']}]({r['url']})**")
            if r["snippet"]: st.caption(r["snippet"])
            for candidate in r.get("price_candidates", []):
                st.write(f"**Price candidate:** {candidate['match']}")
                st.caption(candidate["context"])
        st.caption("Price candidates are extracted from page text, not verified prices. Check currency, unit, date and scope on the original source.")
    st.markdown(f"[Open web search for this query](https://www.google.com/search?q={quote_plus(research_query + ' ' + research_market + ' price official')})")
    st.divider()
    st.subheader("Reusable cost library")
    template = pd.DataFrame([
        ["Taxi / private transport", "Per trip / vehicle-hour", "Lantau, Hong Kong", "", "", "", "HKD", "Official fare / supplier quote", "Route, distance, waiting, tolls, booking fee"],
        ["Creator partnership", "Per creator / deliverable", "South Korea", "", "", "", "USD", "Direct quote / rate card", "Audience, engagement, deliverables, usage rights"],
        ["Video production", "Per video / shoot day", "Hong Kong", "", "", "", "USD", "Supplier quotation", "Crew, location, edits, rights"],
        ["Hotel incentive", "Per eligible room-night / claim", "Hong Kong", "", "", "", "HKD", "Hotel quote / scheme rules", "Normal rate, discount, payer, claim cap"],
    ], columns=["Activity", "Pricing unit", "Market", "Low", "Base", "High", "Currency", "Evidence type", "Scope notes"])
    lib = st.data_editor(template, num_rows="dynamic", use_container_width=True, key="cost_library_v07")
    st.download_button("Download cost library", lib.to_csv(index=False).encode("utf-8-sig"), "CBIT_v07_cost_library.csv", "text/csv")

with scenario:
    st.subheader("Sensitivity analysis")
    st.caption("Multipliers are stress-test assumptions, not statistical confidence intervals.")
    low_factor = st.number_input("Low scenario multiplier", value=0.85, step=0.05)
    base_factor = st.number_input("Base scenario multiplier", value=1.0, step=0.05)
    high_factor = st.number_input("High scenario multiplier", value=1.20, step=0.05)
    rows = []
    for name, factor in [("Low", low_factor), ("Base", base_factor), ("High", high_factor)]:
        d = direct * factor
        c = d * st.session_state.contingency / 100
        total = d + c
        rows.append({"Scenario": name, "Direct cost": d, "Contingency": c, "Total": total,
                     "Budget remaining": st.session_state.budget - total, "Within cap": total <= st.session_state.budget})
    sdf = pd.DataFrame(rows)
    st.dataframe(sdf.style.format({"Direct cost":"${:,.2f}", "Contingency":"${:,.2f}", "Total":"${:,.2f}", "Budget remaining":"${:,.2f}"}), use_container_width=True)
    st.bar_chart(sdf.set_index("Scenario")["Total"])

with proposal:
    st.subheader("Proposal intake")
    st.info("CBIT v0.8 optionally uses an LLM to interpret proposal objectives, activities, deliverables and quantities (requires OPENAI_API_KEY). AI never supplies prices. Tavily candidates are checked for pricing-unit compatibility before cost modelling.")
    proposal_text = st.text_area("Paste your proposal / new ideas", height=240, key="proposal_text_v07",
        placeholder="Describe activities, target audience, partners, deliverables, timing and scale...")
    if st.button("Analyse proposal", type="primary", key="analyse_v07"):
        if not proposal_text.strip():
            st.warning("Paste a proposal first.")
        else:
            detected = detect_activities(proposal_text)
            llm_review, llm_error = llm_proposal_review(proposal_text, st.session_state.get("primary_market", "South Korea"))
            if llm_review:
                by_name={r["Activity"]:r for r in detected}
                for ai in llm_review.get("activities",[]):
                    name=ai["activity"]
                    if name in by_name:
                        row=by_name[name]
                        if ai.get("quantity") is not None: row["Quantity"]=ai["quantity"]
                        row["Quantity rationale"]=str(ai.get("quantity_rationale") or row.get("Quantity rationale",""))+" AI-assisted proposal interpretation; review before approval."
                        row["Pricing model"]=ai.get("pricing_model","unknown")
                        row["Cost rationale"] += "\\nDeliverables considered: "+"; ".join(ai.get("deliverables",[]))
                st.session_state["llm_objectives"]=llm_review.get("objectives",[])
                st.session_state["llm_missing_info"]=llm_review.get("risks_or_missing_information",[])
            elif llm_error:
                st.session_state["llm_status"]=llm_error
            # Automatically research each detected cost activity during proposal analysis.
            # Search results populate evidence leads, not assumed prices.
            research_errors = []
            for row in detected:
                research_market = "South Korea" if row["Activity"] in {"Creator partnerships", "Paid social media advertising"} else "Hong Kong"
                results, pages, err = research_and_extract(row["Activity"], research_market)
                if results:
                    row["Source URL"] = results[0]["url"]
                    row["Evidence status"] = "Research lead — verify price"
                    lead_notes = "\n".join(
                        f"{i+1}. {r['title']} — {r['snippet']} [Source: {r['url']}]"
                        for i, r in enumerate(results)
                    )
                    row["Cost rationale"] += "\n\nAutomatically retrieved research leads (inspect original sources; these are not verified quotes):\n" + lead_notes
                    price_notes = []
                    for page in pages:
                        candidates = find_price_candidates(page.get("raw_content", ""))
                        for candidate in candidates:
                            price_notes.append({"price": candidate["match"], "context": candidate["context"], "url": page["url"]})
                    if price_notes:
                        row["Research price candidates"] = "\n".join(
                            f"{p['price']} | {p['context']} | {p['url']}" for p in price_notes[:12]
                        )
                        model = build_research_estimate(price_notes, row["Activity"], row["Quantity"])
                        if model and model.get("compatible"):
                            row["Fixed cost (USD)"]=model["fixed"]
                            row["Variable unit cost (USD)"]=model["variable_unit"]
                            row["Cost type"]=model["cost_type"]
                            row["Evidence status"]="Provisional estimate — unit-matched benchmark"
                            row["Source URL"]="; ".join(model["urls"])
                            row["Source price unit"]=model["unit"]
                            row["Pricing model"]="Project/setup fee" if model["cost_type"]=="Fixed" else f"Per {model['unit']}"
                            row["Price validation note"]="Unit matched; verify source scope, date, geography, tax and applicability."
                            row["Model low (USD)"]=model["low"]
                            row["Model base (USD)"]=model["base"]
                            row["Model high (USD)"]=model["high"]
                            row["Detailed calculation"]=model["calculation"]
                            row["Calculation assumptions"]=model["assumptions"]
                            row["Cost rationale"] += "\\nNo generic fixed/variable percentage split is applied."
                        elif model:
                            row["Evidence status"]="Research lead — price unit mismatch"
                            row["Source price unit"]=" / ".join(sorted(set(x["unit"] for x in model.get("unmatched",[]))))
                            row["Price validation note"]="Price candidates found, but no compatible pricing unit; no cost populated."
                            row["Detailed calculation"]=model["calculation"]
                            row["Calculation assumptions"]=model["assumptions"]
                        else:
                            row["Detailed calculation"]="Source pages were found, but no usable currency-denominated price candidates could be parsed. No numeric estimate generated."
                    else:
                        row["Research price candidates"] = "No clear currency-denominated price found in extracted pages."
                        row["Detailed calculation"] = "Not calculable yet: no applicable unit price extracted. Define quantity and obtain a comparable price or quotation."
                    row["Calculation assumptions"] += " Extracted price candidates are unverified; do not treat as a quote or applicable unit price without checking the source page."
                elif err:
                    research_errors.append(f"{row['Activity']}: {err}")
            st.session_state.proposal_rows = normalise_frame(pd.DataFrame(detected)) if detected else EMPTY.copy()
            st.session_state.proposal_text = proposal_text
            st.session_state.auto_research_errors = research_errors
            st.session_state.proposal_counter += 1
            st.session_state.pending_mode = None
            if detected:
                researched = sum(1 for r in detected if r.get("Source URL"))
                modelled = sum(1 for r in detected if str(r.get("Evidence status", "")).startswith(("Modelled estimate", "Provisional estimate")))
                st.success(f"Detected {len(detected)} activities; retrieved research leads for {researched}; generated {modelled} provisional research-informed estimates where usable price data was found.")
                if st.session_state.get("auto_research_errors"):
                    st.warning("Some searches could not run: " + "; ".join(st.session_state.auto_research_errors))
            else: st.warning("No recognised activities found. Add cost lines manually in the draft table.")
    if st.session_state.proposal_rows is not None:
        if st.session_state.get("llm_objectives"):
            st.markdown("**AI-extracted objectives:** "+"; ".join(st.session_state["llm_objectives"]))
        if st.session_state.get("llm_missing_info"):
            st.warning("Information still needed: "+"; ".join(st.session_state["llm_missing_info"]))
        if st.session_state.get("llm_status"):
            st.caption(st.session_state["llm_status"])
        st.markdown("#### Review detected activities and enter sourced costs")
        draft = st.data_editor(normalise_frame(st.session_state.proposal_rows), num_rows="dynamic", use_container_width=True,
            key=f"proposal_draft_v06_{st.session_state.proposal_counter}", column_config={
                "Category": st.column_config.SelectboxColumn(options=CATEGORIES, required=True),
                "Quantity": st.column_config.NumberColumn(min_value=0, step=1),
                "Fixed cost (USD)": st.column_config.NumberColumn(min_value=0, step=100),
                "Variable unit cost (USD)": st.column_config.NumberColumn(min_value=0, step=100),
                "Evidence status": st.column_config.SelectboxColumn(options=["Verified", "Supplier quotation", "Market benchmark", "Research lead — verify price",  "Modelled estimate — benchmark-derived", "Provisional estimate — unit unclear",
                "Provisional estimate — unit-matched benchmark", "Research lead — price unit mismatch",
                "Assumption", "Unpriced — research required"]),
            })
        st.session_state.proposal_rows = normalise_frame(draft)
        d = normalise_frame(draft).copy()
        d["Fixed subtotal (USD)"] = pd.to_numeric(d["Fixed cost (USD)"], errors="coerce").fillna(0)
        d["Variable subtotal (USD)"] = pd.to_numeric(d["Quantity"], errors="coerce").fillna(0) * pd.to_numeric(d["Variable unit cost (USD)"], errors="coerce").fillna(0)
        d["Draft total (USD)"] = d["Fixed subtotal (USD)"] + d["Variable subtotal (USD)"]
        x, y, z = st.columns(3)
        x.metric("Fixed component", money(d["Fixed subtotal (USD)"].sum()))
        y.metric("Variable component", money(d["Variable subtotal (USD)"].sum()))
        z.metric("Draft total", money(d["Draft total (USD)"].sum()))
        st.dataframe(d[["Activity", "Quantity", "Unit", "Fixed subtotal (USD)", "Variable subtotal (USD)", "Draft total (USD)", "Evidence status"]], use_container_width=True, hide_index=True)
        st.markdown("#### Quantity planning and budget fit")
        st.caption("Quantities are now inferred from explicit proposal numbers where possible, otherwise from labelled 12-month campaign planning assumptions. They are editable and should be reviewed.")
        mode_for_fit = st.session_state.get("budget_update_mode_v07", "Replace the entire budget")
        current_for_fit = normalise_frame(st.session_state["items"])
        if mode_for_fit == "Add to the existing budget":
            existing_direct = float(pd.to_numeric(current_for_fit["Fixed cost (USD)"], errors="coerce").fillna(0).sum() + (pd.to_numeric(current_for_fit["Quantity"], errors="coerce").fillna(0) * pd.to_numeric(current_for_fit["Variable unit cost (USD)"], errors="coerce").fillna(0)).sum())
        elif mode_for_fit == "Replace selected categories":
            cats_for_fit = st.session_state.get("replace_categories_v07", [])
            kept_for_fit = current_for_fit[~current_for_fit["Category"].isin(cats_for_fit)]
            existing_direct = float(pd.to_numeric(kept_for_fit["Fixed cost (USD)"], errors="coerce").fillna(0).sum() + (pd.to_numeric(kept_for_fit["Quantity"], errors="coerce").fillna(0) * pd.to_numeric(kept_for_fit["Variable unit cost (USD)"], errors="coerce").fillna(0)).sum())
        else:
            existing_direct = 0.0
        direct_cap = st.session_state.budget / (1 + st.session_state.contingency / 100)
        available_for_draft = max(0.0, direct_cap - existing_direct)
        st.caption(f"Available direct-cost envelope for this draft: {money(available_for_draft)} after reserving {st.session_state.contingency:.1f}% contingency and accounting for the selected budget-update mode.")
        if st.button("Optimise project scope and quantities to fit budget", key="fit_scope_quantities_v075"):
            fitted, factor, status = fit_quantities_to_budget(draft, available_for_draft)
            st.session_state.proposal_rows = fitted
            if status == "fixed_commitments_exceed_budget":
                st.session_state.quantity_fit_note = ("Fixed/project commitments alone exceed the available direct budget. CBIT has not reduced them automatically. Re-scope deliverables and obtain a revised project/setup price.")
            elif status == "minimum_variable_scope_exceeds_budget":
                st.session_state.quantity_fit_note = ("Even the minimum one-unit footprint for the currently selected activities exceeds the available budget. CBIT has preserved the draft. Remove/defer lower-priority activities, reduce the unit-cost assumptions using better evidence, or increase the budget.")
            elif status == "variable_quantity_adjusted":
                st.session_state.quantity_fit_note = (f"Variable quantities adjusted to {factor:.1%} of their original scale. Fixed/project costs were preserved. To reduce fixed costs, edit deliverables and obtain a revised project/setup price; CBIT will not invent a supplier discount.")
            else:
                st.session_state.quantity_fit_note = "The current project scope and quantities already fit the available budget. No adjustment was needed."
            st.rerun()
        if st.session_state.get("quantity_fit_note"):
            st.info(st.session_state.quantity_fit_note)
        st.caption("CBIT now optimises two dimensions together: (1) fixed/setup scope and (2) variable delivery quantities. A reduced fixed component means a smaller setup/deliverable scope must be negotiated or designed; it does not imply an automatic supplier discount. Zero means not yet priced, not free.")
        st.markdown("#### How should this proposal change the existing budget?")
        mode = st.radio("Choose an update method", ["Replace the entire budget", "Replace selected categories", "Add to the existing budget"], key="budget_update_mode_v07")
        selected_categories = []
        if mode == "Replace selected categories":
            selected_categories = st.multiselect("Select existing categories to replace", CATEGORIES, key="replace_categories_v07")
            st.caption("Only existing rows in the selected categories will be removed. New proposal rows will then be added.")
        if st.button("Confirm budget update", type="primary", key="confirm_budget_update_v07"):
            current = normalise_frame(st.session_state["items"])
            st.session_state.budget_history.append(current.copy())
            if mode == "Replace the entire budget":
                updated = normalise_frame(draft)
            elif mode == "Replace selected categories":
                if not selected_categories:
                    st.error("Select at least one category to replace, or choose another update method.")
                    st.stop()
                kept = current[~current["Category"].isin(selected_categories)]
                updated = pd.concat([kept, normalise_frame(draft)], ignore_index=True)
            else:
                updated = pd.concat([current, normalise_frame(draft)], ignore_index=True)
            st.session_state["items"] = normalise_frame(updated)
            st.success(f"Budget updated: {len(updated)} line items. Open Budget Builder to review.")
            st.session_state.proposal_rows = None
            st.rerun()

with guide:
    st.subheader("Method, evidence and audit")
    st.markdown("""### v0.8.0 — evidence-aware costing
- Optional OpenAI API integration semantically reviews the proposal. It may suggest quantities and identify missing information, but it does not invent prices.
- Without OPENAI_API_KEY, phrase-based activity detection remains available.
- Currency amounts are not automatically treated as usable unit prices. The app attempts to identify the source pricing unit and checks it against the activity's expected units.
- Explicit project/setup fees are modelled as fixed only when source context identifies a project/setup fee. Per-unit prices are modelled as variable.
- The previous arbitrary fixed/variable percentage split is not applied to new imports.
- If source units are unclear or incompatible, costs remain unpriced.
- FX conversions remain fixed planning assumptions and must be checked before approval.

### Calculation method
For each activity:

**Fixed subtotal** = one-off setup / fixed charge

**Variable subtotal** = quantity × unit price

**Activity total** = fixed subtotal + variable subtotal

**Project total** = sum of activity totals + contingency

Each activity should specify what the quantity represents (e.g. trips, creators, room-nights, months or videos). Do not mix units in one line.

### Research price extraction (v0.7)
- CBIT searches the web, then uses Tavily Extract to retrieve text from up to three result pages per activity.
- It scans extracted text for currency-like amounts and stores surrounding context and source URLs as price candidates.
- Currency strings are not automatically accepted as a unit price: the user must verify unit, geography, date, tax, scope and whether the price is applicable.
- When no clear candidate is found, the cost remains zero and the app explains what information is missing.

### Research-informed predictive estimates (v0.7.1)

### Fixed/variable decomposition (v0.7.3)
- Where sources provide only a blended price, CBIT preserves the research-derived total and allocates an explicit activity-specific share to one-off setup/design/coordination versus variable delivery.
- This split is a planning heuristic, not a supplier-quoted breakdown. It is labelled in the calculation assumptions and must be reviewed.
- A source price is not treated as independently verifying the fixed/variable allocation.

### Quantity inference and budget fit (v0.7.2)
- CBIT first extracts explicit quantities from proposal text when a unit can be identified.
- Where quantities are absent, it applies visible, editable 12-month campaign planning assumptions by activity type. These are not facts or market data.
- The user can request a proportional quantity adjustment to fit the remaining direct-cost envelope after contingency and existing budget commitments.
- Quantity fitting reduces variable quantities only; it cannot solve a budget overrun caused by fixed costs alone. The user must review the suggested quantities and protect priority activities.
- When retrieved source pages contain currency-denominated price candidates, CBIT parses the amount and nearby context, converts currencies using visible fixed planning FX assumptions, and calculates the median as the base benchmark.
- Low/high sensitivity values are ±20% of the median. These are modelling bands, not statistical confidence intervals.
- Where source units are unclear or mixed, the estimate is explicitly labelled provisional. It must not be interpreted as a directly comparable unit price.
- The base benchmark populates the editable variable unit cost so the draft budget can be modelled. Users must review the source, unit and assumptions before confirming the budget.
- No estimate is generated if no usable currency price candidate is found. The system does not fabricate a price merely to fill a cell.

### Evidence classification
- **Verified:** price and scope checked against an authoritative published source.
- **Supplier quotation:** written quote for a reasonably comparable scope.
- **Market benchmark:** published comparable market data, not a quote for this project.
- **Research lead — verify price:** a search result was found, but the original page and applicable price have not yet been verified.
- **Assumption:** planning estimate with explicit rationale; not verified.
- **Unpriced — research required:** no price has been entered; zero is not a claim that the activity is free.

### Configure live internet research
1. Create a Tavily API key from https://tavily.com/ (check its current pricing and usage limits).
2. In Streamlit Cloud, open **Manage app → Settings → Secrets**.
3. Add the following secret (replace the placeholder with your actual key):

```toml
TAVILY_API_KEY = "your_actual_api_key"\nOPENAI_API_KEY = "your_actual_openai_api_key"
```

4. Save the secret and reboot the app. Keep the key private; do not paste it into the Python source or GitHub.

### Important limitations
- Proposal extraction uses phrase matching, not semantic AI; it may miss activities or match context incorrectly.
- Live search is best-effort and may be blocked by the hosting environment. Search results are leads, not proof that a price applies.
- The user must inspect the original source, record the exact price and unit, and assess comparability.
- Do not count the full hotel room rate as a subsidy cost unless the programme actually pays the full rate. Separate visitor payment, hotel discount and government contribution.
- Check for double counting across hotel discounts, visitor rebates, OTA promotions and partner contributions.
- No ROI or visitor uplift is inferred from cost estimates alone.""")
    if st.session_state.budget_history:
        st.subheader("Recent budget history")
        st.caption(f"{len(st.session_state.budget_history)} previous budget snapshot(s) stored during this session.")
        if st.button("Undo last confirmed budget update", key="undo_v07"):
            st.session_state["items"] = st.session_state.budget_history.pop()
            st.success("Previous budget restored.")
            st.rerun()

st.divider()
st.caption("CBIT v0.8.0 · Prototype · Live research requires Tavily; semantic proposal review additionally requires OpenAI API access. Search results are leads; verify prices, scope, date, market and unit before approval.")
