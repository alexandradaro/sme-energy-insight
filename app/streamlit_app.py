"""Prototype web app for the SME energy framework (Objective 5). Run: streamlit run streamlit_app.py

Pages: Home (readiness check), guides, upload, analysis steps 1 to 5, Forecast, Limits and About.
"""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from views import analysis, guides, home   # noqa: E402
from sme_energy import warmup   # noqa: E402

warmup.start()            # once per process: XGBoost and chart set-up before the first analysis

st.set_page_config(page_title="SME Energy Insight", layout='wide')

# Pages are created first so each page can link to the others when it runs.
P = {}
P['home'] = st.Page(lambda: home.home(P), title='Home', url_path='home', default=True)
P['readiness'] = st.Page(lambda: guides.readiness([(P['home'], 'Readiness check on Home'),
                                                   (P['getting_data'], 'Next: Getting data'),
                                                   (P['about'], 'Full references: About')]),
                         title='Readiness', url_path='readiness')
P['getting_data'] = st.Page(lambda: guides.getting_data([(P['upload'], 'Upload your data'),
                                                         (P['about'], 'Full references: About')]),
                            title='Getting data', url_path='getting-data')
P['act'] = st.Page(lambda: guides.act_and_improve([(P['getting_data'], 'Getting data'),
                                                   (P['about'], 'Full references: About')]),
                   title='Act and improve', url_path='act-and-improve')
P['upload'] = st.Page('views/upload.py', title='Upload your data', url_path='upload')
P['about'] = st.Page(lambda: guides.about(), title='About', url_path='about')
P['step1'] = st.Page(analysis.step1_page, title='Step 1: Data check', url_path='step-1')
P['step2'] = st.Page(analysis.step2_page, title='Step 2: Idle energy', url_path='step-2')
P['step3'] = st.Page(analysis.step3_page, title='Step 3: State rule', url_path='step-3')
P['step4'] = st.Page(analysis.step4_page, title='Step 4: Context-aware detection', url_path='step-4')
P['step5'] = st.Page(analysis.step5_page, title='Step 5: Priorities', url_path='step-5')
P['forecast'] = st.Page(analysis.forecast_page, title='Forecast', url_path='forecast')
P['limits'] = st.Page(analysis.limits_page, title='Limits', url_path='limits')

st.navigation({
    'Framework': [P['home']],
    'Guides': [P['readiness'], P['getting_data'], P['act']],
    'Data': [P['upload']],
    'Analysis': [P['step1'], P['step2'], P['step3'], P['step4'], P['step5'], P['forecast']],
    'About': [P['limits'], P['about']],
}).run()
