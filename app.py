"""Painel de controle de estoque (Flask + SQLite)."""
import hmac
import os
import secrets
from datetime import datetime
from pathlib import Path

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

import db

STATUS_ROTULOS = {"ok": "OK", "baixo": "Estoque baixo", "sem_estoque": "Sem estoque"}


def brl(valor):
    texto = f"{valor:,.2f}"
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def data_br(texto):
    try:
        return datetime.strptime(texto, "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return texto


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-troque-esta-chave"),
        DATABASE=str(Path(app.instance_path) / "estoque.db"),
    )
    if config:
        app.config.update(config)

    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    conn = db.conectar(app.config["DATABASE"])
    db.iniciar(conn)
    conn.close()

    def get_db():
        if "db" not in g:
            g.db = db.conectar(app.config["DATABASE"])
        return g.db

    @app.teardown_appcontext
    def fechar_db(_erro):
        conexao = g.pop("db", None)
        if conexao is not None:
            conexao.close()

    # ---------- proteção contra CSRF ----------
    def token_csrf():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(16)
        return session["csrf_token"]

    @app.before_request
    def proteger_formularios():
        if request.method == "POST":
            enviado = request.form.get("csrf_token", "").encode()
            esperado = session.get("csrf_token", "").encode()
            if not esperado or not hmac.compare_digest(enviado, esperado):
                abort(400, "Formulário expirado. Recarregue a página e tente de novo.")

    app.jinja_env.globals.update(csrf_token=token_csrf, rotulos=STATUS_ROTULOS)
    app.jinja_env.filters.update(brl=brl, data_br=data_br)

    # ---------- páginas ----------
    @app.get("/")
    def index():
        busca = request.args.get("q", "")
        so_alerta = request.args.get("alerta") == "1"
        conexao = get_db()
        return render_template(
            "index.html",
            resumo=db.resumo(conexao),
            alertas=db.listar_produtos(conexao, so_alerta=True),
            produtos=db.listar_produtos(conexao, busca, so_alerta),
            busca=busca,
            so_alerta=so_alerta,
        )

    @app.route("/produtos/novo", methods=["GET", "POST"])
    def novo_produto():
        if request.method == "POST":
            try:
                db.criar_produto(
                    get_db(),
                    request.form.get("codigo"),
                    request.form.get("nome"),
                    request.form.get("quantidade"),
                    request.form.get("minimo"),
                    request.form.get("preco"),
                )
            except db.ErroDeValidacao as erro:
                flash(str(erro), "erro")
                return render_template("form.html", produto=None, valores=request.form), 400
            flash("Produto cadastrado!", "ok")
            return redirect(url_for("index"))
        return render_template("form.html", produto=None, valores={})

    @app.route("/produtos/<int:produto_id>/editar", methods=["GET", "POST"])
    def editar_produto(produto_id):
        produto = db.obter_produto(get_db(), produto_id)
        if produto is None:
            abort(404)
        if request.method == "POST":
            try:
                db.atualizar_produto(
                    get_db(),
                    produto_id,
                    request.form.get("codigo"),
                    request.form.get("nome"),
                    request.form.get("minimo"),
                    request.form.get("preco"),
                )
            except db.ErroDeValidacao as erro:
                flash(str(erro), "erro")
                return render_template("form.html", produto=produto, valores=request.form), 400
            flash("Produto atualizado!", "ok")
            return redirect(url_for("index"))
        return render_template("form.html", produto=produto, valores=produto)

    @app.post("/produtos/<int:produto_id>/movimentar")
    def movimentar(produto_id):
        try:
            nova = db.movimentar(
                get_db(), produto_id, request.form.get("tipo"), request.form.get("quantidade"), request.form.get("motivo")
            )
            flash(f"Movimentação registrada. Estoque atual: {nova}.", "ok")
        except db.ErroDeValidacao as erro:
            flash(str(erro), "erro")
        return redirect(request.referrer or url_for("index"))

    @app.post("/produtos/<int:produto_id>/excluir")
    def excluir_produto(produto_id):
        if db.excluir_produto(get_db(), produto_id):
            flash("Produto excluído.", "ok")
        else:
            flash("Produto não encontrado.", "erro")
        return redirect(url_for("index"))

    @app.get("/movimentacoes")
    def movimentacoes():
        return render_template("movimentacoes.html", itens=db.listar_movimentacoes(get_db()))

    # ---------- comando para criar dados de exemplo ----------
    @app.cli.command("seed")
    def seed():
        """Cadastra produtos de exemplo: flask --app app seed"""
        conexao = db.conectar(app.config["DATABASE"])
        if db.resumo(conexao)["total"]:
            print("O banco já tem produtos; nada foi feito.")
            return
        exemplos = [
            ("CAN-001", "Caneta azul", 120, 30, "2,50"),
            ("CAD-200", "Caderno 200 folhas", 8, 15, "18,90"),
            ("MOU-010", "Mouse sem fio", 0, 5, "49,90"),
            ("TEC-020", "Teclado USB", 22, 10, "79,00"),
            ("PAP-A4", "Papel A4 (resma)", 14, 20, "27,50"),
            ("GRA-005", "Grampeador", 40, 10, "22,00"),
            ("PEN-032", "Pen drive 32GB", 12, 10, "39,90"),
            ("MOC-001", "Mochila", 18, 8, "129,90"),
        ]
        ids = {}
        for codigo, nome, qtd, minimo, preco in exemplos:
            ids[codigo] = db.criar_produto(conexao, codigo, nome, qtd, minimo, preco)
        db.movimentar(conexao, ids["CAN-001"], "saida", 25, "Venda")
        db.movimentar(conexao, ids["TEC-020"], "saida", 3, "Venda")
        db.movimentar(conexao, ids["PEN-032"], "saida", 7, "Venda")
        db.movimentar(conexao, ids["MOC-001"], "entrada", 10, "Reposição")
        conexao.close()
        print("Produtos de exemplo cadastrados.")

    return app


if __name__ == "__main__":
    create_app().run(debug=True)
