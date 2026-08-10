"""Template and static-asset resolution for the server-rendered dashboard."""

import calendar
from pathlib import Path

from starlette.templating import Jinja2Templates

WEB_PACKAGE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = WEB_PACKAGE_DIR.parent / "templates"
STATIC_DIR = WEB_PACKAGE_DIR.parent / "static"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
templates.env.filters["month_name"] = calendar.month_name.__getitem__
