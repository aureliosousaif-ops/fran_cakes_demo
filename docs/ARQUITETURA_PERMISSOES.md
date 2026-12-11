# Arquitetura de permissões e hierarquia de cargos

## Visão geral

A plataforma usa **duas camadas complementares**, sem sistemas paralelos:

| Camada | Onde vive | O que responde |
|---|---|---|
| Cargo hierárquico (`role`) | `apps.core.hierarchy` + `core.User.role` | **quem pode conceder cada cargo e administrar contas** |
| Permissões de modelo do Django | grupos em `apps.core.roles` + `panel_permission_required` / `HasModelPermission` | **o que cada área do painel/API permite fazer** |

`is_staff` continua existindo como compatibilidade, mas **não basta**:
`User.can_access_panel` exige `is_staff` **e** um cargo administrativo.

## Hierarquia

```
DESENVOLVEDOR  (3)  → acesso técnico total; único que concede PROPRIETÁRIO
PROPRIETÁRIO   (2)  → administração comercial; concede GERENTE e CLIENTE
GERENTE        (1)  → operação; não promove ninguém
CLIENTE        (0)  → loja; nunca acesso administrativo
```

A ordem numérica (`ROLE_RANK`) serve apenas para relatórios. As decisões são
**explícitas** em `can_grant()` e `can_change_role()` — nunca por comparação
genérica de "maior que", para evitar concessões acidentais.

## Matriz de permissões (implementada e testada)

| Ação | Desenvolvedor | Proprietário | Gerente | Cliente |
|---|---|---|---|---|
| Criar desenvolvedor | Sim | Não | Não | Não |
| Conceder/retirar proprietário | Sim | Não | Não | Não |
| Criar/alterar gerente | Sim | Sim | Não | Não |
| Criar cliente | Sim | Sim | Não | Sim (cadastro próprio) |
| Alterar próprio cargo | Não | Não | Não | Não |
| Administrar loja | Sim | Sim | Parcial | Não |
| Administrar financeiro | Sim | Sim | Não | Não |
| Configurações técnicas (`AppSetting`) | Sim | Não | Não | Não |
| Fazer pedidos / ver próprios pedidos | Sim | Sim | Sim | Sim |

## Onde a regra é aplicada no backend

- Funções puras: `apps/core/hierarchy.py`
  - `can_grant(actor_role, target_role)`
  - `can_change_role(actor, target, new_role)`
  - `assert_can_change_role(...)` (lança `PermissionDenied` → HTTP 403)
  - `allowed_target_roles(actor, target)` (monta o `<select>` já filtrado)
  - `apply_role(user, role)` (ajusta `role`, `is_staff`, `is_superuser` e grupo)
  - `can_toggle_active(actor, target)` (bloqueio de contas)
- Views: `apps/admin_panel/views.py` — `user_list`, `user_create`,
  `user_role_confirm`, `user_role_update`, `user_toggle_active`.
- API: `apps/core/api_views.py` — `UserListView`, `UserRoleUpdateView`
  (permissão `IsDeveloperOrOwner`), com a **mesma** checagem das views.
- Decoradores: `painel_required` (admin_panel), `role_required` (hierarchy),
  `panel_permission_required` (core.roles), `HasModelPermission` / `HasRole` (DRF).
- Sessões: `RoleSessionMiddleware` compara o cargo gravado na sessão com o do
  banco; divergência encerra a sessão na próxima requisição.

## Grupos e permissões granulares

`manage.py setup_roles` cria/atualiza, de forma idempotente:
Proprietário, Administrador, Atendente, Produção, Financeiro e **Gerente**.

- PROPRIETÁRIO → grupo `Proprietário` (amplo, inclui financeiro e conteúdos).
- GERENTE → grupo `Gerente` (pedidos, clientes em consulta, produtos/estoque,
  produção e tarefas; **sem** finanças, sem configurações, sem usuários).
- DESENVOLVEDOR → sem grupo: é superusuário e, por isso, bypassa permissões.
- CLIENTE → sem grupo e sem `is_staff`.

`apply_role` sincroniza automaticamente o grupo e remove `is_superuser` de
quem deixa de ser desenvolvedor — sem isso, o RBAC seria burlado por
`user.has_perm()`, que retorna `True` para superusuários.

## Fluxo de uma troca de cargo

1. O administrador abre `/painel/usuarios/<pk>/cargo/`.
2. O servidor calcula `allowed_target_roles()` e renderiza só essas opções.
3. O POST exige `confirmado` e passa por `RoleChangeForm` (cargo revalidado).
4. `assert_can_change_role` roda **duas vezes**: no valor bruto e no validado.
5. `apply_role` atualiza cargo, flags e grupo em transação.
6. `log_action` grava quem alterou, cargo anterior, novo, motivo e data/hora.
7. `RoleSessionMiddleware` invalida a sessão antiga do usuário alterado.

## Segurança contra escalada

- Cadastro público (`CustomerRegistrationForm`) não declara `role`,
  `is_staff` ou `is_superuser` e força `role = CLIENTE` no `save()`.
- `UserManager.create_user` só cria equipe quando `is_staff=True` é passado
  explicitamente pelo código servidor; `create_superuser` força DESENVOLVEDOR.
- A API nunca aceita `is_superuser`: o campo é derivado do cargo.
- Toda alteração exige CSRF (sessão) ou token (API).
- Nenhuma permissão depende de JavaScript ou de esconder botões.

## Provisionamento do primeiro desenvolvedor

Não existe senha padrão. O procedimento é fora do cadastro público:

```bash
# 1. Crie a conta normalmente e defina a senha pelo fluxo de recuperação.
# 2. Em ambiente controlado, com a variável de autorização explícita:
FRAN_ALLOW_DEVELOPER_PROVISIONING=1 python manage.py provision_developer \
    --email tecnico@exemplo.com --confirm
```

A migração `core.0004_migrar_cargos` preserva os privilégios existentes:
superusuários atuais viram DESENVOLVEDOR; demais staff, PROPRIETÁRIO ou
GERENTE conforme o grupo; compradores, CLIENTE. Ninguém é promovido acima do
que já era.

## Auditoria

`AuditLog` registra login/logout, operações administrativas e trocas de cargo.
A tela `/painel/auditoria/` é acessível a DESENVOLVEDOR e PROPRIETÁRIO; os
registros não podem ser editados nem excluídos pelo Django Admin.
