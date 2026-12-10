import streamlit as st
import pandas as pd
import json
import re

st.set_page_config(page_title="CBIT | Campaign Budget Intelligence", page_icon="◈", layout="wide")

DEFAULT_BUDGET = 2_000_000
CATEGORIES = [
    "Media & Advertising", "Creator & Influencer Marketing", "Creative & Production",
    "Experiential & Events", "Partnerships", "Digital Products",
    "Research & Measurement", "Operations & Logistics", "Other"
]

# Existing starter activities retained; the cost model is expanded to separate
# fixed setup costs from variable unit costs.
STARTER = pd.DataFrame([
    {"Category":"Media & Advertising","Activity":"Paid social media campaign","Quantity":1,"Unit":"campaign","Fixed cost (USD)":250000,"Variable unit cost (USD)":0,"Cost type":"Fixed","Evidence / source":"Planning assumption — replace with sourced benchmark","Confidence":"Low","Cost rationale":"Campaign-level media allocation; validate against platform forecasts."},
    {"Category":"Creator & Influencer Marketing","Activity":"Creator partnerships","Quantity":12,"Unit":"creator","Fixed cost (USD)":0,"Variable unit cost (USD)":5000,"Cost type":"Per unit","Evidence / source":"Planning assumption — quote required","Confidence":"Low","Cost rationale":"Creator fee per contracted creator; deliverables and usage rights affect price."},
    {"Category":"Creative & Production","Activity":"Short-form video production","Quantity":8,"Unit":"video","Fixed cost (USD)":0,"Variable unit cost (USD)":10000,"Cost type":"Per unit","Evidence / source":"Planning assumption — quote required","Confidence":"Low","Cost rationale":"Production cost per video; crew, length, locations and revisions need scoping."},
    {"Category":"Experiential & Events","Activity":"Tourism activation / pop-up","Quantity":1,"Unit":"event","Fixed cost (USD)":150000,"Variable unit cost (USD)":0,"Cost type":"Fixed","Evidence / source":"Planning assumption — scope required","Confidence":"Low","Cost rationale":"One event-level package; venue, build, permits and staffing need quotes."},
    {"Category":"Research & Measurement","Activity":"Campaign evaluation","Quantity":1,"Unit":"study","Fixed cost (USD)":50000,"Variable unit cost (USD)":0,"Cost type":"Fixed","Evidence / source":"Planning assumption — scope required","Confidence":"Low","Cost rationale":"Study-level scope; sample size and markets need definition."},
])

# Editable illustrative unit economics for the proposal parser.
RATE_LIBRARY = [
    {"keywords":["paid social","social media advertising","digital advertising","media buying","paid media"],"category":"Media & Advertising","activity":"Paid media campaign","unit":"campaign month","fixed":18000,"variable":45000,"confidence":"Low","why":"Campaign setup plus media spend per campaign month."},
    {"keywords":["influencer","creator","kOL","key opinion leader"],"category":"Creator & Influencer Marketing","activity":"Creator partnerships","unit":"creator","fixed":5000,"variable":6500,"confidence":"Low","why":"Programme management setup plus fee per creator; deliverables and rights vary."},
    {"keywords":["video","photography","film production","content production"],"category":"Creative & Production","activity":"Video / photography production","unit":"production package","fixed":28000,"variable":12000,"confidence":"Low","why":"Creative planning/setup plus production package cost."},
    {"keywords":["ota","online travel agency","digital pass","booking platform","platform integration"],"category":"Digital Products","activity":"OTA / digital pass integration","unit":"platform","fixed":42000,"variable":3500,"confidence":"Low","why":"Initial integration/build plus cost per platform."},
    {"keywords":["rebate","visitor incentive","cashback","overnight incentive"],"category":"Partnerships","activity":"Visitor rebate claims","unit":"claim","fixed":0,"variable":51.30,"confidence":"Low","why":"Variable claim cost; illustrative HK$400 converted at HKD 7.80/USD."},
    {"keywords":["event","activation","pop-up","festival","workshop","guided tour"],"category":"Experiential & Events","activity":"Experience / event activation","unit":"event","fixed":9000,"variable":3200,"confidence":"Low","why":"Event planning/setup plus variable delivery cost per event."},
    {"keywords":["transport","shuttle","transfer","departure","bus"],"category":"Operations & Logistics","activity":"Transport operation","unit":"departure","fixed":6000,"variable":1800,"confidence":"Low","why":"Transport coordination plus cost per departure; route and vehicle size matter."},
    {"keywords":["research","survey","evaluation","measurement","market study"],"category":"Research & Measurement","activity":"Research / evaluation workstream","unit":"workstream","fixed":18000,"variable":5500,"confidence":"Low","why":"Research design/setup plus cost per workstream."},
    {"keywords":["pr","public relations","media relations","press"],"category":"Media & Advertising","activity":"PR / media relations","unit":"activation","fixed":12000,"variable":4500,"confidence":"Low","why":"PR planning plus cost per activation."},
    {"keywords":["website","landing page","microsite"],"category":"Digital Products","activity":"Website / landing page","unit":"site","fixed":26000,"variable":1800,"confidence":"Low","why":"Initial build plus variable page/localisation work."},
    {"keywords":["staff","staffing","campaign manager","operations team"],"category":"Operations & Logistics","activity":"Campaign staffing","unit":"staff-month","fixed":8000,"variable":7500,"confidence":"Low","why":"Recruitment/setup plus cost per staff-month."},
    {"keywords":["print","brochure","leaflet","poster","collateral"],"category":"Creative & Production","activity":"Printed collateral","unit":"copy","fixed":3500,"variable":0.80,"confidence":"Low","why":"Artwork/setup plus print cost per copy."},
]

