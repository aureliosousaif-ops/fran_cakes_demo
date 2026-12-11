# Relatório de implementação — cargos, painel e documentação

Data: 24/11/2026. Escopo: projeto atual da Fran Menezes Doceria.
**Nenhum deploy foi realizado e nenhuma operação financeira real foi executada.**

## 1. Arquivos criados

### Núcleo, cargos e segurança
- `apps/core/hierarchy.py` — constants, matriz, `can_grant`, `can_change_role`,
  `apply_role`, `allowed_target_roles`, `can_toggle_active`, `role_required`.
- `apps/core/migrations/0003_user_role.py` — campo `User.role`.
- `apps/core/migrations/0004_migrar_cargos.py` — mapeamento reversível de contas
  existentes, sem promover ninguém acima dos privilégios atuais.
- `apps/core/management/commands/provision_developer.py` — provisionamento
  seguro e explícito de DESENVOLVEDOR (sem senha padrão).
- `apps/core/tests_roles.py` — 21 testes de hierarquia, matriz, API, CSRF,
  escalada, auditoria, IDOR e invalidação de sessão.
- `apps/website/migrations/0006_store_profile_faq.py` — perfil da loja e FAQ.

### Painel
- `apps/admin_panel/tests_users.py` — 8 testes de interface, navegação por cargo,
  edição visual da loja e CSRF.
- `templates/admin_panel/user_list.html` — lista com busca, filtros e ações.
- `templates/admin_panel/user_role_form.html` — criação e confirmação de cargo.

### Documentação
- `docs/ARQUITETURA_PERMISSOES.md`
- `docs/GUIA_PAINEL_PROPRIETARIO.md`
- `docs/GUIA_GERENCIAMENTO_USUARIOS.md`
- `docs/GUIA_CODIGO.md`
- `docs/RELATORIO_IMPLEMENTACAO_CARGOS.md` (este arquivo)

## 2. Arquivos modificados (principais)

| Arquivo | Alteração |
|---|---|
| `apps/core/models.py` | campo `role`, `is_developer`, `can_access_panel`, manager coerente |
| `apps/core/roles.py` | grupo `Gerente`; permissões complementares do proprietário; checagem de cargo |
| `apps/core/permissions.py` | `HasRole`, `IsDeveloperOrOwner`, `IsDeveloper` |
| `apps/core/api_views.py` | `UserListView`, `UserRoleUpdateView`, `role` no `/auth/me/` |
| `apps/core/middleware.py` | `RoleSessionMiddleware` (sessão x cargo do banco) |
| `apps/core/audit.py`, `validators.py`, `context_processors.py` | docstrings de regras; perfil da loja e FAQ no contexto |
| `apps/accounts/forms.py` | cadastro público força CLIENTE e desativa flags administrativas |
| `apps/admin_panel/views.py`, `urls.py`, `forms.py`, `decorators.py`, `panel_config.py` | gestão de usuários, restrição de configurações técnicas, CRUDs de perfil/FAQ |
| `apps/admin_panel/metrics.py` | docstring corrigida: faturamento ≠ lucro |
| `apps/finance/services.py`, `apps/inventory/services.py`, `apps/orders/status_service.py` | docstrings e comentários de regras financeiras/estoque/status |
| `apps/website/models.py`, `admin.py` | `StoreProfile`, `FaqItem` |
| `config/api_urls.py`, `config/settings/base.py` | novas rotas e middleware |
| `templates/admin_panel/base.html` | menu por cargo (desktop e mobile) e ocultação do Admin avançado |
| `templates/website/home.html`, `includes/footer.html` | contato, entrega, redes sociais e FAQ vindos do painel |
| `README.md`, `docs/ADMIN.md`, `docs/SECURITY.md`, `.env.example` | referências e variável de provisionamento |
| 45 arquivos próprios (`__init__.py`, `apps.py`, `admin.py`, `urls.py`) | docstring de finalidade do módulo |

Total: **13 arquivos criados** e **73 arquivos modificados**.

## 3. Funcionalidades implementadas

1. Hierarquia de quatro cargos com checagem no backend e matriz completa.
2. Somente DESENVOLVEDOR concede/retira PROPRIETÁRIO e cria desenvolvedores.
3. PROPRIETÁRIO cria GERENTES e CLIENTES; não altera seu próprio cargo nem contas de desenvolvedor.
4. GERENTE restrito à operação; sem finanças, configurações técnicas ou usuários.
5. CLIENTE sem acesso administrativo; cadastro público sempre gera CLIENTE.
6. Painel de usuários com pesquisa, filtros, criação, troca de cargo com
   confirmação, bloqueio e auditoria detalhada.
