from flask import Flask, redirect, url_for
from rutas import bp

app = Flask(__name__)
app.secret_key = "clave-de-desarrollo"
app.register_blueprint(bp)


@app.route("/")
def inicio():
    return redirect(url_for("rutas.activas"))


if __name__ == "__main__":
    app.run(debug=True)
