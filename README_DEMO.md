# FranCakes Demo (Protótipo Independente)

Protótipo demonstrativo da plataforma FranCakes (loja + painel administrativo), preparado para execução local no Windows e publicação em repositório Git.

> Este repositório é **independente** do projeto original. Não reutiliza banco, credenciais nem configurações de produção do projeto de referência.

## Funcionalidades (demo)
- Painel administrativo (clientes, catálogo, pedidos, produção, estoque, financeiro, etc.)
- Loja pública: home, cardápio, página de produto
- Personalização de bolos (opções) com prévia dinâmica no frontend
- Carrinho, checkout demonstrativo (sem pagamento real)
- Dados fictícios (seed) e banco SQLite local para desenvolvimento

## Requisitos
- Python 3.12+ (recomendado)
- Windows 11 / Linux / macOS (instruções abaixo focadas em PowerShell no Windows)

## Executar localmente (Windows PowerShell)
```powershell
cd C:\Users\kitiz\Documents\francakes-demo
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python seed_demo.py
python manage.py runserver 8001
```

Acessos:
- Site: http://127.0.0.1:8001/
- Health: http://127.0.0.1:8001/health/
- Painel: http://127.0.0.1:8001/painel/login/

Usuário demo: `admin@francakes.demo` / `AdminDemo123!`

## Reiniciar base demo
```powershell
Remove-Item db.sqlite3 -ErrorAction SilentlyContinue
python manage.py migrate
python seed_demo.py
```

## Variáveis de ambiente (produção)
Copie `.env.example` (se existir) ou defina no ambiente:
- `SECRET_KEY` (obrigatório em produção)
- `DJANGO_SETTINGS_MODULE` (ex.: `config.settings.production`)
- `ALLOWED_HOSTS` (separados por vírgula)
- `DATABASE_URL` (PostgreSQL em produção; SQLite não recomendado)
- `CSRF_TRUSTED_ORIGINS` (se aplicável ao seu host)

## Publicação
Este projeto pode ser publicado no GitHub e implantado em plataformas que suportem Python/Django (ex.: Render, Railway, Fly.io). Deploy em **Vercel** para Django completo geralmente exige adaptações (funções serverless + Postgres externo) e pode não ser ideal para todos os fluxos.

## Licença
Uso demonstrativo.