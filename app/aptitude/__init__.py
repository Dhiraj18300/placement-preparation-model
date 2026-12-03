from flask import Blueprint

bp = Blueprint("aptitude", __name__, url_prefix="/aptitude")

from app.aptitude import routes  # noqa: E402,F401
