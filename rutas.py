from flask import Blueprint, render_template
import redis_service

bp = Blueprint("rutas", __name__)


@bp.route("/activas")
def activas():
    promociones = redis_service.listar_activas()
    return render_template("activas.html", promociones=promociones)

# Frank: agrega aquí el resto de rutas