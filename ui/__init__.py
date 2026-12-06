"""Expose the Streamlit pages so the app router can import them from one place."""

from .upload import render_upload_page
from .dashboard import render_dashboard_page
from .results import render_results_page
from .review import render_review_page
from .report import render_report_page
from .evaluation import render_evaluation_page

__all__ = [
    "render_upload_page",
    "render_dashboard_page",
    "render_results_page",
    "render_review_page",
    "render_report_page",
    "render_evaluation_page",
]