7. APIs `/api/v1/usuarios/` e `/api/v1/usuarios/<pk>/cargo/` com as mesmas regras.
8. Invalidação de sessão quando o cargo muda no servidor.
9. Perfil da loja e FAQ editáveis no painel, refletidos no site público.
10. Menu do painel adaptado por cargo, mantendo identidade visual da marca.
11. Documentação de código: docstrings de módulo em todo o código próprio e
    comentários explicativos nas regras financeiras, de estoque, pagamento e segurança.

## 4. Testes executados e resultados

Comando: `DJANGO_SETTINGS_MODULE=config.settings.testing python manage.py test`

| Verificação | Resultado |
|---|---|
| Linha de base (antes das alterações) | 286 testes — OK |
| Suíte completa (depois) | **315 testes — OK** |
| `python manage.py check` | Nenhum problema |
| `python manage.py makemigrations --check --dry-run` | Nenhuma alteração pendente no modelo |
| `python manage.py migrate --plan` | 6 migrações planejadas (2 novas de cargos + 1 de perfil/FAQ + 3 já pendentes no banco local) |
| Busca de segredos no diff | Nenhum token/senha real adicionado |

Cenários obrigatórios cobertos (todos passando):
desenvolvedor concede proprietário; proprietário não concede proprietário;
proprietário concede gerente; proprietário cria cliente; gerente não promove;
cliente não acessa dashboard; cliente não vê pedidos de terceiros; cliente não
altera próprio cargo; gerente não acessa configurações técnicas; API direta
respeita permissões; 403/redirecionamento adequado; escalada bloqueada;
auditoria de troca de cargo; cadastro público gera CLIENTE; proprietário não
altera cargo de desenvolvedor.

## 5. Problemas encontrados e corrigidos

- Superusuários legados sem cargo: resolvido pela migration de mapeamento.
- `is_staff` sozinho permitiria acesso a CLIENTE com flag legada: corrigido em
  `User.can_access_panel`, usado por `painel_required` e `panel_permission_required`.
- Superusuário rebaixado manteria `has_perm() == True`: `apply_role` remove
  `is_superuser` de qualquer cargo inferior a DESENVOLVEDOR.
- Grupo `Proprietário` não continha todas as permissões necessárias para operar
  sem o Django Admin: complementado em `ROLE_DEFINITIONS`.
- Docstring antiga do dashboard dizia que lucro/estoque eram "indisponíveis":
  atualizada para refletir os módulos existentes, mantendo a distinção faturamento/lucro.
- Aviso do drf-spectacular sobre serializer não declarado: corrigido.

## 6. Funcionalidades que ainda precisam de configuração

- **Credenciais** de Mercado Pago, WhatsApp e IA permanecem em `.env`; nenhuma
  integração foi ativada nem simulada.
- **SMTP** é necessário para que contas criadas no painel recebam o link de
  redefinição de senha; sem ele, a mensagem orienta o administrador.
- **Primeiro desenvolvedor**: se não houver superusuário legado, executar o
  comando `provision_developer` com a variável de autorização (ver guia).
- **Dados reais da loja**: preencher Perfil da loja, banners, textos e FAQ no painel.
- **Banco local**: `migrate --plan` mostra três migrações antigas ainda não
  aplicadas em `db.sqlite3` (`marketing.0008`, `payments.0003`, `whatsapp.0003`).
  Elas não foram aplicadas nesta entrega para preservar o banco atual.

## 7. Riscos que permanecem

- A tela técnica `/painel/permissoes/` continua alterando grupos do Django e
  preserva o comportamento legado; deve ser usada apenas pelo desenvolvedor.
  A hierarquia de cargos é administrada em `/painel/usuarios/`.
- O grupo `Proprietário` legado permanece com permissões amplas; a hierarquia
  impede que ele altere cargos sensíveis, mas a edição de grupos é técnica.
- `is_superuser` continua sendo o mecanismo de acesso técnico do Django Admin.
  Qualquer processo que crie superusuários fora dos comandos aqui documentados
  deve atribuir `role=DESENVOLVEDOR` (o manager já garante isso).
- 821 funções/classes do código legado ainda não têm docstring individual.
  Foram priorizadas as de regra de negócio; adicioná-las em massa geraria
  documentação artificial e risco de regressão.
- Não foi feito deploy nem teste em navegador real; a validação de interface
  foi automatizada com Django test client (HTML, status e CSRF).