def initialise():
    if "budget" not in st.session_state: st.session_state.budget = DEFAULT_BUDGET
    if "contingency" not in st.session_state: st.session_state.contingency = 10.0
    if "items" not in st.session_state: st.session_state["items"] = STARTER.copy()
    if "proposal_rows" not in st.session_state: st.session_state.proposal_rows = None

def money(x):
    return f"${float(x):,.0f}"

def estimate_proposal(text):
    """Transparent keyword-based extraction; user must review quantities and matches."""
    found = []
    lower = text.lower()
    for rule in RATE_LIBRARY:
        hits = [k for k in rule["keywords"] if k.lower() in lower]
        if not hits:
            continue
        # Try to find a number close to a matching keyword; otherwise default to one.
        qty = 1
        matched = hits[0]
        pattern = rf"(\d[\d,]*)\s+(?:[\w-]+\s+){{0,3}}{re.escape(matched)}"
        m = re.search(pattern, lower)
        if not m:
            # Also catch "influencer marketing: 12 creators" style descriptions.
            m = re.search(rf"{re.escape(matched)}[^.\n]{{0,55}}?(\d[\d,]*)", lower)
        if m:
            try: qty = max(1, int(m.group(1).replace(",", "")))
            except ValueError: qty = 1
        found.append({
            "Category":rule["category"], "Activity":rule["activity"],
            "Quantity":qty, "Unit":rule["unit"],
            "Fixed cost (USD)":float(rule["fixed"]),
            "Variable unit cost (USD)":float(rule["variable"]),
            "Cost type":"Fixed + variable" if rule["fixed"] and rule["variable"] else ("Fixed" if rule["fixed"] else "Per unit"),
            "Evidence / source":"CBIT illustrative rate library — quotation / benchmark required",
            "Confidence":rule["confidence"],
            "Cost rationale":rule["why"] + (f" Matched phrase: “{matched}”." if matched else "")
        })
    return found

initialise()
st.title("◈ CBIT")
st.caption("Campaign Budget Intelligence Tool · Prototype v0.5 · Evidence-aware planning")

with st.sidebar:
    st.header("Project settings")
    st.session_state.budget = st.number_input("Budget ceiling (USD)", min_value=0, step=50000, value=int(st.session_state.budget))
    st.session_state.contingency = st.slider("Contingency (%)", 0.0, 30.0, float(st.session_state.contingency), step=0.5)
    st.divider()
    st.markdown("**Project**")
    st.text_input("Campaign name", "Hong Kong Tourism · Gen Z")
    st.text_input("Primary market", "To be determined")
    st.caption("All starter costs and parser rates are illustrative planning assumptions, not verified market quotations.")

