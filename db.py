"""Banco SQLite e regras do estoque. Não depende do Flask, então é fácil de testar."""
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS produtos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE,
    nome TEXT NOT NULL,
    quantidade INTEGER NOT NULL DEFAULT 0 CHECK (quantidade >= 0),
    minimo INTEGER NOT NULL DEFAULT 0 CHECK (minimo >= 0),
    preco REAL NOT NULL DEFAULT 0 CHECK (preco >= 0),
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE TABLE IF NOT EXISTS movimentacoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    produto_id INTEGER NOT NULL REFERENCES produtos(id) ON DELETE CASCADE,
    tipo TEXT NOT NULL CHECK (tipo IN ('entrada', 'saida')),
    quantidade INTEGER NOT NULL CHECK (quantidade > 0),
    motivo TEXT NOT NULL DEFAULT '',
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""


class ErroDeValidacao(ValueError):
    """Erro com mensagem amigável para mostrar ao usuário."""


class CodigoDuplicado(ErroDeValidacao):
    pass


def conectar(caminho):
    conn = sqlite3.connect(caminho)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def iniciar(conn):
    conn.executescript(SCHEMA)


# ---------- validação ----------
def _texto(valor, campo, maximo=80):
    texto = str(valor or "").strip()
    if not texto:
        raise ErroDeValidacao(f"{campo}: preencha este campo.")
    if len(texto) > maximo:
        raise ErroDeValidacao(f"{campo}: use no máximo {maximo} caracteres.")
    return texto


def _inteiro(valor, campo, minimo=0):
    texto = str(valor).strip() if valor is not None else ""
    if texto == "":
        texto = "0" if minimo == 0 else texto
    try:
        numero = int(texto)
    except ValueError:
        raise ErroDeValidacao(f"{campo}: digite um número inteiro.") from None
    if numero < minimo:
        raise ErroDeValidacao(f"{campo}: o valor mínimo é {minimo}.")
    return numero


def parse_preco(valor):
    """'12,50' -> 12.5 | '1.234,56' -> 1234.56 | '12.50' -> 12.5 | vazio -> 0."""
    texto = str(valor or "").strip()
    if not texto:
        return 0.0
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        numero = float(texto)
    except ValueError:
        raise ErroDeValidacao("Preço: digite um valor, como 12,50.") from None
    if numero < 0 or numero != numero or numero == float("inf"):
        raise ErroDeValidacao("Preço: digite um valor válido, maior ou igual a zero.")
    return round(numero, 2)


def status(quantidade, minimo):
    """'sem_estoque', 'baixo' (quantidade <= mínimo) ou 'ok'."""
    if quantidade == 0:
        return "sem_estoque"
    if quantidade <= minimo:
        return "baixo"
    return "ok"


_ORDEM = {"sem_estoque": 0, "baixo": 1, "ok": 2}


# ---------- produtos ----------
def criar_produto(conn, codigo, nome, quantidade=0, minimo=0, preco=0):
    codigo = _texto(codigo, "Código", 30).upper()
    nome = _texto(nome, "Nome")
    quantidade = _inteiro(quantidade, "Quantidade")
    minimo = _inteiro(minimo, "Estoque mínimo")
    preco = parse_preco(preco)
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO produtos (codigo, nome, quantidade, minimo, preco) VALUES (?, ?, ?, ?, ?)",
                (codigo, nome, quantidade, minimo, preco),
            )
            if quantidade > 0:
                conn.execute(
                    "INSERT INTO movimentacoes (produto_id, tipo, quantidade, motivo) VALUES (?, 'entrada', ?, 'Estoque inicial')",
                    (cur.lastrowid, quantidade),
                )
            return cur.lastrowid
    except sqlite3.IntegrityError:
        raise CodigoDuplicado(f"Já existe um produto com o código {codigo}.") from None


