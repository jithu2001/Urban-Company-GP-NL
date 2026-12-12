from html import escape
from pathlib import Path
import streamlit as st

STYLE = (Path(__file__).parent / 'theme.css').read_text(encoding='utf-8')

def apply_theme():
    st.markdown(f'<style>{STYLE}</style>', unsafe_allow_html=True)

def brand():
    st.markdown('''<div class="workspace-brand"><div class="workspace-mark">u<span>·</span></div><div><div class="workspace-brand-title">Discovery Engine</div><div class="workspace-brand-sub">An independent research workspace</div></div></div>''', unsafe_allow_html=True)

def page_heading(eyebrow, title, description):
    st.markdown(f'<div class="page-heading"><div class="page-eyebrow">{escape(eyebrow)}</div><h1>{escape(title)}</h1><p>{escape(description)}</p></div>',unsafe_allow_html=True)

def section(title, description='', eyebrow=''):
    top=f'<div class="section-eyebrow">{escape(eyebrow)}</div>' if eyebrow else ''
    desc=f'<div class="section-copy">{escape(description)}</div>' if description else ''
    st.markdown(f'{top}<div class="section-title">{escape(title)}</div>{desc}',unsafe_allow_html=True)

def hero(kicker, title, description, tag=''):
    badge=f'<div class="hero-tag">{escape(tag)}</div>' if tag else ''
    st.markdown(f'<div class="hero"><div class="hero-kicker">{escape(kicker)}</div><div class="hero-title">{escape(title)}</div><div class="hero-copy">{escape(description)}</div>{badge}</div>',unsafe_allow_html=True)

def step(number, title, description):
    st.markdown(f'<div class="step-card"><div class="step-number">{escape(str(number))}</div><div class="step-title">{escape(title)}</div><div class="step-copy">{escape(description)}</div></div>',unsafe_allow_html=True)

def note(title, text):
    st.markdown(f'<div class="callout"><strong>{escape(title)}</strong> {escape(text)}</div>',unsafe_allow_html=True)

def sidebar_status(title, text):
    st.markdown(f'<div class="sidebar-status"><div class="sidebar-status-label">Your workspace</div><div class="sidebar-status-value">{escape(title)}</div><div class="sidebar-status-note">{escape(text)}</div></div>',unsafe_allow_html=True)