items = st.session_state["items"].copy()
for col, default in [("Fixed cost (USD)",0),("Variable unit cost (USD)",0),("Quantity",1)]:
    if col not in items: items[col] = default
items["Fixed cost (USD)"] = pd.to_numeric(items["Fixed cost (USD)"], errors="coerce").fillna(0)
items["Variable unit cost (USD)"] = pd.to_numeric(items["Variable unit cost (USD)"], errors="coerce").fillna(0)
items["Quantity"] = pd.to_numeric(items["Quantity"], errors="coerce").fillna(0)
items["Fixed subtotal (USD)"] = items["Fixed cost (USD)"]
items["Variable subtotal (USD)"] = items["Quantity"] * items["Variable unit cost (USD)"]
items["Subtotal (USD)"] = items["Fixed subtotal (USD)"] + items["Variable subtotal (USD)"]
direct = float(items["Subtotal (USD)"].sum())
cont = direct * st.session_state.contingency / 100
estimated = direct + cont
remaining = st.session_state.budget - estimated
util = estimated / st.session_state.budget * 100 if st.session_state.budget else 0

m1,m2,m3,m4 = st.columns(4)
m1.metric("Estimated total", money(estimated), f"{st.session_state.contingency:.1f}% contingency")
m2.metric("Direct expenditure", money(direct))
m3.metric("Budget remaining", money(remaining), delta=f"{remaining:,.0f}", delta_color="normal" if remaining >= 0 else "inverse")
m4.metric("Budget utilisation", f"{util:.1f}%")
if estimated > st.session_state.budget: st.error("Budget ceiling exceeded. Reduce or restructure planned activities.")
else: st.progress(min(max(util/100,0),1), text=f"{util:.1f}% of budget allocated (including contingency)")

builder,library,scenario,proposal,guide = st.tabs(["Budget builder","Cost library","Scenarios","Proposal intake","Method & limitations"])

with builder:
    st.subheader("Build your campaign budget")
    st.caption("Edit rows directly. Each activity can contain a one-off fixed cost and a variable cost multiplied by quantity.")
    display_cols = ["Category","Activity","Quantity","Unit","Fixed cost (USD)","Variable unit cost (USD)","Cost type","Evidence / source","Confidence","Cost rationale"]
    edit = st.data_editor(st.session_state["items"][display_cols], num_rows="dynamic", use_container_width=True, column_config={
        "Category":st.column_config.SelectboxColumn(options=CATEGORIES, required=True),
        "Quantity":st.column_config.NumberColumn(min_value=0, step=1),
        "Fixed cost (USD)":st.column_config.NumberColumn(min_value=0, step=100),
        "Variable unit cost (USD)":st.column_config.NumberColumn(min_value=0, step=100),
        "Cost type":st.column_config.SelectboxColumn(options=["Fixed","Per unit","Per day","Per month","CPM","CPC","CPA","Fixed + variable"]),
        "Confidence":st.column_config.SelectboxColumn(options=["Low","Medium","High"])})
    st.session_state["items"] = edit
    calc = edit.copy()
    calc["Fixed subtotal (USD)"] = pd.to_numeric(calc["Fixed cost (USD)"],errors="coerce").fillna(0)
    calc["Variable subtotal (USD)"] = pd.to_numeric(calc["Quantity"],errors="coerce").fillna(0) * pd.to_numeric(calc["Variable unit cost (USD)"],errors="coerce").fillna(0)
    calc["Subtotal (USD)"] = calc["Fixed subtotal (USD)"] + calc["Variable subtotal (USD)"]
    c1,c2,c3 = st.columns(3)
    c1.metric("Fixed costs",money(calc["Fixed subtotal (USD)"].sum()))
    c2.metric("Variable costs",money(calc["Variable subtotal (USD)"].sum()))
    c3.metric("Direct costs",money(calc["Subtotal (USD)"].sum()))
    st.subheader("Budget by category")
    if len(calc):
        cat = calc.groupby("Category",dropna=False)["Subtotal (USD)"].sum().sort_values(ascending=False)
        st.bar_chart(cat)
        st.dataframe(cat.reset_index(),use_container_width=True,hide_index=True)
    st.download_button("Download budget CSV",calc.to_csv(index=False).encode("utf-8"),file_name="CBIT_budget.csv",mime="text/csv")
    st.download_button("Download assumptions register",edit[["Activity","Evidence / source","Confidence","Cost rationale"]].to_csv(index=False).encode("utf-8"),file_name="CBIT_assumptions.csv",mime="text/csv")

