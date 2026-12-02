"""Home: the readiness check (framework stage 1).

The four starting points are read from Section 5 of content/readiness.md, so the wording always matches the guide.
"""
import re
from pathlib import Path

import streamlit as st

CONTENT = Path(__file__).resolve().parents[1] / 'content'

# Data questions decide the starting point; organisation questions add notes (technology-organisation-environment).
DATA_QUESTIONS = {
    'energy': "Do you record electricity use for individual machines at regular intervals "
              "(sub-meters, clamp-on sensors or the machine's controller)?",
    'state': "Do you record what each machine is doing (for example producing, idle, stopped)?",
    'production': "Do you record production counts (items made) or cycle times?",
    'reasons': "Do you record stop reasons or the product being made?",
}
ORGANISATION_QUESTIONS = {
    'owner': "Is someone responsible for energy, even part-time?",
    'management': "Does management support spending some time and money on measurement?",
    'time': "Can someone spend about an hour a month reviewing the results?",
}
ORGANISATION_NOTES = {
    'owner': "Name one person responsible for energy, even part-time.",
    'management': "Agree a small budget and time for measurement with management first.",
    'time': "Set aside about an hour a month for the review routine in Act and improve.",
}


def starting_points(text):
    """The four bullet lines of 'Your starting point' in readiness.md, in order."""
    section = re.search(r'## 5\. Your starting point(.*?)(?:\n## |\Z)', text, flags=re.S)
    if not section:
        return []
    return [line[2:].strip() for line in section.group(1).splitlines() if line.startswith('- ')]


def outcome(answers):
    """Index of the starting point (0 to 3) from the data answers, or None if not yet answered."""
    if answers.get('energy') is None:
        return None
    if answers['energy'] == 'No':
        return 0
    if answers.get('state') is None:
        return None
    if answers['state'] == 'No':
        return 1
    if answers.get('production') is None:
        return None
    return 3 if answers['production'] == 'Yes' else 2


def home(pages):
    st.title("SME Energy Insight")
    st.write("Find energy your machines may be using without need, from your own data. Answer a few questions to "
             "see where to start.")

    answers = {}
    st.subheader("Readiness check")
    st.caption("Your data")
    for key, question in DATA_QUESTIONS.items():
        answers[key] = st.radio(question, ['Yes', 'No'], index=None, horizontal=True, key=f'ready_{key}')
    st.caption("Your organisation")
    for key, question in ORGANISATION_QUESTIONS.items():
        answers[key] = st.radio(question, ['Yes', 'No'], index=None, horizontal=True, key=f'ready_{key}')

    path = CONTENT / 'readiness.md'
    points = starting_points(path.read_text(encoding='utf-8')) if path.exists() else []
    result = outcome(answers)
    if result is None:
        st.info("Answer the questions about your data to see your starting point.")
        return
    st.subheader("Your starting point")
    if len(points) == 4:
        st.success(points[result])
    targets = {0: [(pages['getting_data'], 'Getting data')],
               1: [(pages['getting_data'], 'Getting data'), (pages['upload'], 'Upload your data')],
               2: [(pages['upload'], 'Upload your data')],
               3: [(pages['upload'], 'Upload your data')]}[result]
    if result >= 2 and answers.get('reasons') == 'No':
        st.caption("Without stop reasons or product records, flagged events can be found but not explained. "
                   "Getting data, Section 3, shows how to record them.")
    notes = [ORGANISATION_NOTES[k] for k in ORGANISATION_QUESTIONS if answers.get(k) == 'No']
    if notes:
        st.warning("Before you start: " + ' '.join(notes) + " The Readiness guide (Section 4) suggests ways to start small.")
    cols = st.columns(len(targets) + 1)
    for col, (page, label) in zip(cols, targets):
        col.page_link(page, label=label, icon=':material/arrow_forward:')
    cols[-1].page_link(pages['readiness'], label='Readiness guide')
