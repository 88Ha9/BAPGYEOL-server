"""web/ 폴더의 HTML·JS를 API와 같은 주소에서 내려준다. 그래서 CORS가 필요 없다."""
from flask import Blueprint, abort, current_app, send_from_directory

bp = Blueprint("web", __name__)


@bp.get("/")
def index():
    return send_from_directory(current_app.config["WEB_DIR"], "index.html")


@bp.get("/<path:path>")
def static_file(path):
    if path == "api" or path.startswith("api/"):  # 없는 API는 JSON 404
        abort(404)
    return send_from_directory(current_app.config["WEB_DIR"], path)