with library:
    st.subheader("Evidence and cost library")
    st.markdown("Use this table to replace illustrative figures with evidence. Record the date, market, scope and source—not just a price.")
    library_df = pd.DataFrame([
      ["Paid social","CPM","Hong Kong / target market","","","","USD","Platform forecast / quotation","Specify impressions, audience and campaign period"],
      ["Creator partnership","Per deliverable","Target market","","","","USD","Direct quote / rate card","Specify audience, format, usage rights, exclusivity and revisions"],
      ["Video production","Per video","Hong Kong","","","","USD","Vendor quotation","Specify length, crew, location, edits and rights"],
      ["Event activation","Per event","Hong Kong","","","","USD","Vendor quotation","Venue, staffing, permits, build, logistics and insurance"],
      ["Website / landing page","Fixed","Scope dependent","","","","USD","Vendor quotation","Include maintenance, hosting, localisation and analytics"],
      ["Survey","Per respondent","Target market","","","","USD","Supplier quote / published benchmark","Sample, recruitment, incentive and analysis"],
    ],columns=["Activity","Pricing unit","Market","Low","Base","High","Currency","Evidence type","Notes"])
    libedit = st.data_editor(library_df,num_rows="dynamic",use_container_width=True)
    st.download_button("Download cost library template",libedit.to_csv(index=False).encode("utf-8"),file_name="CBIT_cost_library_template.csv",mime="text/csv")
    upload = st.file_uploader("Import your own cost library CSV",type=["csv"])
    if upload:
        try:
            imported = pd.read_csv(upload); st.success(f"Loaded {len(imported)} rows. Preview:"); st.dataframe(imported,use_container_width=True)
        except Exception as e: st.error(f"Could not read CSV: {e}")
    st.subheader("Parser rate assumptions")
    st.caption("These are editable reference rates used by Proposal Intake. They are not supplier quotes.")
    rates = pd.DataFrame([{"Activity":r["activity"],"Category":r["category"],"Unit":r["unit"],"Fixed (USD)":r["fixed"],"Variable / unit (USD)":r["variable"],"Confidence":r["confidence"]} for r in RATE_LIBRARY])
    st.dataframe(rates,use_container_width=True,hide_index=True)

with scenario:
    st.subheader("Sensitivity analysis")
    st.caption("Sensitivity multipliers are stress-test assumptions—not probability ranges or confidence intervals.")
    low_factor = st.number_input("Low scenario multiplier",value=0.85,step=0.05)
    base_factor = st.number_input("Base scenario multiplier",value=1.0,step=0.05)
    high_factor = st.number_input("High scenario multiplier",value=1.20,step=0.05)
    rows = []
    for name,f in [("Low",low_factor),("Base",base_factor),("High",high_factor)]:
        d=direct*f; c=d*st.session_state.contingency/100; t=d+c
        rows.append({"Scenario":name,"Direct cost":d,"Contingency":c,"Total":t,"Budget remaining":st.session_state.budget-t,"Within cap":t<=st.session_state.budget})
    sdf = pd.DataFrame(rows)
    st.dataframe(sdf.style.format({"Direct cost":"${:,.0f}","Contingency":"${:,.0f}","Total":"${:,.0f}","Budget remaining":"${:,.0f}"}),use_container_width=True)
    st.bar_chart(sdf.set_index("Scenario")["Total"])

