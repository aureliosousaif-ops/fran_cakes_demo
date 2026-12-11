# Evolução das fases 6, 7 e 8

Este documento registra a evolução do projeto **sem recriar funcionalidades existentes**.
Antes das alterações foi gerado o backup `backups/fran-20261122-213610.sqlite3.gz`.

## Fase 6 — Inteligência artificial e WhatsApp

- `WHATSAPP_API_VERSION` passou a ser lido em `config/settings/base.py`.
- Ferramentas com os nomes exigidos pelo plano disponíveis tanto no laboratório quanto
  no WhatsApp: `consultar_produtos`, `consultar_preco`, `verificar_disponibilidade`,
  `consultar_agenda`, `calcular_orcamento`, `criar_pedido_pendente`,
  `consultar_status_pedido`, `solicitar_atendimento_humano`.
- As funções antigas (`list_products`, `check_availability`, `handoff`, etc.) permanecem
  intactas — os novos nomes são aliases registrados em `TOOLS`/`TOOL_SCHEMAS`.
- `criar_pedido_pendente` exige `confirmar=true`; nunca confirma pagamento.
- Transferências passam a ter registro estruturado em `HandoffRecord`
  (conversa, estado anterior/novo, usuário, motivo).
- `AgentConfig.closed_dates` permite definir dias sem atendimento.

## Fase 7 — Fidelidade, marketing e avaliações

- `Coupon` passou a ter `eligible_products` e `eligible_categories`. O desconto é
  calculado no backend somente sobre itens elegíveis (`discount_for(..., items)`),
  preservando o comportamento anterior quando não há restrição.
- Novo modelo `Campaign` (janela, desconto, produtos, ativo) com `active_products()`;
  a homepage usa produtos de campanhas vigentes quando existem, senão os destaques manuais.
- Acompanhamento público por link seguro: `/rastrear/<uuid:token>/`, com validade
  configurável (`ORDER_TRACKING_TTL_DAYS`), throttle por IP e sem dados pessoais.
- Upload de imagens validado por MIME real, extensão e tamanho (`MAX_UPLOAD_MB`).

## Fase 8 — Segurança e confiabilidade

- Login com limite de tentativas por IP + e-mail.
- HSTS (subdomínios + preload) em produção.
- Teste de integridade do backup (descompactação e validação do conteúdo).
- Testes automatizados das regras críticas continuam cobrindo: pedidos duplicados,
  estoque duplicado, pagamentos indevidos, isolamento entre clientes, permissões,
  cupons, webhooks e agora login/upload.

## Fechamento adicional

- `ProductReview.date` explícito (data da avaliação) exibida no catálogo e no painel.
- `apps/customers/tests.py` cobre unicidade de e-mail, histórico (cancelados não
  entram no total) e controle de acesso à listagem de clientes.
- Cupons: testes de validade expirada e limite de usos.
- Histórico de transferências exibido no detalhe da conversa do WhatsApp.
- Teste de integridade do backup (descompactação e conteúdo válido).

## Validação

`python manage.py test` — 238 testes aprovados após as alterações.
`python manage.py check` e `makemigrations --check --dry-run` sem problemas.
