import streamlit as st
import pandas as pd
import re
import json
from urllib.parse import quote_plus, urlparse, parse_qs, unquote
from html.parser import HTMLParser
from datetime import date

st.set_page_config(page_title="CBIT v1.0.1 | Final Competition Release", page_icon="◈", layout="wide")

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
           "Model high (USD)", "Pricing model", "Source price unit", "Price validation note",
           "Scope validation", "Commercial relevance", "Strategic priority", "Scope adjustment guidance"]
EMPTY = pd.DataFrame(columns=COLUMNS)

COST_MODELS = {
    "Paid social media advertising": [("Media spend", "impressions", "CPM (USD per 1,000 impressions)"), ("Creative adaptation", "deliverables", "USD per deliverable")],
    "Creator partnerships": [("Creator fee", "creators", "USD per creator"), ("Content deliverables", "deliverables", "USD per deliverable"), ("Usage rights / whitelisting", "months", "USD per month")],
    "Video / photography production": [("Pre-production", "project", "USD per project"), ("Shoot crew and equipment", "shoot days", "USD per day"), ("Editing and post-production", "videos", "USD per video"), ("Usage rights", "project", "USD per project")],
    "OTA / booking platform partnership": [("Integration / setup", "platforms", "USD per platform"), ("Commission", "bookings", "USD per booking"), ("Payment / transaction fees", "transactions", "USD per transaction")],
    "Visitor accommodation incentive": [("Eligible visitor claims", "claims", "USD subsidy per claim")],
    "Experience / event activation": [("Event setup / venue / permits", "events", "USD per event"), ("Guides and staffing", "staff-days", "USD per staff-day"), ("Participant materials", "participants", "USD per participant")],
    "Local transport service": [("Vehicle hire", "vehicle-days", "USD per vehicle-day"), ("Transfers / trips", "trips", "USD per trip"), ("Tolls / parking", "days", "USD per day")],
    "Research / evaluation workstream": [("Research design", "projects", "USD per project"), ("Recruitment / respondent incentives", "respondents", "USD per respondent"), ("Fieldwork", "fieldwork days", "USD per day"), ("Analysis and reporting", "projects", "USD per project")],
    "PR / media relations": [("Agency retainer", "contract months", "USD per month"), ("Press event / activation", "events", "USD per event"), ("Monitoring / reporting", "months", "USD per month")],
    "Website / digital itinerary": [("Design and development", "projects", "USD per project"), ("Hosting", "months", "USD per month"), ("Maintenance / updates", "months", "USD per month")],
    "Campaign staffing and coordination": [("Loaded personnel cost", "staff-months", "USD per staff-month")],
    "Printed materials / merchandise": [("Artwork / setup", "batches", "USD per batch"), ("Printing", "copies", "USD per copy"), ("Delivery / storage", "deliveries", "USD per delivery")],
    "Accommodation partnership / room-night support": [("Negotiated partner contribution only", "supported room-nights", "USD funded contribution per room-night")],
    "Itinerary development and localisation": [("Research and route design", "routes", "USD per route"), ("Route testing", "routes", "USD per tested route"), ("Translation / localisation", "words", "USD per word"), ("Design and updates", "routes", "USD per route")],
}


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
    if "Strategic priority" in df.columns:
        missing_priority = df["Strategic priority"].astype(str).str.strip().isin(["", "nan", "None"])
        for idx in df.index[missing_priority]:
            df.at[idx, "Strategic priority"] = priority_for(df.at[idx, "Activity"])[0]
            df.at[idx, "Scope adjustment guidance"] = priority_for(df.at[idx, "Activity"])[1]
    return df[COLUMNS]


PRIORITY_DEFAULTS = {
    "Visitor accommodation incentive": ("Essential", "Protect eligibility rules and claim value; adjust claim cap only with a revised policy decision."),
    "Experience / event activation": ("Essential", "Protect the core experience; reduce event count or simplify production only after checking itinerary coverage."),
    "Local transport service": ("Essential", "Protect safety-critical access; reduce operating days/routes only after access and service review."),
    "Campaign staffing and coordination": ("Essential", "Protect minimum operational, safeguarding and partner-management capacity."),
    "Research / evaluation workstream": ("Important", "Preserve minimum evaluation design; consider a smaller sample or staged fieldwork with methodological review."),
    "Paid social media advertising": ("Important", "Adjust market mix, flighting and reach targets; protect conversion-focused activity."),
    "Creator partnerships": ("Important", "Reduce creator count or deliverables by tier; retain clear audience and usage-rights requirements."),
    "Video / photography production": ("Important", "Reduce shoot days or deliverable volume; do not assume the same package price for reduced scope."),
    "OTA / booking platform partnership": ("Important", "Prioritise one anchor distribution partner; renegotiate integration scope and commission basis."),
    "PR / media relations": ("Adjustable", "Reduce campaign waves or retainer duration; retain essential crisis and factual communications."),
    "Website / digital itinerary": ("Important", "Use a minimum viable landing page and existing booking platforms; defer non-essential features."),
    "Printed materials / merchandise": ("Adjustable", "Reduce print quantity and use digital distribution where accessible."),
    "Itinerary development and localisation": ("Important", "Launch fewer well-tested routes first; defer additional language versions if necessary."),
    "Accommodation partnership / room-night support": ("Adjustable", "Do not add a separate subsidy unless it is distinct from the visitor incentive and supported by an agreement."),
}


def priority_for(activity):
    return PRIORITY_DEFAULTS.get(activity, ("Important", "Review deliverables and protect the minimum viable campaign outcome."))


