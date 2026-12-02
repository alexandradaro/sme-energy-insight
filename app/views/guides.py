"""Guide pages (Readiness, Getting data, Act and improve) and the About page, from the Markdown files in content/.

The text is the author's; this module only displays it. A missing file shows a placeholder.
"""
from pathlib import Path

import pandas as pd
import streamlit as st

from sme_energy.template import TEMPLATE_COLUMNS, blank_template

APP = Path(__file__).resolve().parents[1]
CONTENT = APP / 'content'
EXAMPLES = APP / 'examples'
EXAMPLE_DOWNLOADS = [('Company A example (CSV)', 'company_A_example.csv'),
                     ('Company B example (CSV)', 'company_B_example.csv')]


def show_markdown(file_name, placeholder):
    path = CONTENT / file_name
    if path.exists():
        st.markdown(path.read_text(encoding='utf-8'))
    else:
        st.info(placeholder)


def template_downloads(show_columns=True):
    """The upload template: column list and downloads (blank template and the two examples)."""
    if show_columns:
        st.dataframe(pd.DataFrame(TEMPLATE_COLUMNS, columns=['Column', 'Status', 'Used by', 'What it holds']),
                     hide_index=True, width='stretch')
    cols = st.columns(3)
    cols[0].download_button("Blank template (CSV)", blank_template().to_csv(index=False), 'template.csv', 'text/csv')
    for col, (label, name) in zip(cols[1:], EXAMPLE_DOWNLOADS):
        col.download_button(label, (EXAMPLES / name).read_bytes(), name, 'text/csv')


def related(links):
    """Links to related pages, shown under the guide text."""
    if links:
        st.divider()
        cols = st.columns(len(links))
        for col, (page, label) in zip(cols, links):
            col.page_link(page, label=label)


def readiness(links=()):
    show_markdown('readiness.md', "The Readiness guide will appear here.")
    related(links)


def getting_data(links=()):
    show_markdown('getting_data.md', "The Getting data guide will appear here.")
    st.subheader("Download the upload template")
    template_downloads()
    related(links)


def act_and_improve(links=()):
    show_markdown('act_and_improve.md', "The Act and improve guide will appear here.")
    related(links)


def about(links=()):
    show_markdown('about.md', "The About page, with the full references, will appear here.")
    related(links)