def atualizar_produto(conn, produto_id, codigo, nome, minimo, preco):
    codigo = _texto(codigo, "Código", 30).upper()
    nome = _texto(nome, "Nome")
    minimo = _inteiro(minimo, "Estoque mínimo")
    preco = parse_preco(preco)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE produtos SET codigo = ?, nome = ?, minimo = ?, preco = ? WHERE id = ?",
                (codigo, nome, minimo, preco, produto_id),
            )
    except sqlite3.IntegrityError:
        raise CodigoDuplicado(f"Já existe um produto com o código {codigo}.") from None
    if cur.rowcount == 0:
        raise ErroDeValidacao("Produto não encontrado.")


def obter_produto(conn, produto_id):
    row = conn.execute("SELECT * FROM produtos WHERE id = ?", (produto_id,)).fetchone()
    if row is None:
        return None
    produto = dict(row)
    produto["status"] = status(produto["quantidade"], produto["minimo"])
    return produto


def listar_produtos(conn, busca="", so_alerta=False):
    """Lista produtos; os que precisam de atenção aparecem primeiro."""
    sql = "SELECT * FROM produtos WHERE 1 = 1"
    params = []
    if busca.strip():
        sql += " AND (nome LIKE ? OR codigo LIKE ?)"
        params += [f"%{busca.strip()}%"] * 2
    if so_alerta:
        sql += " AND quantidade <= minimo"
    produtos = []
    for row in conn.execute(sql, params):
        produto = dict(row)
        produto["status"] = status(produto["quantidade"], produto["minimo"])
        produtos.append(produto)
    produtos.sort(key=lambda p: (_ORDEM[p["status"]], p["nome"].lower()))
    return produtos


def excluir_produto(conn, produto_id):
    with conn:
        cur = conn.execute("DELETE FROM produtos WHERE id = ?", (produto_id,))
    return cur.rowcount > 0


# ---------- movimentações ----------
def movimentar(conn, produto_id, tipo, quantidade, motivo=""):
    """Registra entrada ou saída e devolve a nova quantidade em estoque."""
    if tipo not in ("entrada", "saida"):
        raise ErroDeValidacao("Tipo de movimentação inválido.")
    quantidade = _inteiro(quantidade, "Quantidade", minimo=1)
    motivo = str(motivo or "").strip()[:120] or ("Entrada manual" if tipo == "entrada" else "Saída manual")
    with conn:
        row = conn.execute("SELECT quantidade FROM produtos WHERE id = ?", (produto_id,)).fetchone()
        if row is None:
            raise ErroDeValidacao("Produto não encontrado.")
        atual = row["quantidade"]
        nova = atual + quantidade if tipo == "entrada" else atual - quantidade
        if nova < 0:
            raise ErroDeValidacao(f"Estoque insuficiente: há apenas {atual} unidade(s).")
        conn.execute("UPDATE produtos SET quantidade = ? WHERE id = ?", (nova, produto_id))
        conn.execute(
            "INSERT INTO movimentacoes (produto_id, tipo, quantidade, motivo) VALUES (?, ?, ?, ?)",
            (produto_id, tipo, quantidade, motivo),
        )
    return nova


def listar_movimentacoes(conn, limite=50):
    rows = conn.execute(
        """SELECT m.*, p.nome, p.codigo FROM movimentacoes m
           JOIN produtos p ON p.id = m.produto_id
           ORDER BY m.id DESC LIMIT ?""",
        (limite,),
    )
    return [dict(r) for r in rows]


def resumo(conn):
    row = conn.execute(
        """SELECT COUNT(*) AS total,
                  COALESCE(SUM(quantidade), 0) AS unidades,
                  COALESCE(SUM(quantidade * preco), 0) AS valor,
                  COALESCE(SUM(quantidade = 0), 0) AS zerados,
                  COALESCE(SUM(quantidade > 0 AND quantidade <= minimo), 0) AS baixos
           FROM produtos"""
    ).fetchone()
    return {
        "total": row["total"],
        "unidades": row["unidades"],
        "valor": round(row["valor"], 2),
        "zerados": row["zerados"],
        "baixos": row["baixos"],
    }
