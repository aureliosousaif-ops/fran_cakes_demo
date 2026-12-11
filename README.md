# FranCakes Demo (Protótipo Independente)

Protótipo demonstrativo da plataforma FranCakes (loja + painel administrativo), independente do projeto original.

## Rodar local (Windows PowerShell)
```powershell
cd C:\Users\kitiz\Documents\francakes-demo
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python seed_demo.py
python manage.py runserver 8001
```

- Site: http://127.0.0.1:8001/
- Painel: http://127.0.0.1:8001/painel/login/
- Login demo: `admin@francakes.demo` / `AdminDemo123!`

## O que inclui
- Painel admin, catálogo, pedidos, produção, estoque, financeiro
- Loja pública + personalização de bolos (opções) + carrinho/checkout demonstrativo
- Banco SQLite local via `seed_demo.py`

## Deploy
Recomendado: Render / Railway / Fly.io (Django + Postgres). A Vercel pode exigir adaptações significativas para Django (serverless + banco externo); veja `INSTRUCOES_DEMO.md` e `RELATORIO_DEMO.md`.

## Segurança
Não versione `.env`, segredos, `db.sqlite3` nem `.venv` (ver `.gitignore`).
