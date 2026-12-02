import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    from app import create_app
except ImportError:  # Flask não instalado
    create_app = None

import db


@unittest.skipIf(create_app is None, "Flask não está instalado")
class TestApp(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.app = create_app({"DATABASE": str(Path(self.pasta.name) / "t.db"), "TESTING": True})
        self.client = self.app.test_client()
        with self.client.session_transaction() as sessao:
            sessao["csrf_token"] = "tok"

    def tearDown(self):
        self.pasta.cleanup()

    def post(self, url, **dados):
        return self.client.post(url, data={"csrf_token": "tok", **dados}, follow_redirects=True)

    def test_painel_abre_vazio(self):
        resposta = self.client.get("/")
        self.assertEqual(resposta.status_code, 200)
        self.assertIn("Nenhum produto encontrado", resposta.get_data(as_text=True))

    def test_cadastro_e_alerta_de_estoque_baixo(self):
        resposta = self.post("/produtos/novo", codigo="can-1", nome="Caneta", quantidade="3", minimo="10", preco="2,50")
        html = resposta.get_data(as_text=True)
        self.assertIn("Produto cadastrado", html)
        self.assertIn("Alertas de estoque", html)
        self.assertIn("restam 3", html)

    def test_saida_maior_que_estoque_mostra_erro(self):
        self.post("/produtos/novo", codigo="a", nome="Item", quantidade="2", minimo="1", preco="1")
        html = self.post("/produtos/1/movimentar", tipo="saida", quantidade="5").get_data(as_text=True)
        self.assertIn("Estoque insuficiente", html)

    def test_entrada_atualiza_quantidade(self):
        self.post("/produtos/novo", codigo="a", nome="Item", quantidade="2", minimo="5", preco="1")
        html = self.post("/produtos/1/movimentar", tipo="entrada", quantidade="10").get_data(as_text=True)
        self.assertIn("Estoque atual: 12", html)
        self.assertNotIn("Alertas de estoque", html)

    def test_codigo_duplicado_mostra_erro(self):
        self.post("/produtos/novo", codigo="a", nome="Item")
        resposta = self.post("/produtos/novo", codigo="A", nome="Outro")
        self.assertIn("Já existe um produto", resposta.get_data(as_text=True))

    def test_post_sem_token_csrf_e_recusado(self):
        resposta = self.client.post("/produtos/novo", data={"codigo": "x", "nome": "y"})
        self.assertEqual(resposta.status_code, 400)

    def test_excluir_e_pagina_inexistente(self):
        self.post("/produtos/novo", codigo="a", nome="Item")
        self.assertIn("Produto excluído", self.post("/produtos/1/excluir").get_data(as_text=True))
        self.assertEqual(self.client.get("/produtos/99/editar").status_code, 404)

    def test_nome_com_html_e_escapado(self):
        self.post("/produtos/novo", codigo="x", nome="<script>alert(1)</script>")
        html = self.client.get("/").get_data(as_text=True)
        self.assertNotIn("<script>alert(1)</script>", html)

    def test_movimentacoes_lista_historico(self):
        self.post("/produtos/novo", codigo="a", nome="Item", quantidade="5")
        html = self.client.get("/movimentacoes").get_data(as_text=True)
        self.assertIn("Estoque inicial", html)


if __name__ == "__main__":
    unittest.main()
