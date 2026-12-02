import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db


class TestEstoque(unittest.TestCase):
    def setUp(self):
        self.conn = db.conectar(":memory:")
        db.iniciar(self.conn)

    def tearDown(self):
        self.conn.close()

    def novo(self, codigo="A-1", nome="Caneta", qtd=10, minimo=5, preco="2,50"):
        return db.criar_produto(self.conn, codigo, nome, qtd, minimo, preco)

    def test_criar_produto_normaliza_codigo_e_registra_estoque_inicial(self):
        pid = self.novo(codigo=" can-001 ")
        produto = db.obter_produto(self.conn, pid)
        self.assertEqual(produto["codigo"], "CAN-001")
        self.assertEqual(produto["preco"], 2.5)
        historico = db.listar_movimentacoes(self.conn)
        self.assertEqual(len(historico), 1)
        self.assertEqual(historico[0]["motivo"], "Estoque inicial")

    def test_codigo_duplicado(self):
        self.novo(codigo="X-1")
        with self.assertRaises(db.CodigoDuplicado):
            self.novo(codigo="x-1", nome="Outro")

    def test_validacoes(self):
        with self.assertRaises(db.ErroDeValidacao):
            db.criar_produto(self.conn, "", "Sem código")
        with self.assertRaises(db.ErroDeValidacao):
            db.criar_produto(self.conn, "A", "Neg", quantidade=-1)
        with self.assertRaises(db.ErroDeValidacao):
            db.criar_produto(self.conn, "B", "Texto", quantidade="abc")
        with self.assertRaises(db.ErroDeValidacao):
            db.criar_produto(self.conn, "C", "Preço", preco="-5")

    def test_parse_preco(self):
        self.assertEqual(db.parse_preco("12,50"), 12.5)
        self.assertEqual(db.parse_preco("1.234,56"), 1234.56)
        self.assertEqual(db.parse_preco("12.50"), 12.5)
        self.assertEqual(db.parse_preco(""), 0.0)

    def test_status(self):
        self.assertEqual(db.status(0, 5), "sem_estoque")
        self.assertEqual(db.status(5, 5), "baixo")
        self.assertEqual(db.status(6, 5), "ok")
        self.assertEqual(db.status(1, 0), "ok")

    def test_entrada_e_saida(self):
        pid = self.novo(qtd=10)
        self.assertEqual(db.movimentar(self.conn, pid, "entrada", 5), 15)
        self.assertEqual(db.movimentar(self.conn, pid, "saida", 3, "Venda"), 12)
        self.assertEqual(db.obter_produto(self.conn, pid)["quantidade"], 12)
        self.assertEqual(db.listar_movimentacoes(self.conn)[0]["motivo"], "Venda")

    def test_saida_maior_que_estoque_nao_altera_nada(self):
        pid = self.novo(qtd=4)
        with self.assertRaises(db.ErroDeValidacao):
            db.movimentar(self.conn, pid, "saida", 5)
        self.assertEqual(db.obter_produto(self.conn, pid)["quantidade"], 4)
        self.assertEqual(len(db.listar_movimentacoes(self.conn)), 1)

    def test_movimentar_valida_tipo_e_quantidade(self):
        pid = self.novo()
        for tipo, qtd in [("transferencia", 1), ("entrada", 0), ("entrada", "x")]:
            with self.assertRaises(db.ErroDeValidacao):
                db.movimentar(self.conn, pid, tipo, qtd)
        with self.assertRaises(db.ErroDeValidacao):
            db.movimentar(self.conn, 999, "entrada", 1)

    def test_alertas_e_ordem(self):
        self.novo("OK-1", "Produto ok", qtd=50, minimo=10)
        self.novo("BX-1", "Produto baixo", qtd=3, minimo=10)
        self.novo("ZR-1", "Produto zerado", qtd=0, minimo=10)
        todos = db.listar_produtos(self.conn)
        self.assertEqual([p["status"] for p in todos], ["sem_estoque", "baixo", "ok"])
        alertas = db.listar_produtos(self.conn, so_alerta=True)
        self.assertEqual({p["codigo"] for p in alertas}, {"BX-1", "ZR-1"})

    def test_busca(self):
        self.novo("CAN-1", "Caneta azul")
        self.novo("CAD-1", "Caderno")
        self.assertEqual(len(db.listar_produtos(self.conn, busca="cane")), 1)
        self.assertEqual(len(db.listar_produtos(self.conn, busca="CAD")), 1)

    def test_resumo(self):
        self.novo("A", "A", qtd=10, minimo=5, preco="2")
        self.novo("B", "B", qtd=3, minimo=5, preco="10")
        self.novo("C", "C", qtd=0, minimo=5, preco="1")
        r = db.resumo(self.conn)
        self.assertEqual(r["total"], 3)
        self.assertEqual(r["unidades"], 13)
        self.assertEqual(r["valor"], 50.0)
        self.assertEqual((r["baixos"], r["zerados"]), (1, 1))

    def test_atualizar_e_excluir(self):
        pid = self.novo()
        db.atualizar_produto(self.conn, pid, "novo-cod", "Novo nome", 7, "9,90")
        produto = db.obter_produto(self.conn, pid)
        self.assertEqual((produto["codigo"], produto["nome"], produto["minimo"]), ("NOVO-COD", "Novo nome", 7))
        self.assertTrue(db.excluir_produto(self.conn, pid))
        self.assertFalse(db.excluir_produto(self.conn, pid))
        self.assertEqual(db.listar_movimentacoes(self.conn), [])  # histórico apagado junto


if __name__ == "__main__":
    unittest.main()
