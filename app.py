import streamlit as st
import pandas as pd
import json, io

st.set_page_config(page_title='CBIT | Campaign Budget Intelligence', page_icon='◈', layout='wide')

DEFAULT_BUDGET = 2_000_000
CATEGORIES = ['Media & Advertising','Creator & Influencer Marketing','Creative & Production','Experiential & Events','Partnerships','Digital Products','Research & Measurement','Operations & Logistics','Other']

STARTER = pd.DataFrame([
    {'Category':'Media & Advertising','Activity':'Paid social media campaign','Quantity':1,'Unit':'campaign','Unit cost (USD)':250000,'Cost type':'Fixed','Evidence / source':'Planning assumption — replace with sourced benchmark','Confidence':'Low'},
    {'Category':'Creator & Influencer Marketing','Activity':'Creator partnerships','Quantity':12,'Unit':'creator','Unit cost (USD)':5000,'Cost type':'Per unit','Evidence / source':'Planning assumption — quote required','Confidence':'Low'},
    {'Category':'Creative & Production','Activity':'Short-form video production','Quantity':8,'Unit':'video','Unit cost (USD)':10000,'Cost type':'Per unit','Evidence / source':'Planning assumption — quote required','Confidence':'Low'},
    {'Category':'Experiential & Events','Activity':'Tourism activation / pop-up','Quantity':1,'Unit':'event','Unit cost (USD)':150000,'Cost type':'Fixed','Evidence / source':'Planning assumption — scope required','Confidence':'Low'},
    {'Category':'Research & Measurement','Activity':'Campaign evaluation','Quantity':1,'Unit':'study','Unit cost (USD)':50000,'Cost type':'Fixed','Evidence / source':'Planning assumption — scope required','Confidence':'Low'},
])

if 'budget' not in st.session_state: st.session_state.budget=DEFAULT_BUDGET
if 'contingency' not in st.session_state: st.session_state.contingency=10.0
if 'items' not in st.session_state: st.session_state['items']=STARTER.copy()

st.title('◈ CBIT')
st.caption('Campaign Budget Intelligence Tool · Prototype v0.4 · Evidence-aware planning')
with st.sidebar:
    st.header('Project settings')
    st.session_state.budget=st.number_input('Budget ceiling (USD)', min_value=0, step=50000, value=int(st.session_state.budget))
    st.session_state.contingency=st.slider('Contingency (%)',0.0,30.0,float(st.session_state.contingency),step=0.5)
    st.divider()
    st.markdown('**Project**')
    st.text_input('Campaign name', 'Hong Kong Tourism · Gen Z')
    st.text_input('Primary market', 'To be determined')
    st.caption('All starter costs are illustrative planning assumptions, not verified market quotations.')

items=st.session_state['items'].copy()
items['Subtotal (USD)']=items['Quantity']*items['Unit cost (USD)']
direct=float(items['Subtotal (USD)'].sum())
cont=direct*st.session_state.contingency/100
estimated=direct+cont
remaining=st.session_state.budget-estimated
util=estimated/st.session_state.budget*100 if st.session_state.budget else 0

m1,m2,m3,m4=st.columns(4)
m1.metric('Estimated total',f'${estimated:,.0f}',f'{st.session_state.contingency:.1f}% contingency')
m2.metric('Direct expenditure',f'${direct:,.0f}')
m3.metric('Budget remaining',f'${remaining:,.0f}',delta=f'{remaining:,.0f}',delta_color='normal' if remaining>=0 else 'inverse')
m4.metric('Budget utilisation',f'{util:.1f}%')
if estimated>st.session_state.budget: st.error('Budget ceiling exceeded. Reduce or restructure planned activities.')
else: st.progress(min(max(util/100,0),1),text=f'{util:.1f}% of budget allocated (including contingency)')

builder,library,scenario,proposal,guide=st.tabs(['Budget builder','Cost library','Scenarios','Proposal intake','Method & limitations'])
with builder:
    st.subheader('Build your campaign budget')
    st.caption('Edit rows directly. Subtotals update after edits. Use consistent units and document evidence.')
    edit=st.data_editor(st.session_state['items'], num_rows='dynamic', use_container_width=True, column_config={
        'Category':st.column_config.SelectboxColumn(options=CATEGORIES,required=True),
        'Quantity':st.column_config.NumberColumn(min_value=0,step=1),
        'Unit cost (USD)':st.column_config.NumberColumn(min_value=0,step=100),
        'Cost type':st.column_config.SelectboxColumn(options=['Fixed','Per unit','Per day','Per month','CPM','CPC','CPA']),
        'Confidence':st.column_config.SelectboxColumn(options=['Low','Medium','High'])})
    st.session_state['items']=edit
    calculated=edit.copy()
    calculated['Subtotal (USD)']=calculated['Quantity']*calculated['Unit cost (USD)']
    st.subheader('Budget by category')
    if len(calculated):
        cat=calculated.groupby('Category',dropna=False)['Subtotal (USD)'].sum().sort_values(ascending=False)
        st.bar_chart(cat)
        st.dataframe(cat.reset_index(),use_container_width=True,hide_index=True)
    st.download_button('Download budget CSV',calculated.to_csv(index=False).encode('utf-8'),file_name='CBIT_budget.csv',mime='text/csv')
    st.download_button('Download assumptions register',edit[['Activity','Evidence / source','Confidence']].to_csv(index=False).encode('utf-8'),file_name='CBIT_assumptions.csv',mime='text/csv')
