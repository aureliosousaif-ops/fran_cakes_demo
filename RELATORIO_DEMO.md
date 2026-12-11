# Relatório — FranCakes Demo (Protótipo Independente)

## 1) Aplicação independente (criada)
- Caminho: `C:\Users\kitiz\Documents\francakes-demo`
- Estrutura copiada a partir do projeto original (Django), com banco, venv e arquivos de demo próprios.
- Não utiliza o banco nem configurações do projeto original.

## 2) Stack / execução
- Django (conforme `requirements.txt` do original), SQLite.
- Execução local Windows (PowerShell), sem Docker/WSL/VPS.
- Comando (exemplo): `cd C:\Users\kitiz\Documents\francakes-demo; .venv\Scripts\python manage.py runserver 8001`

## 3) Banco demonstrativo populado
- Migrações aplicadas com sucesso (`manage.py migrate`).
- Script de seed executado (`seed_demo.py`) criando dados coerentes entre módulos (clientes, produtos/categorias, ingredientes/receita, financeiro, pedido + tarefa de produção).

## 4) Usuário de demonstração
- E-mail: `admin@francakes.demo`
- Senha: `AdminDemo123!`
- Acesso: painel em `/painel/login/` (superusuário para demonstração ampla).

## 5) Funcionalidades presentes (referência ao original, disponíveis no demo)
- Painel administrativo (dashboard, menus de gestão) conforme apps `admin_panel`, `catalog`, `customers`, `orders`, `production`, `inventory`, `finance`, etc.
- Loja pública: home, cardápio, página de produto, carrinho, checkout (fluxo demonstrativo). Bolo de Chocolate/Torta de Limão com **opções de personalização** (grupos/opções no catálogo) e **prévia dinâmica** na página do produto (frontend).
- Gestão de clientes, catálogo, encomendas/pedidos, produção, estoque, financeiro, auditoria etc. (conforme cópia). Identidade visual/branding preservada.

## 6) Testes/validações realizados
- `python manage.py check`: sem issues.
- Migrações aplicadas sem erros.
- Seed executado com sucesso (usuário admin + dados demo + pedido `FM-DEMO-0001`).
- Servidor de desenvolvimento iniciado e validado:
  - `GET /health/` → HTTP 200 (status ok, db up)
  - `GET /painel/login/` → HTTP 200

## 7) Confirmação de integridade do projeto original
- Projeto original: `C:\Users\kitiz\Documents\francakes`
- Nenhuma alteração de código/configuração do original foi realizada neste trabalho (todas as mudanças foram feitas apenas em `francakes-demo`, via cópia e criação de arquivos novos dentro do demo: `seed_demo.py`, `INSTRUCOES_DEMO.md`, `RELATORIO_DEMO.md`, banco `db.sqlite3` e venv do demo).
- Recomenda-se (opcional) checar `git status` em `francakes` antes/depois; neste ambiente, as operações de edição foram restritas ao diretório demo.

## 8) Observações
- O protótipo é demonstrativo/local. Funcionalidades que dependem de APIs externas (ex.: WhatsApp/Mercado Pago reais, IA com chaves externas) podem exigir configuração adicional e não são necessárias para os fluxos principais do demo.
