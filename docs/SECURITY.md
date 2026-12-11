# Segurança e LGPD

## Autenticação e acesso

- Usuário customizado autenticado por e-mail; senhas com validadores do Django.
- Painel `/painel/` restrito a `is_staff`; usuários autenticados sem permissão recebem 403.
- APIs administrativas exigem token/sessão e perfil de equipe; APIs públicas são somente leitura.
- Pedidos do cliente são acessíveis por token de sessão ou pelo link público temporário
  `/rastrear/<token>/` (validade `ORDER_TRACKING_TTL_DAYS`, throttle por IP, sem expor e-mail/telefone/endereço);
  consulta via WhatsApp exige telefone cadastrado.
- Login HTML com limite de tentativas falhas por IP + usuário (`LOGIN_MAX_ATTEMPTS`,
  `LOGIN_LOCKOUT_SECONDS`), aplicado em `/conta/entrar/` e no login do painel.
- Hierarquia de quatro cargos com checagem no backend em views e APIs. Nenhuma
  autorização depende de esconder botões no frontend; o cadastro público sempre
  cria CLIENTE e campos `role`/`is_superuser` injetados são ignorados.
- Trocas de cargo exigem confirmação, revalidam a permissão no servidor, gravam
  auditoria com cargo anterior/novo e invalidam sessões divergentes
  (`RoleSessionMiddleware`).
- Provisionamento de DESENVOLVEDOR apenas por comando seguro e explícito, sem
  senha padrão no código.

## Proteções ativas

- CSRF em todos os formulários e endpoints que alteram estado (exceto webhooks, que usam assinatura).
- ORM do Django (parametrização nativa) — sem SQL cru.
- Cabeçalhos: CSP, `Referrer-Policy`, `Permissions-Policy`, `X-Frame-Options`,
  `X-Content-Type-Nosniff` e cookies seguros em produção.
- Webhooks de pagamento e WhatsApp validados por HMAC com segredo configurado.
- Upload de imagens validado por conteúdo real (Pillow), extensões permitidas e tamanho
  máximo (`MAX_UPLOAD_MB`) em produtos, galeria, avaliações, Instagram e conteúdos do site.
- HSTS ativo em produção (`SECURE_HSTS_SECONDS`, subdomínios e preload).
- Transferências de atendimento do WhatsApp registradas em `HandoffRecord` (quem, quando, motivo).
- Credenciais apenas via `.env` (nunca versionado); `.env.example` documenta todas as chaves,
  incluindo `GROQ_*`, `AI_*`, `AI_LAB_*`, `WHATSAPP_*`.
- Auditoria de login/logout e operações administrativas em `AuditLog` (registro imutável no admin).

## Dados pessoais (LGPD)

- Política de privacidade editável em `/privacidade/`.
- Consentimento obrigatório no checkout (`lgpd_accepted`).
- Clientes, pedidos e conversas ficam no banco, com opção de exclusão lógica de pedidos.
- Nenhum dado de cliente é enviado a provedores externos além do necessário para pagamento/entrega.
- Exportação e anonimização/exclusão de dados já implementadas na área do cliente.

## Operação

- Backups diários com retenção (`python manage.py backup_db`).
- Healthcheck em `/health/` com verificação de banco.
- Logs com rotação em produção.