def priority_cut_plan(frame, direct_budget_limit):
    """Illustrative variable-cost reduction plan; never invents fixed-cost discounts."""
    data = normalise_frame(frame).copy()
    for col in ["Quantity", "Fixed cost (USD)", "Variable unit cost (USD)"]:
        data[col] = pd.to_numeric(data[col], errors="coerce").fillna(0).clip(lower=0)
    data["Priority"] = data.apply(lambda r: str(r.get("Strategic priority") or priority_for(r.get("Activity", ""))[0]), axis=1)
    data["Base direct cost (USD)"] = data["Fixed cost (USD)"] + data["Quantity"] * data["Variable unit cost (USD)"]
    current = float(data["Base direct cost (USD)"].sum())
    gap = max(0.0, current - max(0.0, float(direct_budget_limit)))
    data["Proposed quantity reduction"] = 0
    data["Indicative saving (USD)"] = 0.0
    # Reductions are considered in this order; essential is only touched after other tiers.
    for tier in ["Adjustable", "Important", "Essential"]:
        for idx, row in data[data["Priority"] == tier].sort_values("Base direct cost (USD)", ascending=False).iterrows():
            if gap <= 0:
                break
            rate = float(row["Variable unit cost (USD)"])
            qty = int(row["Quantity"])
            if rate <= 0 or qty <= 0:
                continue
            reducible = max(0, qty - (1 if tier == "Essential" else 0))
            if reducible <= 0:
                continue
            units = min(reducible, int((gap + rate - 1e-9) // rate))
            if units <= 0:
                units = 1 if rate >= gap and reducible > 0 else 0
            units = min(units, reducible)
            saving = units * rate
            data.at[idx, "Proposed quantity reduction"] = units
            data.at[idx, "Indicative saving (USD)"] = saving
            gap = max(0.0, gap - saving)
    data["Proposed quantity (not applied)"] = (data["Quantity"] - data["Proposed quantity reduction"]).clip(lower=0)
    data["Post-adjustment direct cost (USD)"] = data["Fixed cost (USD)"] + data["Proposed quantity (not applied)"] * data["Variable unit cost (USD)"]
    return data, current, float(data["Indicative saving (USD)"].sum()), max(0.0, gap)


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



# Editable planning allowances used when live research does not yield a comparable
# price. These are campaign-planning allocations, NOT supplier quotes or market
# benchmarks. They are deliberately transparent and can be overwritten by users.
# The figures below reflect an illustrative $1.79m direct-cost planning envelope;
# 10% contingency brings the total to approximately $1.969m against the $2m cap.
PLANNING_ALLOWANCES = {
    "Paid social media advertising": {"fixed": 0.0, "variable": 50000.0, "basis": "12 campaign months × $50,000 monthly media allowance = $600,000."},
    "Creator partnerships": {"fixed": 0.0, "variable": 7000.0, "basis": "10 creators × $7,000 per creator planning allowance = $70,000."},
    "Video / photography production": {"fixed": 30000.0, "variable": 10000.0, "basis": "$30,000 pre-production/setup allowance + 6 packages × $10,000 = $90,000."},
    "OTA / booking platform partnership": {"fixed": 15000.0, "variable": 5000.0, "basis": "$15,000 setup allowance + 2 platforms × $5,000 planning allowance = $25,000."},
    "Visitor accommodation incentive": {"fixed": 0.0, "variable": 400.0/7.8, "basis": "HK$400 per eligible claim converted at an editable planning FX assumption of HK$7.80/USD; 11,700 claims imply approximately US$600,000."},
    "Experience / event activation": {"fixed": 28000.0, "variable": 12000.0, "basis": "$28,000 event programme setup + 6 activations × $12,000 = $100,000."},
    "Local transport service": {"fixed": 0.0, "variable": 666.67, "basis": "60 vehicle-days × $666.67 per vehicle-day planning allowance = approximately $40,000."},
    "Research / evaluation workstream": {"fixed": 30000.0, "variable": 150.0, "basis": "$30,000 study design/reporting allowance + 400 respondents × $150 recruitment/fieldwork allowance = $90,000."},
    "PR / media relations": {"fixed": 0.0, "variable": 25000.0, "basis": "2 campaign waves × $25,000 per-wave planning allowance = $50,000; not a monthly retainer quote."},
    "Website / digital itinerary": {"fixed": 25000.0, "variable": 5000.0, "basis": "$25,000 build allowance + $5,000 launch/content integration allowance."},
    "Campaign staffing and coordination": {"fixed": 0.0, "variable": 5000.0, "basis": "12 staff-months × $5,000 fully-loaded planning allowance = $60,000."},
    "Printed materials / merchandise": {"fixed": 0.0, "variable": 5.0, "basis": "2,000 copies × $5.00 per-copy planning allowance = $10,000; print specification and delivery to verify."},
    # Separate hotel partnership subsidy is intentionally not assumed: the visitor
    # incentive is already modelled above. Enter a rate only if a distinct negotiated
    # partner contribution is actually part of the proposal.
    "Accommodation partnership / room-night support": {"fixed": 0.0, "variable": 0.0, "basis": "Not separately budgeted. Do not duplicate the visitor claim incentive; add a cost only for a distinct, documented partner contribution."},
    "Itinerary development and localisation": {"fixed": 0.0, "variable": 8333.33, "basis": "3 routes × $8,333.33 route-development planning allowance = approximately $25,000."},
}

def apply_planning_allowance(row):
    """Populate editable non-zero planning allowances when no comparable price exists."""
    activity = row.get("Activity", "")
    allowance = PLANNING_ALLOWANCES.get(activity)
    if not allowance:
        return row
    current_fixed = pd.to_numeric(pd.Series([row.get("Fixed cost (USD)", 0)]), errors="coerce").fillna(0).iloc[0]
    current_variable = pd.to_numeric(pd.Series([row.get("Variable unit cost (USD)", 0)]), errors="coerce").fillna(0).iloc[0]
    if float(current_fixed) > 0 or float(current_variable) > 0:
        return row
    row["Fixed cost (USD)"] = float(allowance["fixed"])
    row["Variable unit cost (USD)"] = float(allowance["variable"])
    q = max(float(pd.to_numeric(pd.Series([row.get("Quantity", 0)]), errors="coerce").fillna(0).iloc[0]), 0.0)
    total = float(allowance["fixed"]) + q * float(allowance["variable"])
    row["Cost type"] = "Fixed + variable" if allowance["fixed"] and allowance["variable"] else ("Fixed" if allowance["fixed"] else "Variable")
    if total == 0:
        row["Evidence status"] = "Not budgeted — no separate contribution assumed"
    else:
        row["Evidence status"] = "Planning assumption — not a quotation"
    row["Model low (USD)"] = total * 0.8
    row["Model base (USD)"] = total
    row["Model high (USD)"] = total * 1.2
    row["Pricing model"] = "Fixed + quantity-based planning allowance"
    row["Price validation note"] = "Illustrative planning allowance only; not sourced, quoted or verified. Replace with researched benchmark or supplier quotation."
    row["Scope validation"] = "User review required — planning assumption" if total else "Not applicable — intentionally excluded"
    row["Commercial relevance"] = allowance["basis"]
    row["Detailed calculation"] = f"Fixed allowance ${allowance['fixed']:,.2f} + quantity {q:g} × unit allowance ${allowance['variable']:,.2f} = ${total:,.2f}."
    row["Calculation assumptions"] = allowance["basis"] + " This is an editable planning allowance used only because no comparable research price was available. It must not be described as a supplier quote or verified market price."
    row["Cost rationale"] = str(row.get("Cost rationale", "")) + "\nPlanning allowance populated to prevent missing research from appearing as a zero-cost activity. Validate against supplier quotes or reliable local benchmarks."
    return row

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
            "Strategic priority": priority_for(rule["activity"])[0],
            "Scope adjustment guidance": priority_for(rule["activity"])[1],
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
        (r"\b(per project|project fee|fixed project fee|one[- ]off project fee)\b","project"),
        (r"\b(set[- ]?up fee|implementation fee|one[- ]off fee)\b","setup"),
        (r"\b(monthly retainer|monthly salary)\b","month"),
        (r"\b(creator|influencer|kol)\s+(rate|fee)\b","creator"),
        (r"\b(video|post|reel)\s+(rate|fee)\b","deliverable")]
    for pat,unit in patterns:
        if re.search(pat,c): return unit
    return "source unit unclear"


def activity_expected_units(activity):
    # Units must match the quantity shown in the budget row. Related but different
    # units (e.g. event vs attendee, creator vs deliverable) are NOT interchangeable.
    return {
        "Paid social media advertising": {"CPM", "click", "month", "project", "setup"},
        "Creator partnerships": {"creator", "project", "setup"},
        "Video / photography production": {"deliverable", "day", "project", "setup"},
        "OTA / booking platform partnership": {"platform", "project", "setup", "month"},
        "Visitor accommodation incentive": {"claim"},
        "Experience / event activation": {"event", "project", "setup"},
        "Local transport service": {"trip", "vehicle-day", "hour", "day", "project"},
        "Research / evaluation workstream": {"respondent", "project", "day"},
        "PR / media relations": {"project", "event"},
        "Website / digital itinerary": {"project", "setup", "month"},
        "Campaign staffing and coordination": {"month", "day"},
        "Printed materials / merchandise": {"copy", "batch", "project", "setup"},
        "Accommodation partnership / room-night support": {"room-night"},
        "Itinerary development and localisation": {"project", "setup", "route"}
    }.get(activity, set())


def quantity_unit_matches(activity, price_unit):
    expected = activity_expected_units(activity)
    return price_unit in expected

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


def validate_candidate_scope(candidate, activity):
    """Check whether a currency candidate plausibly prices the activity itself.

    This is a conservative text-screening rule, not a substitute for opening and
    reviewing the source. It deliberately rejects prices that are merely adjacent
    to the activity (e.g. hotel room rates as subsidy costs).
    """
    c=(candidate.get("context","") or "").lower()
    u=candidate.get("unit", "source unit unclear")
    reasons=[]
    if activity == "Creator partnerships":
        if not re.search(r"creator|influencer|kol|brand collaboration",c): reasons.append("Source context does not identify creator/influencer services")
        if not re.search(r"rate|cost|price|paid|collaboration|average|fee",c): reasons.append("No clear commercial price context")
        if re.search(r"global|worldwide|international",c): reasons.append("Geography is global rather than South Korea-specific")
    elif activity == "Video / photography production":
        if not re.search(r"video|film|production|filming|editing|photograph",c): reasons.append("Source does not clearly price production services")
        if u == "project" and not re.search(r"project fee|per project|fixed project fee|one[- ]off project fee",c): reasons.append("Generic project wording is not an explicit project-fee basis")
    elif activity == "PR / media relations":
        if u == "month": reasons.append("Monthly retainer cannot be multiplied by campaign-wave quantity; enter contract months or obtain a per-wave quote")
        if not re.search(r"public relations|media relations|pr agency|retainer",c): reasons.append("Source does not clearly identify PR/media-relations services")
    elif activity in {"Visitor accommodation incentive", "Accommodation partnership / room-night support"}:
        # Fail closed: room prices are not programme costs. Only explicit funded
        # contributions, rebates or negotiated discounts can pass this screen.
        transaction_terms = re.search(r"subsid(?:y|ies)|rebate|incentive payment|funded contribution|programme contribution|negotiated discount|discount contribution|reimburs(?:e|ement|ed|ing)", c)
        hotel_rate_terms = re.search(r"room rate|room only|hotel rate|average.{0,20}hotel|hotel prices?|accommodation prices?|price per night|nightly rate", c)
        if activity == "Visitor accommodation incentive" and u != "claim":
            reasons.append("Visitor incentive must be priced per eligible claim, not per room-night")
        if activity == "Accommodation partnership / room-night support":
            if not transaction_terms:
                reasons.append("No explicit funded partnership contribution, negotiated discount or reimbursement is stated; ordinary accommodation prices are not programme costs")
            if hotel_rate_terms and not transaction_terms:
                reasons.append("Published hotel room rate is not the tourism programme's funded contribution")
            if u == "room-night" and not re.search(r"per (?:supported )?room[- ]night|per occupied room[- ]night|per redeemed room[- ]night", c):
                reasons.append("Room-night contribution basis is not explicit")
    elif activity == "Itinerary development and localisation":
        if re.search(r"translation rate|per word|translation economics|translate",c) and not re.search(r"itinerary development|route design|route development|destination research",c):
            reasons.append("Translation pricing does not price itinerary/route development")
        if u == "project" and not re.search(r"itinerary|route design|route development",c): reasons.append("Project fee is not demonstrably for itinerary development")
    elif activity == "Printed materials / merchandise":
        if re.search(r"batch|100 copies|500 copies|1,000 copies|1000 copies|quantity",c) and u != "copy":
            reasons.append("Tier/batch price cannot be treated as a per-copy unit price")
    elif activity == "Research / evaluation workstream":
        if u == "respondent" and not re.search(r"per respondent|per interview|per survey response",c): reasons.append("Respondent unit is not explicit")
        if u == "project" and not re.search(r"research project|market research|survey project|evaluation project",c): reasons.append("Project scope is not clearly research/evaluation")
    elif activity == "Paid social media advertising":
        if u == "CPM" and not re.search(r"cpm|per 1,?000 impressions|thousand impressions",c): reasons.append("CPM basis not explicit")
        if re.search(r"youtube|rpm",c) and not re.search(r"advertiser|ad buyer|media buying|advertising CPM",c): reasons.append("Creator monetisation/RPM is not an advertiser media-buying rate")
    elif activity == "OTA / booking platform partnership":
        if u == "room-night": reasons.append("Hotel room price is not an OTA integration or commission cost")
        if not re.search(r"ota|online travel agency|booking platform|commission|integration",c): reasons.append("Source does not clearly price OTA/platform services")
    elif activity == "Experience / event activation":
        if u == "person": reasons.append("Per-person tour price is not an event activation cost; separate attendee and event costs")
    elif activity == "Campaign staffing and coordination":
        if u == "month" and not re.search(r"salary|pay|monthly|per month",c): reasons.append("Monthly employment-cost basis is unclear")
    if reasons:
        return "Reject for automatic costing", "; ".join(reasons)
    # Global/third-party reference prices can be useful but should never be promoted
    # to comparable local market benchmarks without further evidence.
    if activity == "Creator partnerships" and re.search(r"global|worldwide|international",c):
        return "Indicative only", "Global marketplace reference; not a South Korea-specific rate card. Human review required."
    return "Plausible scope — verify", "Activity and pricing context appear related; verify exact deliverables, geography, date, tax and commercial conditions."


def build_research_estimate(price_notes, activity, quantity=1):
    """Strictly match source pricing basis to the budget row's quantity unit.

    Never convert a per-person price into per-event, a room-night rate into a
    visitor claim, or a deliverable fee into a creator fee. Project prices remain
    project-level fixed costs. CPM requires an impression volume, not months.
    """
    parsed = [parse_price_candidate(x) for x in price_notes]
    parsed = [x for x in parsed if x]
    if not parsed:
        return None
    scope_checked=[]
    for x in parsed:
        scope_status, scope_note = validate_candidate_scope(x, activity)
        x["scope_status"]=scope_status
        x["scope_note"]=scope_note
        if quantity_unit_matches(activity, x["unit"]) and scope_status != "Reject for automatic costing":
            scope_checked.append(x)
    compatible = scope_checked
    # CPM is a valid pricing model for paid media, but it cannot be costed from
    # campaign-month quantity. Require a separate impression target.
    if activity == "Paid social media advertising":
        compatible = [x for x in compatible if x["unit"] in {"project", "setup", "month"}]
    if not compatible:
        units = sorted(set(x["unit"] for x in parsed))
        return {"unmatched": parsed, "compatible": [], "unit": "unit mismatch",
                "calculation": ("Prices were found, but none matches the budget quantity unit. "
                    f"Budget unit for this activity is not interchangeable with source units: {', '.join(units)}. "
                    "No cost populated. Add a separate quantity driver (e.g. attendees, impressions, claims, deliverables) or obtain a matching quote."),
                "assumptions": "Strict unit validation: no automatic conversion between related units. Human review required."}
    # Avoid letting multiple prices scraped from the same page dominate the median.
    unique = {}
    for x in compatible:
        key = (x.get("url") or "no-url", x["unit"])
        if key not in unique:
            unique[key] = x
    pool = list(unique.values())
    counts = {}
    for x in pool:
        counts[x["unit"]] = counts.get(x["unit"], 0) + 1
    chosen = sorted(counts, key=lambda u: (-counts[u], u))[0]
    pool = [x for x in pool if x["unit"] == chosen]
    vals = sorted(x["usd"] for x in pool)
    mid = len(vals)//2
    base = vals[mid] if len(vals)%2 else (vals[mid-1]+vals[mid])/2
    low, high = base*.8, base*1.2
    urls = list(dict.fromkeys(x["url"] for x in pool if x.get("url")))
    q = max(float(quantity or 0), 0)
    fx = "; ".join(f"{c}: USD conversion assumption {r}" for c,r in FX_TO_USD.items())
    if chosen in {"project", "setup"}:
        fixed, variable, cost_type = base, 0.0, "Fixed"
        formula = f"Project-level benchmark: median of {len(pool)} distinct source page(s) = ${base:,.2f}. Treated as one project/setup fee; quantity {q:g} is not multiplied."
        model_low, model_base, model_high = low, base, high
    else:
        fixed, variable, cost_type = 0.0, base, "Variable"
        formula = f"Source rate = median of {len(pool)} distinct source page(s) = ${base:,.2f} per {chosen}. Displayed quantity = {q:g} {chosen}(s). Total = {q:g} × ${base:,.2f} = ${q*base:,.2f}."
        model_low, model_base, model_high = low*q, base*q, high*q
    dates = ", ".join(sorted(set(x["date_note"] for x in pool)))
    return {"low":model_low,"base":model_base,"high":model_high,"unit":chosen,"urls":urls,
            "fixed":fixed,"variable_unit":variable,"cost_type":cost_type,"compatible":pool,
            "unmatched":[x for x in parsed if x not in pool],
            "calculation":formula+f" FX assumptions: {fx}. Date signals: {dates}.",
            "assumptions":"Provisional benchmark, not a verified supplier quotation. Distinct source pages are deduplicated. Confirm scope, geography, date, tax, conditions and whether the price applies to this campaign. Low/high are ±20% sensitivity bands, not confidence intervals. " + fx}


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
st.caption("Campaign Budget Intelligence Tool · v1.0.0 · Competition edition · Costing, evidence register and budget diagnostics")

with st.sidebar:
    st.header("Project settings")
    st.session_state.budget = st.number_input("Budget ceiling (USD)", min_value=0, step=50000, value=int(st.session_state.budget))
    st.session_state.contingency = st.slider("Contingency (%)", 0.0, 30.0, float(st.session_state.contingency), step=0.5)
    st.divider()
    st.markdown("**Project**")
    st.text_input("Campaign name", "Hong Kong Nature & Culture Overnight Conversion", key="campaign_name")
    st.text_input("Primary market", "South Korea", key="primary_market")
    st.caption("New budgets start empty. Research-derived prices are preferred; when unavailable, editable planning allowances are clearly labelled as assumptions, never quotations.")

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

builder, model_tab, library, scenario, discount_tab, proposal, guide, competition = st.tabs(["Budget builder", "Activity cost model", "Cost library & research", "Scenarios", "Discount optimiser", "Proposal intake", "Method & audit", "Competition pack"])

with builder:
    st.subheader("Build your campaign budget")
    st.caption("Each line shows fixed setup cost plus quantity × variable unit cost. Nothing is preloaded.")
    if len(st.session_state["items"]) == 0:
        st.info("No budget items yet. Go to Proposal Intake to import a proposal, or add a line below.")
    edited = st.data_editor(normalise_frame(st.session_state["items"]), num_rows="dynamic", use_container_width=True,
        key="budget_editor_v07", column_config={
            "Category": st.column_config.SelectboxColumn(options=CATEGORIES, required=True),
            "Quantity": st.column_config.NumberColumn(min_value=0, step=1),
            "Strategic priority": st.column_config.SelectboxColumn(options=["Essential", "Important", "Adjustable"]),
            "Fixed cost (USD)": st.column_config.NumberColumn(min_value=0, step=100),
            "Variable unit cost (USD)": st.column_config.NumberColumn(min_value=0, step=100),
            "Cost type": st.column_config.SelectboxColumn(options=["Fixed", "Per unit", "Per day", "Per month", "CPM", "CPC", "CPA", "Fixed + variable"]),
            "Evidence status": st.column_config.SelectboxColumn(options=["Verified", "Supplier quotation", "Market benchmark", "Research lead — verify price",  "Modelled estimate — benchmark-derived", "Provisional estimate — unit unclear",
                "Provisional estimate — unit-matched benchmark", "Research lead — price unit mismatch",
                "Assumption", "Planning assumption — not a quotation", "Not budgeted — no separate contribution assumed", "Unpriced — research required"]),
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
    st.download_button("Download budget CSV", calc.to_csv(index=False).encode("utf-8-sig"), file_name="CBIT_v1_0_1_budget.csv", mime="text/csv")
    st.download_button("Download calculation & evidence register", calc.to_csv(index=False).encode("utf-8-sig"), file_name="CBIT_v1_0_1_audit_register.csv", mime="text/csv")

with model_tab:
    st.subheader("Activity-based costing")
    st.caption("Build an activity from its actual cost drivers. CBIT supplies component names and units, never invented prices. Enter sourced quantities and rates; blank/zero rates remain unpriced.")
    model_activity = st.selectbox("Choose activity", list(COST_MODELS.keys()), key="ab_model_activity")
    preset = COST_MODELS[model_activity]
    model_key = "ab_components_" + model_activity
    if model_key not in st.session_state:
        st.session_state[model_key] = pd.DataFrame([{"Cost component":n, "Quantity":1.0, "Unit":u, "Unit cost (USD)":0.0, "Evidence / source": ""} for n,u,_ in preset])
    st.markdown("**Cost components**")
    st.caption("The unit description is a reminder of the intended price basis. Change it only when you can explain the alternative basis in the evidence field.")
    comp = st.data_editor(st.session_state[model_key], num_rows="dynamic", use_container_width=True, key="ab_editor_"+model_activity, column_config={
        "Quantity": st.column_config.NumberColumn(min_value=0.0, step=1.0),
        "Unit cost (USD)": st.column_config.NumberColumn(min_value=0.0, step=50.0),
    })
    st.session_state[model_key] = comp
    comp = comp.copy()
    comp["Subtotal (USD)"] = pd.to_numeric(comp["Quantity"], errors="coerce").fillna(0) * pd.to_numeric(comp["Unit cost (USD)"], errors="coerce").fillna(0)
    model_total = float(comp["Subtotal (USD)"].sum())
    missing_rates = comp[(pd.to_numeric(comp["Quantity"], errors="coerce").fillna(0)>0) & (pd.to_numeric(comp["Unit cost (USD)"], errors="coerce").fillna(0)<=0)]
    a,b = st.columns(2)
    a.metric("Modelled activity cost", money(model_total))
    b.metric("Components awaiting prices", str(len(missing_rates)))
    st.dataframe(comp, use_container_width=True, hide_index=True)
    if len(missing_rates):
        st.warning("This activity is incomplete. Components with positive quantities and zero rates are unpriced; the displayed subtotal is not a complete activity estimate.")
    if st.button("Add / update this activity in Budget Builder", type="primary", key="add_activity_cost_model"):
        if model_total <= 0:
            st.error("No priced components to transfer yet. Enter at least one sourced or explicitly labelled planning-assumption rate. Missing components will remain visible as unpriced.")
        else:
            evidence_lines = []
            for _, r in comp.iterrows():
                if float(r.get("Quantity",0) or 0)>0:
                    evidence_lines.append(f"{r['Cost component']}: {r['Quantity']} × ${float(r['Unit cost (USD)']):,.2f} per {r['Unit']} = ${float(r['Subtotal (USD)']):,.2f}; evidence: {r.get('Evidence / source','')}")
            row = {c:"" for c in COLUMNS}
            missing_names = [str(r.get("Cost component", "Unnamed component")) for _, r in missing_rates.iterrows()]
            partial = len(missing_rates) > 0
            row.update({"Category": next((x["category"] for x in ACTIVITY_RULES if x["activity"]==model_activity), "Other"),
                "Activity":model_activity, "Quantity":1, "Unit":"activity total", "Fixed cost (USD)":model_total,
                "Variable unit cost (USD)":0, "Cost type":"Fixed", "Evidence status":"Partial estimate — components outstanding" if partial else "User-modelled — source review required",
                "Cost rationale":"Built from priced activity-level components. This is a partial subtotal, not a complete activity cost." if partial else "Built from explicit activity-level components; not automatically verified.",
                "Detailed calculation":"\n".join(evidence_lines) + ("\nUNPRICED COMPONENTS: " + ", ".join(missing_names) if partial else ""),
                "Calculation assumptions":"Component-based estimate. " + ("Partial subtotal only; outstanding components: " + ", ".join(missing_names) + ". Do not treat as full activity cost. " if partial else "") + "Confirm each source, scope, geography, date, tax and commercial terms.",
                "Price validation note":"Manually entered component rates; no automatic quote verification. Partial subtotal excludes unpriced components." if partial else "Manually entered component rates; no automatic quote verification.",
                "Scope validation":"Incomplete — components outstanding" if partial else "User must review each component", "Commercial relevance":"Component model distinguishes the economic cost drivers; evidence still requires human validation."})
            current = normalise_frame(st.session_state["items"])
            current = current[current["Activity"] != model_activity]
            st.session_state["items"] = normalise_frame(pd.concat([current, pd.DataFrame([row])], ignore_index=True))
            if partial:
                st.warning("Partial subtotal transferred. Missing components are listed in the calculation notes; do not present this as the complete activity cost.")
            else:
                st.success("Activity model transferred to Budget Builder. Review the line and evidence before using it in a proposal.")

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
    st.divider()
    st.markdown("#### Strategic scope protection")
    st.caption("If a scenario exceeds the cap, this diagnostic proposes reducing variable quantities in Adjustable activities first, then Important activities. Essential activities are protected until other options are exhausted. Fixed costs are never discounted automatically. Proposed quantities are advisory and are not applied to your budget.")
    direct_limit = float(st.session_state.budget) / (1 + float(st.session_state.contingency) / 100)
    cut_df, current_direct, indicative_saving, residual_gap = priority_cut_plan(st.session_state["items"], direct_limit)
    if current_direct <= direct_limit:
        st.success(f"Current direct costs ({money(current_direct)}) fit the direct-cost envelope ({money(direct_limit)}). No scope reduction is indicated.")
    else:
        st.warning(f"Direct costs exceed the available direct-cost envelope by {money(current_direct-direct_limit)}. The table proposes quantity adjustments only; review feasibility before adopting them.")
        st.metric("Indicative variable-cost savings", money(indicative_saving))
        if residual_gap > 0:
            st.error(f"A gap of {money(residual_gap)} remains after eligible quantity reductions. Fixed scope, unit prices or the budget must be reconsidered.")
        show_cols = ["Activity", "Strategic priority", "Quantity", "Proposed quantity reduction", "Proposed quantity (not applied)", "Indicative saving (USD)", "Scope adjustment guidance"]
        st.dataframe(cut_df[show_cols], use_container_width=True, hide_index=True)
        st.download_button("Download strategic scope adjustment plan", cut_df[show_cols].to_csv(index=False).encode("utf-8-sig"), file_name="CBIT_strategic_scope_adjustment_v1_0_1.csv", mime="text/csv")


with discount_tab:
    st.subheader("Discount optimisation engine")
    st.caption("Scenario-based decision support. Demand response is an explicit assumption unless calibrated with real booking data.")
    st.info("This module tests customer discount levels against estimated demand, room capacity, hotel contribution and the campaign's reimbursement budget. It does not claim to know the true demand curve without historical data or a controlled test.")

    d1, d2, d3 = st.columns(3)
    with d1:
        list_price = st.number_input("Original room price (HKD)", min_value=1.0, value=1200.0, step=50.0, key="disc_list_price")
        variable_cost = st.number_input("Hotel variable cost per occupied room (HKD)", min_value=0.0, value=350.0, step=25.0, key="disc_variable_cost")
        baseline_bookings = st.number_input("Expected bookings without campaign discount", min_value=0, value=500, step=25, key="disc_baseline_bookings")
    with d2:
        elasticity = st.number_input("Absolute price elasticity assumption", min_value=0.0, max_value=5.0, value=1.5, step=0.1, key="disc_elasticity")
        room_capacity = st.number_input("Maximum eligible room bookings", min_value=0, value=1000, step=25, key="disc_capacity")
        campaign_share = st.slider("Share of discount funded by campaign (%)", 0, 100, 50, 5, key="disc_campaign_share")
    with d3:
        campaign_cap = st.number_input("Maximum campaign discount support (HKD)", min_value=0.0, value=600000.0, step=25000.0, key="disc_campaign_cap")
        min_margin = st.slider("Minimum hotel contribution margin (%)", 0, 100, 15, 1, key="disc_min_margin")
        max_discount = st.slider("Maximum discount to test (%)", 5, 70, 60, 5, key="disc_max_discount")
        min_incremental_target = st.number_input("Minimum incremental bookings target", min_value=0, value=100, step=25, key="disc_min_incremental_target")

    st.markdown("#### Decision objective")
    decision_objective = st.selectbox(
        "What should ‘most suitable’ mean for this campaign?",
        [
            "Balanced: lowest subsidy per incremental booking",
            "Growth: highest number of incremental bookings",
            "Efficiency: highest incremental hotel contribution",
        ],
        help="The recommendation changes with the objective. All options must still meet the campaign cap, hotel margin floor and incremental-booking target."
    )

    st.markdown("#### Discount scenarios")
    discount_levels = list(range(0, int(max_discount) + 1, 5))
    rows = []
    baseline_q = min(float(baseline_bookings), float(room_capacity))
    baseline_contribution = baseline_q * (float(list_price) - float(variable_cost))
    for disc in discount_levels:
        rate = disc / 100
        customer_price = float(list_price) * (1 - rate)
        estimated_q = float(baseline_bookings) * ((customer_price / float(list_price)) ** (-float(elasticity))) if list_price > 0 and customer_price > 0 and baseline_bookings > 0 else 0.0
        bookings = min(estimated_q, float(room_capacity))
        incremental = max(0.0, bookings - baseline_q)
        discount_value = float(list_price) - customer_price
        total_discount_value = discount_value * bookings
        campaign_cost = total_discount_value * float(campaign_share) / 100
        hotel_realised_price = customer_price + discount_value * (float(campaign_share) / 100)
        hotel_contribution = bookings * (hotel_realised_price - float(variable_cost))
        contribution_margin = ((hotel_realised_price - float(variable_cost)) / hotel_realised_price * 100) if hotel_realised_price > 0 else 0.0
        incremental_contribution = hotel_contribution - baseline_contribution
        cost_per_incremental = campaign_cost / incremental if incremental > 0 else None
        rows.append({
            "Discount (%)": disc,
            "Customer price (HKD)": customer_price,
            "Estimated bookings": bookings,
            "Incremental bookings": incremental,
            "Campaign support (HKD)": campaign_cost,
            "Hotel contribution (HKD)": hotel_contribution,
            "Incremental hotel contribution (HKD)": incremental_contribution,
            "Hotel contribution margin (%)": contribution_margin,
            "Cost / incremental booking (HKD)": cost_per_incremental if cost_per_incremental is not None else float("nan"),
            "Within campaign cap": campaign_cost <= campaign_cap,
            "Meets margin floor": contribution_margin >= min_margin,
            "Meets booking target": incremental >= float(min_incremental_target),
        })
    discount_df = pd.DataFrame(rows)
    eligible = discount_df[
        (discount_df["Discount (%)"] > 0) & discount_df["Meets booking target"] &
        discount_df["Within campaign cap"] & discount_df["Meets margin floor"]
    ].copy()

    if len(eligible):
        if decision_objective.startswith("Growth"):
            recommended = eligible.sort_values(["Incremental bookings", "Cost / incremental booking (HKD)"], ascending=[False, True]).iloc[0]
        elif decision_objective.startswith("Efficiency"):
            recommended = eligible.sort_values(["Incremental hotel contribution (HKD)", "Cost / incremental booking (HKD)"], ascending=[False, True]).iloc[0]
        else:
            recommended = eligible.sort_values(["Cost / incremental booking (HKD)", "Incremental hotel contribution (HKD)"], ascending=[True, False]).iloc[0]

        st.markdown("### Recommended discount level")
        r1, r2, r3, r4 = st.columns(4)
        r1.metric("Recommended discount", f"{int(recommended['Discount (%)'])}%")
        r2.metric("Customer room price", f"HK${recommended['Customer price (HKD)']:,.0f}")
        r3.metric("Incremental bookings", f"{recommended['Incremental bookings']:,.0f}")
        r4.metric("Campaign support", f"HK${recommended['Campaign support (HKD)']:,.0f}")
        st.success(f"Recommended scenario: **{int(recommended['Discount (%)'])}% off**. It is the best tested option for the selected objective and satisfies all three constraints.")
        st.caption(f"Objective: {decision_objective}. Hotel contribution margin: {recommended['Hotel contribution margin (%)']:.1f}% · Cost per incremental booking: HK${recommended['Cost / incremental booking (HKD)']:,.0f} · Incremental hotel contribution: HK${recommended['Incremental hotel contribution (HKD)']:,.0f}.")
    else:
        recommended = None
        st.warning("No tested discount satisfies the campaign support cap, minimum hotel margin and incremental-booking target simultaneously. Do not force a recommendation: revise the assumptions, target or partner funding terms.")

    st.markdown("#### Feasibility at a glance")
    chart_df = discount_df.set_index("Discount (%)")[["Estimated bookings", "Incremental bookings"]]
    st.line_chart(chart_df, height=250)
    cost_chart = discount_df.set_index("Discount (%)")[["Campaign support (HKD)", "Incremental hotel contribution (HKD)"]]
    st.line_chart(cost_chart, height=250)

    st.markdown("#### Compare all tested discount levels")
    display_df = discount_df.copy()
    display_df["Decision status"] = display_df.apply(
        lambda r: "Recommended" if recommended is not None and int(r["Discount (%)"]) == int(recommended["Discount (%)"]) else ("Feasible" if r["Discount (%)"] > 0 and r["Meets booking target"] and r["Within campaign cap"] and r["Meets margin floor"] else "Not feasible"), axis=1
    )
    show_cols = ["Discount (%)", "Customer price (HKD)", "Estimated bookings", "Incremental bookings", "Campaign support (HKD)", "Hotel contribution margin (%)", "Cost / incremental booking (HKD)", "Decision status"]
    display_df = display_df[show_cols].copy()
    for col in ["Customer price (HKD)", "Campaign support (HKD)", "Cost / incremental booking (HKD)"]:
        display_df[col] = display_df[col].map(lambda x: "—" if pd.isna(x) else f"{x:,.0f}")
    for col in ["Estimated bookings", "Incremental bookings"]:
        display_df[col] = display_df[col].map(lambda x: f"{x:,.0f}")
    display_df["Hotel contribution margin (%)"] = display_df["Hotel contribution margin (%)"].map(lambda x: f"{x:.1f}%")
    st.dataframe(display_df, use_container_width=True, hide_index=True)
    st.download_button("Download discount scenario analysis (CSV)", discount_df.to_csv(index=False).encode("utf-8-sig"), file_name="CBIT_discount_scenarios.csv", mime="text/csv")

    st.markdown("#### How to interpret this recommendation")
    st.markdown(
        "- Demand is estimated with a constant-elasticity curve: bookings = baseline bookings × (discounted price / original price) ** (− elasticity).\n"
        "- Bookings are capped at eligible room capacity. Incremental bookings are measured against the no-discount baseline.\n"
        "- Campaign support = discount value × estimated bookings × campaign-funded share. The remaining discount burden is borne by the hotel/partner.\n"
        "- The recommended level is selected only from scenarios that meet the campaign support cap, hotel contribution-margin floor and incremental-booking target.\n"
        "- The chosen objective determines which feasible scenario is preferred; it is not a universal optimum."
    )
    st.caption("Model limitation: price elasticity is a user-entered assumption, not automatically estimated from observed bookings. Results are scenario analysis, not a verified forecast. Calibrate with historical hotel booking data or run an A/B test before committing subsidy funds.")

with proposal:
    st.subheader("Proposal intake")
    st.info("CBIT v0.8 optionally uses an LLM to interpret proposal objectives, activities, deliverables and quantities (requires OPENAI_API_KEY). AI never supplies prices. Tavily candidates are checked for pricing-unit compatibility and commercial-scope relevance before cost modelling.")
    proposal_text = st.text_area("Paste your proposal / new ideas", height=240, key="proposal_text_v07",
        placeholder="Describe activities, target audience, partners, deliverables, timing and scale...")
    if st.button("Analyse proposal", type="primary", key="analyse_v07"):
        if not proposal_text.strip():
            st.warning("Paste a proposal first.")
        else:
            detected = detect_activities(proposal_text)
            # Keep the user's existing non-zero estimate as a provisional carry-forward
            # when a fresh search cannot produce a comparable price. Re-analysis must
            # not silently erase previously entered work.
            previous_rows = normalise_frame(st.session_state.get("items", EMPTY.copy()))
            previous_by_activity = {}
            for _, old in previous_rows.iterrows():
                name = str(old.get("Activity", "")).strip()
                if name:
                    previous_by_activity[name] = old.to_dict()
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
                            row["Price validation note"]="Unit and basic scope screen passed; original source review remains mandatory."
                            scope_statuses = [x.get("scope_status", "") for x in model.get("compatible", [])]
                            scope_notes = [x.get("scope_note", "") for x in model.get("compatible", [])]
                            row["Scope validation"] = "; ".join(dict.fromkeys(scope_statuses))
                            row["Commercial relevance"] = " | ".join(dict.fromkeys(scope_notes))
                            if "Indicative only" in scope_statuses:
                                row["Evidence status"] = "Indicative benchmark — geography/scope mismatch"
                            row["Model low (USD)"]=model["low"]
                            row["Model base (USD)"]=model["base"]
                            row["Model high (USD)"]=model["high"]
                            row["Detailed calculation"]=model["calculation"]
                            row["Calculation assumptions"]=model["assumptions"]
                            row["Cost rationale"] += "\\nNo generic fixed/variable percentage split is applied."
                        elif model:
                            row["Evidence status"]="Research lead — price unit mismatch"
                            row["Source price unit"]=" / ".join(sorted(set(x["unit"] for x in model.get("unmatched",[]))))
                            row["Price validation note"]="Price candidates found, but no compatible unit and/or commercial scope; no cost populated."
                            rejected = [x for x in model.get("unmatched", []) if x.get("scope_status")=="Reject for automatic costing"]
                            row["Scope validation"] = "Rejected / not comparable" if rejected else "Unit mismatch"
                            row["Commercial relevance"] = " | ".join(dict.fromkeys(x.get("scope_note", "") for x in rejected))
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
            # Restore existing user-approved/edited cost inputs only where the new
            # research pass did not create a new estimate. Preserve the old source trail.
            for row in detected:
                old = previous_by_activity.get(row["Activity"])
                if old:
                    old_fixed = pd.to_numeric(pd.Series([old.get("Fixed cost (USD)", 0)]), errors="coerce").fillna(0).iloc[0]
                    old_rate = pd.to_numeric(pd.Series([old.get("Variable unit cost (USD)", 0)]), errors="coerce").fillna(0).iloc[0]
                    has_new_estimate = float(row.get("Fixed cost (USD)", 0) or 0) > 0 or float(row.get("Variable unit cost (USD)", 0) or 0) > 0
                    if not has_new_estimate and (float(old_fixed) > 0 or float(old_rate) > 0):
                        for col in ["Fixed cost (USD)", "Variable unit cost (USD)", "Cost type", "Source URL", "Cost rationale", "Calculation assumptions", "Research price candidates", "Detailed calculation", "Model low (USD)", "Model base (USD)", "Model high (USD)", "Pricing model", "Source price unit", "Price validation note", "Scope validation", "Commercial relevance"]:
                            if col in old and str(old.get(col, "")).strip() not in ("", "nan", "None"):
                                row[col] = old[col]
                        row["Evidence status"] = "Carried forward — review before approval"
                        row["Calculation assumptions"] = str(row.get("Calculation assumptions", "")) + " Previous non-zero user estimate retained because the new research pass found no replacement estimate. Reconfirm current price, scope and source before approval."
                        row["Price validation note"] = "Carried-forward estimate; not re-verified in this analysis run."
            # If no comparable research estimate or prior user estimate exists, populate
            # an explicit editable planning allowance. This fixes the zero-cost regression
            # while keeping assumptions distinct from quotations and verified benchmarks.
            detected = [apply_planning_allowance(row) for row in detected]
            st.session_state.proposal_rows = normalise_frame(pd.DataFrame(detected)) if detected else EMPTY.copy()
            st.session_state.proposal_text = proposal_text
            st.session_state.auto_research_errors = research_errors
            st.session_state.proposal_counter += 1
            st.session_state.pending_mode = None
            if detected:
                researched = sum(1 for r in detected if r.get("Source URL"))
                modelled = sum(1 for r in detected if str(r.get("Evidence status", "")).startswith(("Modelled estimate", "Provisional estimate")))
                st.success(f"Detected {len(detected)} activities; retrieved research leads for {researched}; generated {modelled} research-informed estimates; remaining activities received labelled planning allowances where available.")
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
                "Strategic priority": st.column_config.SelectboxColumn(options=["Essential", "Important", "Adjustable"]),
                "Fixed cost (USD)": st.column_config.NumberColumn(min_value=0, step=100),
                "Variable unit cost (USD)": st.column_config.NumberColumn(min_value=0, step=100),
                "Evidence status": st.column_config.SelectboxColumn(options=["Verified", "Supplier quotation", "Market benchmark", "Research lead — verify price",  "Modelled estimate — benchmark-derived", "Provisional estimate — unit unclear",
                "Provisional estimate — unit-matched benchmark", "Research lead — price unit mismatch",
                "Assumption", "Planning assumption — not a quotation", "Not budgeted — no separate contribution assumed", "Unpriced — research required"]),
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
    st.markdown("""### v0.8.4 — estimate recovery and partial costing
- Prevents proposal re-analysis from silently wiping previously entered non-zero estimates when new web research finds no comparable price.
- Allows transfer of a partial activity subtotal into Budget Builder, with all missing components explicitly listed. A partial subtotal is clearly labelled and must not be presented as a complete cost.
- Keeps zero distinct from missing information; no fabricated default market prices are introduced.

### v0.8.3 — activity-based costing and fail-closed validation
- Adds an Activity Cost Model tab with component-based templates for media, creators, video, OTA, visitor incentives, events, transport, research, PR, web, staffing, print, accommodation partnerships and itinerary development.
- No default market prices are invented. Component models can transfer a priced partial subtotal while clearly listing unpriced components; a partial subtotal is never labelled a complete activity cost.
- Proposal re-analysis preserves previous non-zero user estimates when the new research run cannot produce a replacement. Carried-forward values are clearly labelled and must be rechecked.
- Accommodation partnership prices now require explicit evidence of a funded contribution, negotiated discount or reimbursement; ordinary hotel room rates are rejected.
- A completed component model is transferred as one activity-level fixed total, with its component calculation retained in the audit trail.

### v0.8.2 — commercial scope validation
- Adds a second validation layer after unit matching: the extracted price context must also plausibly describe the activity being costed.
- Rejects hotel room-rate evidence as a visitor rebate or programme subsidy; rejects translation pricing as itinerary-development pricing; rejects monthly PR retainers when the budget quantity is campaign waves rather than months.
- Generic mentions of “project” no longer automatically establish a project-fee unit. The source must state an explicit project/setup fee basis.
- Global creator marketplace rates are labelled indicative only, not South Korea-specific market benchmarks.
- New export fields record scope validation and commercial relevance. A passed text screen is not a verified quotation; source inspection remains mandatory.

### v0.8.1 — evidence-aware costing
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


with competition:
    st.subheader("Competition-ready budget summary and strategic priorities")
    st.caption("A presentation and audit view of the current budget. All amounts are USD. Planning assumptions are not supplier quotations.")
    final_items = normalise_frame(st.session_state["items"]).copy()
    if final_items.empty:
        st.info("Import or build a budget before generating the competition summary.")
    else:
        final_items["Quantity"] = pd.to_numeric(final_items["Quantity"], errors="coerce").fillna(0)
        final_items["Fixed cost (USD)"] = pd.to_numeric(final_items["Fixed cost (USD)"], errors="coerce").fillna(0)
        final_items["Variable unit cost (USD)"] = pd.to_numeric(final_items["Variable unit cost (USD)"], errors="coerce").fillna(0)
        final_items["Fixed subtotal (USD)"] = final_items["Fixed cost (USD)"]
        final_items["Variable subtotal (USD)"] = final_items["Quantity"] * final_items["Variable unit cost (USD)"]
        final_items["Draft total (USD)"] = final_items["Fixed subtotal (USD)"] + final_items["Variable subtotal (USD)"]
        direct_total = float(final_items["Draft total (USD)"].sum())
        contingency_value = direct_total * float(st.session_state.contingency) / 100
        grand_total = direct_total + contingency_value
        outstanding = final_items[final_items["Evidence status"].astype(str).str.contains("Unpriced|Partial|Not budgeted", case=False, na=False)]
        assumptions = final_items[final_items["Evidence status"].astype(str).str.contains("assumption|modelled|provisional|carried forward", case=False, na=False)]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Direct costs", money(direct_total))
        c2.metric("Contingency", money(contingency_value))
        c3.metric("Total request", money(grand_total))
        c4.metric("Headroom", money(float(st.session_state.budget) - grand_total))
        if grand_total > float(st.session_state.budget):
            st.error("The current estimate exceeds the budget ceiling. Re-scope before presenting.")
        else:
            st.success(f"The current estimate is within the US${float(st.session_state.budget):,.0f} ceiling.")
        st.markdown("#### Cost by activity")
        summary_cols = ["Activity", "Strategic priority", "Quantity", "Unit", "Fixed subtotal (USD)", "Variable subtotal (USD)", "Draft total (USD)", "Evidence status"]
        st.dataframe(final_items[summary_cols], use_container_width=True, hide_index=True)
        st.markdown("#### Evidence and readiness checks")
        st.write(f"- Activities in budget: **{len(final_items)}**")
        st.write(f"- Activities carrying planning / provisional assumptions: **{len(assumptions)}**")
        st.write(f"- Activities unpriced, partially priced or intentionally excluded: **{len(outstanding)}**")
        if len(assumptions):
            st.warning("The budget includes planning assumptions. Do not describe these as supplier quotations or verified market prices.")
        if len(outstanding):
            st.warning("Some activities remain unpriced, partially priced or intentionally excluded. Disclose these limitations in the presentation.")
        st.markdown("#### Category allocation")
        category_summary = final_items.groupby("Category", dropna=False)["Draft total (USD)"].sum().sort_values(ascending=False).reset_index()
        st.dataframe(category_summary, use_container_width=True, hide_index=True)
        executive = final_items[["Category", "Activity", "Strategic priority", "Scope adjustment guidance", "Quantity", "Unit", "Fixed subtotal (USD)", "Variable subtotal (USD)", "Draft total (USD)", "Evidence status", "Cost rationale", "Calculation assumptions", "Source URL"]].copy()
        footer = pd.DataFrame([{"Category":"TOTAL", "Activity":"Direct cost subtotal", "Quantity":"", "Unit":"", "Fixed subtotal (USD)":float(final_items["Fixed subtotal (USD)"].sum()), "Variable subtotal (USD)":float(final_items["Variable subtotal (USD)"].sum()), "Draft total (USD)":direct_total, "Evidence status":"Before contingency"}])
        footer2 = pd.DataFrame([{"Category":"TOTAL", "Activity":"Contingency", "Quantity":"", "Unit":"", "Fixed subtotal (USD)":0, "Variable subtotal (USD)":0, "Draft total (USD)":contingency_value, "Evidence status":f"{st.session_state.contingency:.1f}% of direct costs"}])
        export = pd.concat([executive, footer, footer2], ignore_index=True)
        st.download_button("Download competition budget & assumptions register", export.to_csv(index=False).encode("utf-8-sig"), file_name="CBIT_competition_budget_v1_0_1.csv", mime="text/csv", type="primary")
        st.caption("Presentation rule: quote the total request only alongside the contingency rate and the number of activities still based on assumptions or incomplete evidence. Gross budget is not an ROI estimate.")

st.divider()
st.caption("CBIT v1.2.0 · Final competition release · Live research requires Tavily; semantic proposal review additionally requires OpenAI API access. Unit and scope screens are automated safeguards, not supplier verification. Inspect source prices, scope, date, market and conditions before approval.")
