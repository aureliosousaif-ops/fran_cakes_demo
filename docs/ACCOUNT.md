# Área do cliente, avaliações e privacidade (Fase 1)

## Área do cliente (`/conta/`)

O app `apps.accounts` reaproveita `core.User` (autenticação por e-mail). Não foi
criado um segundo sistema de usuários.

- `/conta/cadastro/` — cadastro com nome, e-mail, telefone e aceite dos termos.
  Cria também o `Customer` e o consentimento de termos.
- `/conta/entrar/`, `/conta/sair/` — login e logout.
- `/conta/recuperar-senha/...` — recuperação pelo backend de e-mail configurado
  em `EMAIL_BACKEND`/SMTP (console em desenvolvimento).
- `/conta/perfil/`, `/conta/enderecos/`, `/conta/pedidos/`,
  `/conta/pedidos/<token>/`, `/conta/favoritos/`, `/conta/pontos/`.
- `/conta/privacidade/` — preferências, exportação JSON e anonimização.

O cliente autenticado **não** ganha acesso ao painel: `painel_required` continua
exigindo `is_staff`. No checkout, o `Customer` criado pelo e-mail é vinculado à
conta autenticada, para que os pedidos apareçam em "Meus pedidos".

## Avaliações

`marketing.ProductReview` registra nota 1–5, comentário e foto opcional, ligada a
produto, cliente e pedido. A avaliação só é marcada como "compra verificada"
quando existe pedido concluído para aquele produto. Toda avaliação começa
`is_approved=False` e só aparece no produto após moderação.

O painel oferece `/painel/avaliacoes/` com filtros (pendentes/aprovadas/todas),
resposta da doceria e aprovação/rejeição. Ações são registradas em `AuditLog`.

## LGPD

- `export_user_data()` reúne conta, cliente, endereços, pedidos, favoritos,
  consentimentos, pontos e avaliações em JSON.
- `anonymize_user()` remove dados auxiliares, anonimiza conta/cliente e substitui
  os identificadores pessoais dos pedidos, **preservando totais e status** por
  obrigação fiscal. A conta é desativada e a senha torna-se inutilizável.

Não há exclusão física de pedidos: isso preserva a integridade financeira.

## Fidelidade e marketing (Fase 3)

- Pontos: 1 ponto por R$ 10,00 (configurável em `AppSetting` com a chave
  `loyalty_points_per_10_reais`). Somente clientes com conta acumulam.
- Idempotência: `LoyaltyTransaction` tem chave única por `(pedido, motivo)`.
  A pontuação é chamada no checkout, na criação de pedido pelo WhatsApp, na
  aprovação do webhook do Mercado Pago e nas transições de status do painel.
- Cancelamento estorna os pontos uma única vez; `lifetime_points` permanece.
- Resgate: recompensas são cadastradas no painel (`/painel/fidelidade/recompensas/`);
  o cliente resgata em `/conta/pontos/recompensas/` com débito transacional.
- Cupons podem ser exclusivos por cliente — o campo `customer` restringe o uso
  no carrinho (HTML e API).
- `/painel/marketing/publico/` lista clientes com `accepts_marketing=True` e
  exporta CSV. **Nenhuma mensagem é enviada automaticamente**: o envio depende
  de SMTP/configuração externa e do consentimento registrado.

## Configuração necessária

Para produção, configurar no `.env`: `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`,
`EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` e `DEFAULT_FROM_EMAIL`.
Sem SMTP, a recuperação de senha usa o backend de console (desenvolvimento).