with library:
    st.subheader('Evidence and cost library')
    st.markdown('Use this table to gradually replace illustrative figures with evidence. Record the date, market, scope and source—not just a price.')
    library_df=pd.DataFrame([
      ['Paid social','CPM','Hong Kong / target market','', '','', 'USD','Platform forecast / quotation',''],
      ['Creator partnership','Per deliverable','Target market','', '','', 'USD','Direct quote / rate card','Specify audience, format, usage rights, exclusivity and revisions'],
      ['Video production','Per video','Hong Kong','', '','', 'USD','Vendor quotation','Specify length, crew, location, edits, rights'],
      ['Event activation','Per event','Hong Kong','', '','', 'USD','Vendor quotation','Venue, staffing, permits, build, logistics and insurance'],
      ['Website / landing page','Fixed','Scope dependent','', '','', 'USD','Vendor quotation','Include maintenance, hosting, localisation and analytics'],
      ['Survey','Per respondent','Target market','', '','', 'USD','Supplier quote / published benchmark','Sample, recruitment, incentive and analysis'],
    ],columns=['Activity','Pricing unit','Market','Low','Base','High','Currency','Evidence type','Notes'])
    libedit=st.data_editor(library_df,num_rows='dynamic',use_container_width=True)
    st.download_button('Download cost library template',libedit.to_csv(index=False).encode('utf-8'),file_name='CBIT_cost_library_template.csv',mime='text/csv')
    upload=st.file_uploader('Import your own cost library CSV',type=['csv'])
    if upload:
        try:
            imported=pd.read_csv(upload); st.success(f'Loaded {len(imported)} rows. Preview:'); st.dataframe(imported,use_container_width=True)
        except Exception as e: st.error(f'Could not read CSV: {e}')
with scenario:
    st.subheader('Sensitivity analysis')
    st.caption('Sensitivity multipliers are stress-test assumptions—not probability ranges or confidence intervals.')
    low_factor=st.number_input('Low scenario multiplier',value=0.85,step=0.05)
    base_factor=st.number_input('Base scenario multiplier',value=1.0,step=0.05)
    high_factor=st.number_input('High scenario multiplier',value=1.20,step=0.05)
    rows=[]
    for name,f in [('Low',low_factor),('Base',base_factor),('High',high_factor)]:
        d=direct*f;c=d*st.session_state.contingency/100;t=d+c
        rows.append({'Scenario':name,'Direct cost':d,'Contingency':c,'Total':t,'Budget remaining':st.session_state.budget-t,'Within cap':t<=st.session_state.budget})
    sdf=pd.DataFrame(rows)
    st.dataframe(sdf.style.format({'Direct cost':'${:,.0f}','Contingency':'${:,.0f}','Total':'${:,.0f}','Budget remaining':'${:,.0f}'}),use_container_width=True)
    st.bar_chart(sdf.set_index('Scenario')['Total'])
with proposal:
    st.subheader('Proposal intake')
    st.write('Paste the proposal to create a structured checklist for manual review. This prototype does not yet use an AI model to reliably extract or price activities.')
    proposal_text=st.text_area('Campaign proposal',height=220,placeholder='Describe the campaign, channels, target audience, deliverables, timing and scale...')
    if st.button('Generate planning checklist'):
        if not proposal_text.strip(): st.warning('Paste a proposal first.')
        else:
            st.info('Review the proposal against the checklist below. Automated semantic extraction is planned for a later version.')
            st.markdown('**Check for:**')
            for x in ['Audience and target markets','Media channels and paid-media spend','Creator count, deliverables and usage rights','Creative assets and production scope','Events, venues, permits and staffing','Partnership costs and in-kind contributions','Digital build, hosting and maintenance','Research, tracking and evaluation','Travel, logistics, insurance and contingency','Timing, dependencies and measurable outcomes']:
                st.checkbox(x,key='check_'+x)
            st.text_area('Proposal notes / activity breakdown',key='proposal_notes')
with guide:
    st.subheader('Method & limitations')
    st.markdown('''**Cost formula (prototype):** quantity × unit cost. Contingency is applied to the direct-cost total. This is intentionally simple; CPM/CPC/CPA and time-based models need dedicated inputs before they can be modelled correctly.\n\n**Evidence hierarchy**\n1. Direct quotation for the proposed scope and market\n2. Comparable quotation\n3. Published benchmark with comparable scope\n4. Benchmark from another market, adjusted and documented\n5. Transparent planning assumption\n\n**Do not treat the starter figures as factual market prices.** Replace them with verified data. Confidence labels are subjective until CBIT defines a scoring rubric. This prototype does not optimise campaign effectiveness, forecast ROI, or validate vendor quotations.''')
    st.markdown('**Next development milestone:** introduce evidence records with source URL, date retrieved, market, currency, scope, validity period and reviewer notes; then build activity-specific calculation models (CPM, CPC, creator deliverables, fixed event packages, etc.).')

st.divider()
st.caption('CBIT v0.4 · Prototype for planning and competition use · Estimates are only as credible as the evidence entered.')
