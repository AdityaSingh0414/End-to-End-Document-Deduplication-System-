"""
Shared CSS and Plotly styling used by the Streamlit pages.

Defines an Executive Emerald & Slate visual theme on top of Streamlit's light workspace.
"""

import streamlit as st


def inject_custom_css():
    """Injects an executive emerald-and-slate color palette and crisp card polish."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

        html, body, [class*="css"] {
            font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        }

        .stApp {
            background: linear-gradient(180deg, #ecfdf5 0, #f6f9f8 300px, #f6f9f8 100%);
        }

        .block-container {
            padding-top: 1.8rem;
            padding-bottom: 3.5rem;
            max-width: 1440px;
        }

        /* Executive mineral-slate sidebar */
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #f8fafc 0%, #eef4f2 100%);
            border-right: 1px solid #dbe4e2;
        }

        [data-testid="stSidebar"] [data-testid="stSidebarContent"] {
            padding-top: 1.35rem;
        }

        .sidebar-brand {
            display: flex;
            align-items: center;
            gap: .75rem;
            margin: .25rem 0 0;
        }

        .sidebar-brand-mark {
            display: flex;
            flex: 0 0 48px;
            align-items: center;
            justify-content: center;
            width: 48px;
            height: 48px;
            border: 1px solid rgba(255, 255, 255, .35);
            border-radius: 14px;
            color: #fff;
            background: linear-gradient(145deg, #14b8a6, #0f766e);
            box-shadow: 0 7px 16px rgba(15, 118, 110, .24);
            font-size: .76rem;
            font-weight: 800;
            letter-spacing: .06em;
        }

        .sidebar-brand-copy {
            display: flex;
            flex-direction: column;
            gap: .22rem;
            min-width: 0;
        }

        .sidebar-brand-copy span {
            color: #64748b;
            font-size: .58rem;
            font-weight: 700;
            letter-spacing: .13em;
            white-space: nowrap;
        }

        .sidebar-brand-copy strong {
            color: #0f172a;
            font-size: 1.12rem;
            font-weight: 750;
            letter-spacing: -.025em;
        }

        .sidebar-tagline {
            margin: .5rem 0 1.5rem 3.9rem;
            color: #64748b;
            font-size: .76rem;
        }

        .sidebar-section-label {
            margin: 1.15rem 0 .55rem;
            color: #475569;
            font-size: .64rem;
            font-weight: 750;
            letter-spacing: .13em;
        }

        [data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"] > div {
            min-height: 44px;
            border-color: #d5e2df;
            border-radius: 11px;
            background: rgba(255, 255, 255, .92);
            box-shadow: 0 2px 6px rgba(15, 23, 42, .035);
        }

        [data-testid="stSidebar"] .stButton > button {
            border-color: #99f6e4;
            color: #0f766e;
            background: #f0fdfa;
            text-align: left;
        }

        [data-testid="stSidebar"] [role="radiogroup"] {
            gap: .25rem;
        }

        [data-testid="stSidebar"] [role="radiogroup"] label {
            margin: 0;
            padding: .48rem .68rem;
            border: 1px solid transparent;
            border-radius: 11px;
            transition: background .16s ease, border-color .16s ease, color .16s ease;
        }

        [data-testid="stSidebar"] [role="radiogroup"] label:hover {
            border-color: #d5e2df;
            background: rgba(255, 255, 255, .82);
        }

        [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
            border-color: #99f6e4;
            background: #e6faf6;
        }

        [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {
            color: #0f766e;
            font-weight: 700;
        }

        .sidebar-config-card {
            padding: .9rem 1rem;
            border: 1px solid #dbe4e2;
            border-radius: 14px;
            background: rgba(255, 255, 255, .88);
            box-shadow: 0 4px 12px rgba(15, 23, 42, .035);
        }

        .sidebar-config-heading {
            display: flex;
            align-items: center;
            gap: .45rem;
            color: #64748b;
            font-size: .72rem;
            font-weight: 600;
        }

        .sidebar-config-indicator {
            width: 7px;
            height: 7px;
            border-radius: 50%;
            background: #10b981;
            box-shadow: 0 0 0 3px #d1fae5;
        }

        .sidebar-profile-name {
            margin: .45rem 0 .7rem;
            color: #0f172a;
            font-size: .95rem;
            font-weight: 750;
        }

        .sidebar-config-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: .5rem;
            padding: .36rem 0;
            border-top: 1px solid #f1f5f9;
            font-size: .72rem;
        }

        .sidebar-config-row span {
            color: #64748b;
        }

        .sidebar-config-row strong {
            color: #334155;
            font-weight: 650;
        }

        .sidebar-footer {
            margin-top: 1.1rem;
            color: #94a3b8;
            font-size: .57rem;
            font-weight: 700;
            letter-spacing: .11em;
            text-align: center;
        }

        .sidebar-footer span {
            padding: 0 .18rem;
            color: #0d9488;
        }

        /* Executive Dashboard Hero Banner */
        .dashboard-hero {
            position: relative;
            display: flex;
            align-items: flex-start;
            justify-content: space-between;
            gap: 1.5rem;
            overflow: hidden;
            padding: clamp(1.5rem, 3vw, 2.35rem);
            margin: .25rem 0 1.35rem;
            border: 1px solid rgba(153, 246, 228, .28);
            border-radius: 22px;
            color: #fff;
            background: linear-gradient(120deg, #042f2e 0%, #115e59 55%, #0f766e 100%);
            box-shadow: 0 18px 40px rgba(15, 118, 110, .18);
        }

        .dashboard-hero::after {
            content: "";
            position: absolute;
            right: -72px;
            top: -150px;
            width: 340px;
            height: 340px;
            border: 1px solid rgba(153, 246, 228, .2);
            border-radius: 50%;
            box-shadow: 0 0 0 34px rgba(153, 246, 228, .05),
                        0 0 0 68px rgba(153, 246, 228, .035);
            pointer-events: none;
        }

        .dashboard-hero-copy {
            position: relative;
            z-index: 1;
            max-width: 720px;
        }

        .dashboard-eyebrow {
            margin-bottom: .7rem;
            color: #99f6e4;
            font-size: .72rem;
            font-weight: 700;
            letter-spacing: .14em;
        }

        .dashboard-hero h1 {
            margin: 0;
            color: #fff !important;
            font-size: clamp(2rem, 4vw, 2.75rem);
            line-height: 1.1;
        }

        .dashboard-hero p {
            max-width: 620px;
            margin: .8rem 0 .85rem;
            color: #ccfbf1;
            font-size: .98rem;
            line-height: 1.6;
        }

        .dashboard-session-meta {
            color: #99f6e4;
            font-size: .8rem;
        }

        .dashboard-status-pill {
            position: relative;
            z-index: 1;
            display: inline-flex;
            flex: 0 0 auto;
            align-items: center;
            gap: .5rem;
            padding: .5rem .85rem;
            border: 1px solid rgba(204, 251, 241, .32);
            border-radius: 999px;
            background: rgba(4, 47, 46, .45);
            color: #f0fdfa;
            font-size: .75rem;
            font-weight: 700;
            letter-spacing: .06em;
        }

        .dashboard-status-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: #34d399;
            box-shadow: 0 0 0 4px rgba(52, 211, 153, .18);
        }

        .hero-chip-row {
            display: flex;
            flex-wrap: wrap;
            gap: .55rem;
            margin-top: .95rem;
        }

        .hero-chip {
            display: inline-flex;
            align-items: center;
            gap: .35rem;
            padding: .34rem .72rem;
            border: 1px solid rgba(153, 246, 228, .28);
            border-radius: 999px;
            background: rgba(4, 47, 46, .42);
            color: #ecfdf5;
            font-size: .74rem;
            font-weight: 600;
        }

        /* 4-Stage Pipeline Telemetry Strip */
        .pipeline-strip {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: .75rem;
            margin: .85rem 0 1.25rem;
        }

        .pipeline-node {
            padding: .85rem 1rem;
            border: 1px solid #dbe4e2;
            border-left: 3px solid #0f766e;
            border-radius: 14px;
            background: #ffffff;
            box-shadow: 0 3px 10px rgba(15, 23, 42, .035);
        }

        .pipeline-step-kicker {
            color: #0f766e;
            font-size: .64rem;
            font-weight: 800;
            letter-spacing: .1em;
            margin-bottom: .22rem;
        }

        .pipeline-step-title {
            color: #0f172a;
            font-size: .9rem;
            font-weight: 700;
            margin-bottom: .18rem;
        }

        .pipeline-step-stat {
            color: #64748b;
            font-size: .76rem;
        }

        @media (max-width: 900px) {
            .pipeline-strip {
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }
        }

        /* Executive metric tiles */
        [data-testid="stMetric"] {
            background-color: #ffffff;
            border: 1px solid #dbe4e2;
            border-top: 3px solid #0f766e;
            border-radius: 16px;
            padding: 16px 18px;
            box-shadow: 0 4px 14px rgba(15, 23, 42, .04);
            transition: transform .18s ease, border-color .18s ease, box-shadow .18s ease;
        }

        [data-testid="stMetric"]:hover {
            transform: translateY(-2px);
            border-color: #5eead4;
            border-top-color: #0d9488;
            box-shadow: 0 10px 24px rgba(15, 118, 110, .10);
        }

        [data-testid="stMetricLabel"] p {
            color: #64748b;
            font-size: .78rem;
            font-weight: 600;
        }

        [data-testid="stMetricValue"] {
            color: #0f172a;
            font-weight: 700;
            font-variant-numeric: tabular-nums;
        }

        /* Controls, containers & alerts */
        .stButton > button, .stDownloadButton > button {
            min-height: 44px;
            border-radius: 11px;
            font-weight: 600;
            transition: transform .16s ease, box-shadow .16s ease, border-color .16s ease;
        }

        .stButton > button:hover, .stDownloadButton > button:hover {
            transform: translateY(-1px);
            border-color: #2dd4bf;
            box-shadow: 0 6px 16px rgba(15, 118, 110, .12);
        }

        [data-testid="stVerticalBlockBorderWrapper"] {
            background-color: #ffffff;
            border-radius: 16px !important;
            border-color: #dbe4e2 !important;
            box-shadow: 0 4px 16px rgba(15, 23, 42, .035);
        }

        [data-testid="stAlert"] {
            border-radius: 14px;
        }

        h1 {
            letter-spacing: -0.035em;
            font-weight: 700 !important;
        }

        @media (max-width: 700px) {
            .block-container {
                padding: 1rem 1rem 2.5rem;
            }

            .dashboard-hero {
                flex-direction: column-reverse;
                gap: 1rem;
                border-radius: 18px;
            }

            .dashboard-status-pill {
                align-self: flex-start;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def get_plotly_theme():
    """Returns a cohesive, crisp light-mode layout dictionary for Plotly charts."""
    return dict(
        template="plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="Plus Jakarta Sans, sans-serif",
            color="#334155",
            size=12,
        ),
        hoverlabel=dict(
            bgcolor="#ffffff",
            bordercolor="#99f6e4",
            font=dict(color="#0f172a", size=12),
        ),
        margin=dict(t=28, b=24, l=28, r=20),
    )