with proposal:
    st.subheader("Proposal intake")
    st.write("Paste a proposal to identify likely cost activities and generate an editable first-pass estimate.")
    st.info("This version uses transparent keyword matching and an illustrative rate library. It is not an AI model and may miss context, quantities or activities. Treat every generated line as a draft for human review.")
    proposal_text = st.text_area("Campaign proposal",height=220,placeholder="Describe the campaign, channels, target audience, deliverables, timing, quantities and scale...")
    if st.button("Analyse proposal and generate cost draft",type="primary"):
        if not proposal_text.strip():
            st.warning("Paste a proposal first.")
        else:
            detected = estimate_proposal(proposal_text)
            if detected:
                st.session_state.proposal_rows = pd.DataFrame(detected)
                st.success(f"Detected {len(detected)} potential cost activities. Review the matches and quantities below.")
            else:
                st.session_state.proposal_rows = pd.DataFrame(columns=["Category","Activity","Quantity","Unit","Fixed cost (USD)","Variable unit cost (USD)","Cost type","Evidence / source","Confidence","Cost rationale"])
                st.warning("No recognised activity keywords were found. Add activities manually or describe channels and deliverables more explicitly.")
    if st.session_state.proposal_rows is not None:
        st.markdown("**Review and edit the generated cost draft**")
        draft = st.data_editor(st.session_state.proposal_rows,num_rows="dynamic",use_container_width=True,key="proposal_draft_editor",column_config={
            "Category":st.column_config.SelectboxColumn(options=CATEGORIES,required=True),
            "Quantity":st.column_config.NumberColumn(min_value=0,step=1),
            "Fixed cost (USD)":st.column_config.NumberColumn(min_value=0,step=100),
            "Variable unit cost (USD)":st.column_config.NumberColumn(min_value=0,step=100),
            "Confidence":st.column_config.SelectboxColumn(options=["Low","Medium","High"])})
        draft_calc = draft.copy()
        draft_calc["Fixed subtotal (USD)"] = pd.to_numeric(draft_calc["Fixed cost (USD)"],errors="coerce").fillna(0)
        draft_calc["Variable subtotal (USD)"] = pd.to_numeric(draft_calc["Quantity"],errors="coerce").fillna(0)*pd.to_numeric(draft_calc["Variable unit cost (USD)"],errors="coerce").fillna(0)
        draft_calc["Estimated total (USD)"] = draft_calc["Fixed subtotal (USD)"]+draft_calc["Variable subtotal (USD)"]
        a,b,c = st.columns(3)
        a.metric("Fixed cost estimate",money(draft_calc["Fixed subtotal (USD)"].sum()))
        b.metric("Variable cost estimate",money(draft_calc["Variable subtotal (USD)"].sum()))
        c.metric("Draft total",money(draft_calc["Estimated total (USD)"].sum()))
        st.dataframe(draft_calc[["Activity","Quantity","Unit","Fixed subtotal (USD)","Variable subtotal (USD)","Estimated total (USD)"]],use_container_width=True,hide_index=True)
        st.caption("Unmatched items will not appear automatically. Check the original proposal line by line before using this estimate.")
        if st.button("Add reviewed draft to Budget builder"):
            existing = st.session_state["items"].copy()
            combined = pd.concat([existing,draft],ignore_index=True)
            st.session_state["items"] = combined
            st.success("Reviewed draft added to the Budget builder. Open that tab to inspect and edit the line items.")

with guide:
    st.subheader("Method & limitations")
    st.markdown("""**Cost formula:** fixed cost + (quantity × variable unit cost). Contingency is applied to the direct-cost total.

**Cost classifications**
- **Fixed:** one-off cost that does not change directly with the activity quantity within the defined scope.
- **Variable:** cost that changes with the number of units, days, people, events or other activity drivers.
- **Recurring:** a time-based cost that repeats (for example, monthly hosting or staff). Enter the number of months as the quantity and the monthly rate as the variable unit cost.

**Evidence hierarchy**
1. Direct quotation for the proposed scope and market
2. Comparable quotation
3. Published benchmark with comparable scope
4. Benchmark from another market, adjusted and documented
5. Transparent planning assumption

**Important limitations:** Proposal matching is keyword-based, not semantic AI. It can miss implied activities, double-count overlapping phrases, or infer the wrong quantity. CPM/CPC/CPA require dedicated impression/click/conversion inputs and are not calculated by this simple cost model. Estimates do not forecast campaign effectiveness or ROI. Confidence labels are subjective until a scoring rubric is defined.""")
    st.markdown("**Next development milestone:** connect a genuine language model with structured output and validation, then add activity-specific pricing models (CPM, CPC, creator deliverables, event packages and time-based contracts).")

st.divider()
st.caption("CBIT v0.5 · Prototype for planning and competition use · Estimates are only as credible as the evidence entered.")
