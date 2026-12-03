"""Tables and charts for the analysis pages, built to fit narrow windows (DESIGN_DECISIONS H6, H7).

Tables: plain HTML. Words never break mid-word (text wraps only at spaces), numbers never wrap, empty cells show
'–', the machine column is only as wide as its contents, and tables longer than 20 rows scroll inside a box.
If a table is still wider than the page, it scrolls sideways rather than breaking words.
Charts: Altair, without zooming or panning; lines are broken where hours are missing.
All text from the data is escaped.
"""
import html

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

MAX_ROWS = 20
CSS = """<style>
.sme-wrap {overflow-x: auto; margin: 0.25rem 0 0.75rem 0;}
.sme-wrap.sme-scroll {max-height: 620px; overflow-y: auto;}
table.sme {border-collapse: collapse; width: auto; max-width: 100%; font-size: 0.85rem; line-height: 1.35;}
table.sme th, table.sme td {padding: 5px 7px; border-bottom: 1px solid rgba(128, 128, 128, 0.25); vertical-align: top;
    text-align: left; word-break: normal; overflow-wrap: normal; hyphens: none;}
table.sme th {font-weight: 600;}
table.sme th.num, table.sme td.num {text-align: right;}
table.sme td.num, table.sme td.nw {white-space: nowrap;}
table.sme tr.sme-main td {border-bottom: none;}
table.sme tr.sme-note td {font-size: 0.8rem; opacity: 0.8; border-bottom: 1px solid rgba(128, 128, 128, 0.35);}
</style>"""

COLORS = {'blue': '#1f77b4', 'orange': '#ff7f0e', 'grey': '#8c8c8c', 'red': '#d62728', 'green': '#2ca02c'}


def is_empty(value):
    if value is None:
        return True
    if isinstance(value, float) and np.isnan(value):
        return True
    return isinstance(value, str) and value.strip() in ('', '-', 'nan', 'None', 'NaT')


def cell(value, decimals=None):
    if is_empty(value):
        return f'<td class="{"num" if decimals is not None else ""}">–</td>'
    if decimals is not None:
        return f'<td class="num">{float(value):,.{decimals}f}</td>'
    text = str(value)
    no_spaces = ' class="nw"' if not any(ch.isspace() for ch in text) else ''   # e.g. 2022-06 never splits at '-'
    return f'<td{no_spaces}>{html.escape(text)}</td>'


