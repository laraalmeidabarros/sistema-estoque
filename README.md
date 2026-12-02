# 📦 Sistema de Controle de Estoque

Painel web para cadastrar produtos, controlar entradas e saídas e receber **alertas de estoque baixo**. Feito com Python, Flask e SQLite.

## Funcionalidades
- ➕ Cadastro de produtos (código, nome, quantidade inicial, estoque mínimo e preço)
- 🔄 Entrada e saída de quantidade direto na tabela, com bloqueio de saída maior que o estoque
- ⚠️ Alertas: produtos com quantidade igual ou abaixo do mínimo aparecem em destaque no painel (e os que acabaram, como "Sem estoque")
- 📊 Cartões-resumo: produtos, unidades, valor total em estoque e itens que precisam de reposição
- 🔎 Busca por nome ou código e filtro "só alertas"
- 🧾 Histórico das últimas movimentações
- ✏️ Edição e exclusão de produtos
- 🔒 Proteção contra CSRF nos formulários e escape automático de HTML
- 🌗 Tema claro/escuro automático
- ✅ Testes automatizados (`unittest`) + GitHub Actions

## Tecnologias
Python 3.10+, Flask, SQLite (módulo `sqlite3` do Python), Jinja2, HTML e CSS

## Como rodar
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Abra http://127.0.0.1:5000 no navegador. O banco é criado sozinho em `instance/estoque.db`.

Para ver o painel já com dados de exemplo:
```bash
flask --app app seed
```

## Testes
```bash
python -m unittest discover -s tests -v
```

## Como o alerta funciona
| Situação | Status |
|---|---|
| quantidade = 0 | 🔴 Sem estoque |
| 0 < quantidade ≤ mínimo | 🟠 Estoque baixo |
| quantidade > mínimo | 🟢 OK |

## Estrutura
```
app.py            # rotas Flask, CSRF e comando seed
db.py             # SQLite e regras do estoque (sem Flask, fácil de testar)
templates/        # páginas HTML (Jinja2)
static/style.css  # visual
tests/            # testes do banco e das rotas
```

## Observações
- Projeto pensado para uso local e estudo. Antes de colocar na internet, defina uma chave secreta (`SECRET_KEY`), adicione login de usuários e use um servidor de produção (como Gunicorn).
- A quantidade só muda por entradas e saídas, assim todo ajuste fica registrado no histórico.

## Ideias para evoluir
- Login de usuários
- Categorias e fornecedores
- Exportar relatório em CSV
- Gráfico de movimentações por período
- Enviar o alerta de estoque baixo por e-mail ou Telegram
