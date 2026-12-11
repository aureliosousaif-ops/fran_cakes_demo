# Guia de gerenciamento de usuários

Tela: `/painel/usuarios/` — disponível para DESENVOLVEDOR e PROPRIETÁRIO.

## O que a tela oferece

- Lista de usuários com nome, e-mail, cargo, situação, data de cadastro e
  último acesso.
- Busca por nome/e-mail e filtros por cargo e situação (ativa/bloqueada).
- Paginação de 20 registros.
- Ações permitidas conforme o cargo de quem está logado — o servidor calcula
  quais botões cada linha pode exibir.
- Criação de contas internas (`+ Nova conta`) com cargo limitado ao permitido.

## Quem pode fazer o quê

| Ação | Desenvolvedor | Proprietário | Gerente/Cliente |
|---|---|---|---|
| Ver lista de usuários | Sim | Sim | Não |
| Criar CLIENTE | Sim | Sim | Não |
| Criar GERENTE | Sim | Sim | Não |
| Criar PROPRIETÁRIO | Sim | Não | Não |
| Criar DESENVOLVEDOR | Sim | Não | Não |
| Promover/rebaixar GERENTE | Sim | Sim | Não |
| Conceder/retirar PROPRIETÁRIO | Sim | Não | Não |
| Alterar conta de DESENVOLVEDOR | Sim | Não | Não |
| Bloquear/desbloquear GERENTE ou CLIENTE | Sim | Sim | Não |
| Alterar o próprio cargo | Não | Não | Não |

## Como alterar um cargo

1. Na lista, clique em **Alterar cargo** na linha do usuário.
2. Selecione o novo cargo (a lista só contém opções autorizadas para você).
3. Marque a confirmação e, opcionalmente, informe o motivo.
4. Envie o formulário.

O servidor:

- verifica novamente a permissão (duas vezes: valor bruto e validado);
- impede alteração do próprio cargo e de contas de desenvolvedor por não
  desenvolvedores;
- atualiza `role`, `is_staff`, `is_superuser` e o grupo Django em transação;
- registra em `AuditLog`: quem alterou, cargo anterior, novo cargo, motivo,
  data/hora e IP;
- invalida a sessão antiga do usuário alterado na próxima requisição
  (`RoleSessionMiddleware`).

## Como criar uma conta

A conta nasce sem senha utilizável. Quando há SMTP configurado, um link de
redefinição é enviado. Se não houver, a mensagem do painel orienta a enviar o
fluxo de "esqueci minha senha" ao usuário. Nenhuma senha é exibida ou gravada
em texto plano.

Contas CLIENTE criadas internamente também recebem perfil de cliente, para que
histórico e pedidos funcionem normalmente.

## Bloqueio de contas

**Bloquear** alterna `is_active`. Usuários bloqueados não conseguem entrar.
Não é possível bloquear a própria conta, nem contas de desenvolvedor/proprietário
sem ser desenvolvedor. A ação pede confirmação e é auditada.

## Cadastro público

O formulário de `/conta/cadastro/` **sempre** cria CLIENTE. Campos injetados
como `role`, `is_staff` ou `is_superuser` são ignorados. A conta começa sem
permissões administrativas e sem grupos.

## API

- `GET /api/v1/usuarios/` — lista (desenvolvedor/proprietário).
- `POST /api/v1/usuarios/<pk>/cargo/` — troca de cargo com `{"role": "..."}`.

As mesmas regras se aplicam: um gerente ou cliente recebe 403 mesmo chamando a
API diretamente. `is_superuser` enviado no corpo é ignorado.

## Auditoria e provisionamento

Todas as ações aparecem em `/painel/auditoria/`. O primeiro desenvolvedor é
provisionado por comando seguro, documentado em `ARQUITETURA_PERMISSOES.md`;
nunca existe senha padrão no código.
