# Checklist de configuração para o deploy — Fran Menezes Doceria

> Procedimento completo em `docs/GUIA_IMPLANTACAO_VPS.md` e requisitos da VPS em
> `docs/REQUISITOS_VPS.md`. Todo domínio entre `<...>` é placeholder.

**Status nesta etapa:** nenhum deploy foi executado e **nenhuma credencial real foi fornecida**.
Este documento é um roteiro a ser preenchido no momento do deploy, com valores obtidos
da cliente e dos provedores. Não inventar valores, não reutilizar credenciais de teste e
não versionar o `.env` (já ignorado pelo Git — ver `.gitignore`, linhas 23–26).

## Estado atual do `.env` local (constatado na auditoria)

Preenchidos: `GROQ_API_KEY`, `GROQ_MODEL`.
Vazios: `SECRET_KEY`, `ALLOWED_HOSTS`, `SITE_URL`, `DATABASE_URL`, Mercado Pago,
WhatsApp Cloud API, SMTP, contatos oficiais da marca.

> O modelo `openai/gpt-oss-120b` respondeu OK com a chave Groq atual;
> `llama-3.3-70b-versatile` retornou 404 e não deve ser usado.

## A. Django / infraestrutura

- [ ] `SECRET_KEY` — gerar **fora do código**:
  `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`
- [ ] `DJANGO_DEBUG=False` (as configurações de produção já forçam `DEBUG=False`).
- [ ] `ALLOWED_HOSTS` — domínios reais (com e sem `www`), sem esquema nem porta.
- [ ] `SITE_URL` — URL canônica HTTPS, sem barra final (usada em links de pedido e webhooks).
- [ ] `DATABASE_URL` — conexão PostgreSQL de produção (não usar o SQLite local).
- [ ] Contatos oficiais da marca: `BRAND_WHATSAPP_NUMBER`, `BRAND_WHATSAPP_MESSAGE`,
      `BRAND_ADDRESS`, `BRAND_OPENING_HOURS`, `BRAND_EMAIL`, `BRAND_GOOGLE_MAPS_URL`.
      **Somente valores confirmados pela cliente.**
- [ ] `TRUSTED_PROXY_IPS=127.0.0.1` (ou o IP real do Nginx) e
      `TRUST_X_FORWARDED_FOR=False` se o proxy for local.
- [ ] `WEB_CONCURRENCY`, `WEB_THREADS`, `GUNICORN_TIMEOUT`, `GUNICORN_BIND` revisados
      para o porte da VPS (padrões em `config/gunicorn_conf.py`).
- [ ] `BACKUP_DIR` em volume com espaço e retenção definidos; `logs/` criado.

**Validação:** `python manage.py check --settings=config.settings.production`
e `python manage.py makemigrations --check --dry-run`.

## B. Mercado Pago

- [ ] `MERCADOPAGO_ACCESS_TOKEN` e `MERCADOPAGO_PUBLIC_KEY` da conta real.
- [ ] `MERCADOPAGO_WEBHOOK_SECRET` — segredo HMAC configurado no painel do provedor.
- [ ] `MERCADOPAGO_INTEGRATION_ID` (se aplicável).
- [ ] Webhook cadastrado no painel: `https://<dominio-real>/webhooks/mercadopago/`
      (eventos `payment`).
- [ ] Teste controlado em conta de sandbox: pagamento aprovado, webhook assinado,
      idempotência e estorno **sem valores reais**. Nenhum estorno real nesta etapa.

## C. WhatsApp Cloud API

- [ ] `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`,
      `WHATSAPP_BUSINESS_ACCOUNT_ID`, `WHATSAPP_WEBHOOK_VERIFY_TOKEN`,
      `WHATSAPP_APP_SECRET` — todos do painel Meta real.
- [ ] Webhook cadastrado: `https://<dominio-real>/webhooks/whatsapp/`.
- [ ] `WHATSAPP_API_VERSION` conferida com a versão disponível na conta.
- [ ] Nenhuma mensagem real enviada nesta etapa.

## D. E-mail transacional (SMTP)

- [ ] `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`.
- [ ] `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`,
      `EMAIL_USE_TLS` e `DEFAULT_FROM_EMAIL` — dados reais do provedor.
- [ ] Teste de recuperação de senha **para endereço controlado**, sem spam a terceiros.

## E. IA / laboratório (opcional)

- [ ] `AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL`, `AI_BASE_URL` se o agente for ativado.
- [ ] `GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_TIMEOUT`, `GROQ_MAX_TOKENS`.
- [ ] `AI_LAB_ALLOWED_USERS` — restringir a equipe autorizada ao laboratório.
- [ ] A chave Groq permanece somente no backend; nunca enviada ao navegador.

## F. Segurança e operação

- [ ] `.env` ignorado pelo Git (`git check-ignore -v .env`).
- [ ] Nenhuma credencial impressa em logs, documentos ou respostas de API.
- [ ] HTTPS/Certbot ativo antes de `SECURE_SSL_REDIRECT=True`.
- [ ] Backup inicial agendado e **ensaio de restauração repetido na VPS**
      (procedimento em `docs/DEPLOY.md`, seção 7).
- [ ] Superuser legítimo confirmado: `aureliosousaif@gmail.com` (id=2).
      Manter em observação `aureliosouusaif@gmail.com` (id=3, typo, nunca logou) —
      **não excluir sem confirmação da cliente**.
- [ ] Gunicorn iniciado na VPS e `curl -i http://127.0.0.1:8000/health/` retornando 200.

## G. Ordem sugerida no dia do deploy

1. Preencher `.env` com os valores reais (A–E) e validar A.
2. `python manage.py migrate` e `collectstatic --noinput` (já executados em local? repetir na VPS).
3. Iniciar Gunicorn via systemd e validar healthcheck (F).
4. Configurar Nginx + TLS e os dois webhooks (B e C).
5. Testes controlados em sandbox; confirmar auditoria e logs.
6. Executar backup pós-deploy e registrar o resultado.
7. Só então liberar acesso público.

**Não fazer nesta etapa:** deploy, pagamentos, estornos, mensagens ou e-mails reais.
