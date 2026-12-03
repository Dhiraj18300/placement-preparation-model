from flask import Blueprint

bp = Blueprint("coding", __name__, url_prefix="/coding")

from app.coding import routes  # noqa: E402,F401
