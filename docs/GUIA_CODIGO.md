# Guia de código — Fran Menezes Doceria

Este guia descreve a arquitetura, a organização e as convenções do projeto.
Objetivo: permitir que uma nova pessoa entenda o código sem destruir o que já
funciona. Toda a documentação é em português brasileiro.

## Estrutura

```
config/                 Projeto Django: settings por ambiente, URLs, WSGI/ASGI
  settings/base.py      Configurações comuns (segurança, DRF, integrações)
  settings/{development,production,testing}.py  Sobrescritas por ambiente
  urls.py               URLs raiz (/admin, /painel, /conta, /api/v1, /health)
  api_urls.py           Rotas da API v1
apps/
  core/                 Núcleo: User, cargos, hierarquia, auditoria, validação,
                        middlewares, backups, comandos de gerenciamento
  accounts/             Área do cliente: perfil, endereços, pontos, LGPD
  website/              Páginas públicas, conteúdos editáveis, FAQ, SEO
  catalog/              Produtos, categorias, opções, preços, API pública
  inventory/            Ingredientes, estoque, receitas, movimentações
  orders/               Pedidos, carrinho, cupons, checkout, entrega, status
  customers/            Cadastro de clientes e histórico comercial
  finance/              Receitas, despesas, caixa, relatórios
  production/           Agenda, capacidade, tarefas de produção
  payments/             Mercado Pago, PIX, webhooks, estornos
  whatsapp/             Webhook, agente, conversas, atendimento humano
  marketing/            Galeria, depoimentos, avaliações, campanhas
  admin_panel/          Dashboard, CRUDs e gestão de usuários do painel
  ai_lab/               Laboratório do agente IA (Groq)
templates/              HTML (base, website, contas, painel, e-mails)
static/
  src/input.css         Fonte do CSS (Tailwind + tokens da marca)
  dist/app.css          CSS compilado versionado (não editar à mão)
  js/                   JavaScript próprio (comentários de finalidade no topo)
  vendor/               Bibliotecas locais (Chart.js, GSAP) — não editar
docs/                   Documentação técnica e operacional
deploy/                 Systemd, Nginx, logrotate, provisionamento de VPS
```

## Convenções

- **Docstrings**: todo módulo próprio possui docstring de finalidade; classes e
  funções de regra de negócio explicam responsabilidade, parâmetros e retorno.
- **Segurança de cargos**: a fonte única da verdade é `apps/core/hierarchy.py`.
  Nunca implemente verificação de cargo em duplicata fora dele; use
  `assert_can_change_role`, `apply_role` e `can_grant`.
- **Permissões de área**: grupos Django em `apps.core.roles`, aplicados por
  `panel_permission_required` (views) e `HasModelPermission` (API).
- **Dinheiro**: sempre `Decimal`, nunca `float`. Helpers em `apps.core.utils`.
- **Faturamento ≠ lucro**: `build_report` separa competência e caixa; estornos
  já reduzem o recebido e não podem ser descontados duas vezes.
- **Estoque**: operações transacionais e idempotentes por `reference`/pedido
  (`reserve_order`, `consume_order`, `release_order`, `refund_payment`).
- **Pagamentos**: confirmação somente por webhook assinado e relido da API.
- **IA**: nenhum acesso direto ao ORM pelo modelo; apenas ferramentas
  registradas e autorizadas no backend. Nenhuma chave é enviada ao navegador.
- **Segredos**: apenas via `.env`; nunca versionar. O painel não exibe valores
  completos de tokens ou credenciais.
- **Migrations**: criadas com `makemigrations`; reversíveis quando possível.
  Nunca editar uma migration já aplicada em produção.
- **Aparência**: identidade visual centralizada em tokens Tailwind; não criar
  componentes genéricos desconectados da marca.

## Camadas de uma requisição administrativa

1. `RoleSessionMiddleware` — valida cargo da sessão contra o banco.
2. `painel_required` — autenticação + `can_access_panel`.
3. `role_required(...)` — cargo hierárquico (quando aplicável).
4. `panel_permission_required(codename)` — permissão de modelo.
5. View — validação de formulário, regra de negócio, `log_action`.
6. Template/menu — apenas reflexo visual; nunca usado como autorização.

A API segue o mesmo desenho com `HasRole` / `HasModelPermission`.

## Arquivos sensíveis (alterar com cuidado)

| Arquivo | Por quê |
|---|---|
| `apps/core/models.py` | Modelo de usuário; alterações exigem migration e afetam login |
| `apps/core/hierarchy.py` | Regras de concessão; erro aqui abre escalada de privilégio |
| `apps/orders/status_service.py` | Transições disparam estoque, produção e finanças |
| `apps/inventory/services.py` | Idempotência evita baixa duplicada |
| `apps/payments/services.py` | Estorno e webhook: duplicidade tem impacto financeiro |
| `apps/finance/services.py` | Separação entre faturamento, caixa e lucro |
| `config/settings/base.py` | Segurança, CORS/CSRF, headers e integrações |

## Comandos úteis

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py setup_roles                      # grupos e permissões
python manage.py provision_developer --email ... --confirm   # ver docs de permissões
python manage.py backup_db
DJANGO_SETTINGS_MODULE=config.settings.testing python manage.py test
npm run build:css                                 # só após editar static/src/input.css
```

## Documentação relacionada

- `docs/ARCHITECTURE.md` — mapa original dos apps e convenções históricas.
- `docs/ARQUITETURA_PERMISSOES.md` — hierarquia e matriz de cargos.
- `docs/GUIA_PAINEL_PROPRIETARIO.md` — operação da doceria pelo painel.
- `docs/GUIA_GERENCIAMENTO_USUARIOS.md` — contas e cargos.
- `docs/RELATORIO_IMPLEMENTACAO_CARGOS.md` — o que foi implementado e testado.
