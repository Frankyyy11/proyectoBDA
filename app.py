from flask import Flask, render_template, redirect, url_for
import redis_service

app = Flask(__name__)
app.secret_key = "clave-de-desarrollo"


@app.route("/")
def inicio():
    return redirect(url_for("activas"))


@app.route("/activas")
def activas():
    promociones = redis_service.listar_activas()
    return render_template("activas.html", promociones=promociones)


if __name__ == "__main__":
    app.run(debug=True)