def table_html(frame, decimals=None, note=None, note_label=''):
    """HTML for a table. decimals: {column: decimal places} for numeric columns. note: per-row text shown on its own
    line under the row (used for the suggested first checks)."""
    decimals = decimals or {}
    head = ''.join(f'<th class="{"num" if c in decimals else ""}">{html.escape(str(c))}</th>' for c in frame.columns)
    rows = []
    for i, (_, row) in enumerate(frame.iterrows()):
        cells = ''.join(cell(row[c], decimals.get(c)) for c in frame.columns)
        if note is None:
            rows.append(f'<tr>{cells}</tr>')
        else:
            rows.append(f'<tr class="sme-main">{cells}</tr>')
            text = '–' if is_empty(note.iloc[i]) else html.escape(str(note.iloc[i]))
            rows.append(f'<tr class="sme-note"><td></td><td colspan="{len(frame.columns) - 1}">'
                        f'<strong>{html.escape(note_label)}</strong> {text}</td></tr>')
    scroll = ' sme-scroll' if len(frame) > MAX_ROWS else ''
    return (f'{CSS}<div class="sme-wrap{scroll}"><table class="sme"><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def show(frame, decimals=None, note=None, note_label=''):
    if frame is None or len(frame) == 0:
        st.caption("Nothing to show.")
        return
    st.markdown(table_html(frame, decimals, note, note_label), unsafe_allow_html=True)


def download(table, file_name, key, label="Download table (CSV)"):
    if table is not None and len(table):
        st.download_button(label, table.to_csv(index=False), file_name, 'text/csv', key=key)


# ---------------------------------------------------------------- charts (no zoom: Altair charts are static unless made interactive)

def segments(times):
    """Run number that changes wherever consecutive hours are not one hour apart, so lines break at gaps."""
    times = pd.Series(pd.to_datetime(times)).reset_index(drop=True)
    return (times.diff() != pd.Timedelta('1h')).cumsum().to_numpy()


def hourly_lines(frame, series, points=None, points_label='Flagged hour', y_title='kWh'):
    """Lines per series over local time, broken at missing hours; optional red points.

    frame: columns 'time' (naive local) and one column per series. series: list of (column, colour, dashed).
    points: frame with 'time' and 'value' for the points.
    """
    data = frame.sort_values('time').reset_index(drop=True)
    data['segment'] = segments(data['time'])
    long = data.melt(id_vars=['time', 'segment'], value_vars=[s[0] for s in series], var_name='Series', value_name='value')
    names = [s[0] for s in series] + ([points_label] if points is not None and len(points) else [])
    colours = [s[1] for s in series] + ([COLORS['red']] if points is not None and len(points) else [])
    colour = alt.Color('Series:N', scale=alt.Scale(domain=names, range=colours),
                       legend=alt.Legend(orient='bottom', title=None, labelLimit=260))
    lines = alt.Chart(long).mark_line(strokeWidth=1.6).encode(
        x=alt.X('time:T', title=None, axis=alt.Axis(format='%a %d %b', labelAngle=0, tickCount=7)),
        y=alt.Y('value:Q', title=y_title),
        color=colour,
        strokeDash=alt.StrokeDash('Series:N', scale=alt.Scale(domain=[s[0] for s in series],
                                                              range=[[4, 3] if s[2] else [1, 0] for s in series]),
                                  legend=None),
        detail='segment:N',
        tooltip=[alt.Tooltip('time:T', title='Hour', format='%d %b %H:%M'), 'Series:N',
                 alt.Tooltip('value:Q', title=y_title, format=',.2f')])
    chart = lines
    if points is not None and len(points):
        marks = alt.Chart(points.assign(Series=points_label)).mark_circle(size=45, opacity=0.9).encode(
            x='time:T', y='value:Q', color=colour,
            tooltip=[alt.Tooltip('time:T', title='Hour', format='%d %b %H:%M'),
                     alt.Tooltip('value:Q', title=y_title, format=',.2f')])
        chart = lines + marks
    st.altair_chart(chart.properties(height=320), width='stretch')


def grouped_bars(frame, category, measures, order, x_title):
    """Horizontal side-by-side bars per category (e.g. machine), top to bottom in the given order, so every label
    shows at any width. measures: {column: (legend label, colour)}."""
    long = frame.melt(id_vars=[category], value_vars=list(measures), var_name='measure', value_name='value')
    long['Measure'] = long['measure'].map({k: v[0] for k, v in measures.items()})
    labels = [v[0] for v in measures.values()]
    chart = alt.Chart(long).mark_bar().encode(
        y=alt.Y(f'{category}:N', sort=[str(o) for o in order], title=category, axis=alt.Axis(labelLimit=120)),
        yOffset=alt.YOffset('Measure:N', sort=labels),
        x=alt.X('value:Q', title=x_title),
        color=alt.Color('Measure:N', scale=alt.Scale(domain=labels, range=[v[1] for v in measures.values()]),
                        legend=alt.Legend(orient='bottom', title=None)),
        tooltip=[f'{category}:N', 'Measure:N', alt.Tooltip('value:Q', format=',.2f')])
    st.altair_chart(chart.properties(height=max(120, 30 * len(order) + 20)), width='stretch')


def heatmap(frame, row, column, value, row_order, column_order, title, scheme='reds', domain=None):
    """Coloured grid (e.g. machine by hour of day). Missing combinations are left blank."""
    scale = alt.Scale(scheme=scheme, domain=domain) if domain else alt.Scale(scheme=scheme)
    chart = alt.Chart(frame).mark_rect().encode(
        x=alt.X(f'{column}:O', sort=column_order, title=None, axis=alt.Axis(labelAngle=-90)),
        y=alt.Y(f'{row}:N', sort=row_order, title=row),
        color=alt.Color(f'{value}:Q', scale=scale, title=title),
        tooltip=[f'{row}:N', f'{column}:O', alt.Tooltip(f'{value}:Q', format=',.1f', title=title)])
    st.altair_chart(chart.properties(height=max(120, 26 * len(row_order) + 40)), width='stretch')
