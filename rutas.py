from flask import Blueprint, flash, redirect, render_template, request, url_for
from pymongo.errors import PyMongoError

import cargar_service
import cupones_service
import mongo_service
import redis_service

bp = Blueprint("rutas", __name__)


@bp.route("/activas")
def activas():
    promociones = redis_service.listar_activas()
    return render_template("activas.html", promociones=promociones)


# ---------- F1: carga inicial ----------
@bp.route("/cargar", methods=["GET", "POST"])
def cargar():
    if request.method == "POST":
        archivo = request.files.get("archivo")
        if not archivo or not archivo.filename:
            flash("Debe seleccionar un archivo JSON", "error")
            return redirect(url_for("rutas.cargar"))
        try:
            promociones = cargar_service.normalizar_promociones(archivo.read())
            cantidad = mongo_service.cargar_promociones(promociones)
        except ValueError as e:
            flash(str(e), "error")
        except PyMongoError:
            flash("No se pudo guardar en MongoDB", "error")
        else:
            flash(f"Se cargaron {cantidad} promociones en el catálogo", "ok")
        return redirect(url_for("rutas.cargar"))
    return render_template("cargar.html")


# ---------- F2: activar promoción ----------
@bp.route("/activar", methods=["GET", "POST"])
def activar():
    catalogo = mongo_service.listar_catalogo()
    if request.method == "POST":
        promo_id = request.form.get("promo_id", "")
        promo = next((p for p in catalogo if str(p["id"]) == promo_id), None)
        try:
            cupones = int(request.form.get("cupones", ""))
            minutos = int(request.form.get("minutos", ""))
        except ValueError:
            flash("Cantidad de cupones y duración deben ser números", "error")
            return redirect(url_for("rutas.activar"))
        if promo is None:
            flash("La promoción no existe en el catálogo", "error")
            return redirect(url_for("rutas.activar"))
        ok, mensaje = redis_service.activar_promocion(
            promo_id, promo["nombre"], promo["departamento"], cupones, minutos
        )
        flash(mensaje, "ok" if ok else "error")
        return redirect(url_for("rutas.activar"))
    return render_template("activar.html", catalogo=catalogo)


# ---------- F4: obtener cupón ----------
@bp.route("/obtener-cupon", methods=["GET", "POST"])
def obtener_cupon():
    codigo, cliente = None, ""
    if request.method == "POST":
        cliente = request.form.get("cliente", "")
        ok, mensaje, datos = cupones_service.obtener_cupon(
            cliente, request.form.get("promo_id", "")
        )
        if ok:
            codigo = datos["codigo"]
            flash(f"{mensaje}. Cupones restantes de la promoción: {datos['restantes']}", "ok")
            cliente = ""
        else:
            flash(mensaje, "error")
    return render_template(
        "obtener_cupon.html",
        promociones=redis_service.listar_activas(), codigo=codigo, cliente=cliente,
    )


# ---------- F5: consultar cupones por departamento ----------
@bp.route("/consultar")
def consultar():
    return render_template("consultar.html", filas=mongo_service.consultar_por_departamento())
