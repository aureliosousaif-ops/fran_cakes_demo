# Plano de desenvolvimento — status

| Fase | Entrega | Status |
|---|---|---|
| 1 | Estrutura e identidade | **Concluída** |
| 2 | Intro cinematográfica e homepage | **Concluída** |
| 3 | E-commerce (catálogo, produto, personalização, carrinho, checkout) | **Concluída** |
| 4 | Backend (modelos, banco, APIs, autenticação, regras) | **Concluída** |
| 5 | Administração (dashboard, produtos, clientes, pedidos, categorias) | **Concluída** |
| 6 | Estoque e produção (ingredientes, receitas, baixa automática, agenda) | **Concluída** |
| 7 | Financeiro (entradas, despesas, fluxo de caixa, relatórios) | **Concluída** |
| 8 | Pagamentos (Mercado Pago, PIX, webhooks, histórico) | **Concluída** |
| 9 | WhatsApp IA (API oficial, webhook, agente, ferramentas, conversas) | **Concluída** |
| 10 | Finalização (testes, segurança, SEO, performance, deploy) | **Concluída** |

## Detalhes da Fase 1 (entregue)

- [x] Inspeção do ambiente (diretório vazio; Python 3.13, Node 24, Git)
- [x] Arquitetura Django modular com 12 apps registrados
- [x] Configurações separadas: base / development / production / testing
- [x] SQLite local + PostgreSQL via `DATABASE_URL`
- [x] Usuário autenticado por e-mail e admin do Django
- [x] Paleta refinada, tipografia e tokens CSS centralizados
- [x] Logo provisória, favicon, ornamentos florais e placeholders de fotos
- [x] Tailwind CSS configurado e CSS compilado versionado
- [x] Healthcheck, páginas de erro e SEO básico
- [x] Documentação de setup, arquitetura, assets e roadmap
- [x] Testes automatizados do núcleo e da homepage

## Detalhes da Fase 2 (entregue)

- [x] Intro cinematográfica com GSAP: flores, monograma, tipografia, bolos em camadas,
      pétalas, parallax e transição de saída.
- [x] Intro uma vez por sessão, botão pular, link "ver novamente" no footer,
      fallback sem GSAP/JS e respeito a `prefers-reduced-motion`.
- [x] Header transparente → sólido ao rolar, menu mobile acessível e carrinho com badge.
- [x] Homepage: hero, categorias, destaques, sobre, diferenciais, galeria com lightbox,
      depoimentos, Instagram (cadastro manual), contato e footer.
- [x] Catálogo básico com filtro por categoria e busca; página individual do produto.
- [x] Carrinho funcional em sessão (adicionar, alterar quantidade, remover, subtotal no backend).
- [x] Páginas de privacidade e termos editáveis no painel; `robots.txt` e `sitemap.xml`.
- [x] Categorias do briefing cadastradas (Salgados inativa até produtos reais).
- [x] 30 testes automatizados passando.

**Nenhum produto, preço ou depoimento foi inventado.** Seções sem cadastro aparecem
com estado vazio elegante. Depoimentos marcados como demonstração exibem selo visível.

## Detalhes da Fase 3 (entregue)

- [x] Grupos de opções e valores com acréscimo de preço cadastráveis no admin.
- [x] Personalização: opções, texto, data, observações, quantidade e orçamento.
- [x] Preço calculado no backend; valores forjados no navegador são ignorados.
- [x] Carrinho com edição de personalização, cupons, entrega/retirada e totais.
- [x] Checkout com validação (LGPD, telefone, CEP/endereço), criação transacional
      de pedidos e snapshot de produtos/opções/preços.
- [x] Controle de acesso ao pedido por token de sessão.
- [x] Catálogo com busca, filtros, ordenação, paginação e indicação de disponibilidade.
- [x] Configuração de entrega e cupons no admin; documentação em `docs/ECOMMERCE.md`.
- [x] 42 testes automatizados passando.

## Detalhes da Fase 4 (entregue)

- [x] Modelos: `Customer`, `AuditLog`, `AppSetting`, vínculo cliente↔pedido e índices.
- [x] Validações centrais reutilizáveis (telefone, CEP, data, dinheiro).
- [x] Auditoria de login/logout e de criação/edição/exclusão no admin (registro imutável).
- [x] APIs DRF: catálogo público, carrinho, checkout, pedidos, clientes e auditoria.
- [x] Autenticação por token DRF + sessão, permissões por perfil e throttling.
- [x] OpenAPI/Swagger em `/api/v1/schema/` e `/api/v1/docs/` (schema sem erros).
- [x] Documentação em `docs/API.md`.
- [x] 57 testes automatizados passando.

## Detalhes da Fase 5 (entregue)

- [x] Painel próprio em `/painel/`, com identidade da marca e acesso restrito à equipe.
- [x] Dashboard com indicadores reais, filtro por período e gráfico Chart.js local.
- [x] Lucro/despesas/custos explicitamente marcados como indisponíveis (Fases 6/7).
- [x] CRUDs de produtos, categorias e clientes com auditoria.
- [x] Gestão de pedidos com filtros, detalhe e transições de status validadas.
- [x] Documentação em `docs/ADMIN.md`.
- [x] 68 testes automatizados passando.

## Detalhes da Fase 6 (entregue)

- [x] Ingredientes, movimentações com referência única, receitas e custo automático.
- [x] Reserva → consumo → liberação/reversão transacionais e idempotentes.
- [x] Baixa automática integrada às transições de status do painel.
- [x] Agenda de produção com capacidade por dia/horário e tarefas por pedido.
- [x] API de disponibilidade de horários e páginas de estoque/produção no painel.
- [x] Dashboard com custo de produção e resultado bruto, sem confundir com lucro.
- [x] Documentação em `docs/INVENTORY.md`.
- [x] 87 testes automatizados passando.

## Detalhes da Fase 7 (entregue)

- [x] Categorias, despesas, outras entradas, contas a pagar/receber e recorrências.
- [x] Fluxo de caixa, saldo, indicadores e gráficos a partir de dados reais.
- [x] Confirmação manual de pagamento de pedidos (com auditoria) até a Fase 8.
- [x] Relatórios com filtro por período e exportação CSV/PDF.
- [x] API de resumo financeiro restrita à equipe.
- [x] Documentação em `docs/FINANCE.md`.
- [x] 101 testes automatizados passando.

## Detalhes da Fase 8 (entregue)

- [x] Transações, eventos de webhook e histórico no painel/admin.
- [x] Geração de PIX e preferência de cartão via API oficial (somente com credenciais).
- [x] Webhook com assinatura HMAC validada, releitura do pagamento e idempotência.
- [x] Confirmação automática do pedido e de `paid_at` apenas por webhook aprovado.
- [x] Página de retorno que apenas consulta o banco — nunca confirma pagamento.
- [x] Documentação em `docs/PAYMENTS.md`.
- [x] 111 testes automatizados passando.

**Integração desativada até que as credenciais do Mercado Pago sejam fornecidas.**
Sem elas, nenhum QR code é gerado e nenhuma cobrança é simulada.

## Detalhes da Fase 9 (entregue)

- [x] Webhook oficial com verificação e assinatura validada; mensagens idempotentes.
- [x] Ferramentas controladas pelo backend — a IA nunca acessa o ORM diretamente.
- [x] Modo IA (function calling) e modo básico sem modelo, ambos usando dados reais.
- [x] Pedidos originados do WhatsApp com `source` e vínculo com a conversa.
- [x] Consulta de status protegida por telefone e transferência para humano.
- [x] Painel com conversas, histórico, ferramentas e configuração do agente.
- [x] Documentação em `docs/WHATSAPP.md`.
- [x] 130 testes automatizados passando.

**Integração desativada até credenciais WhatsApp e chave de modelo serem fornecidas.**

## Detalhes da Fase 10 (entregue)

- [x] Cabeçalhos de segurança (CSP, Referrer-Policy, Permissions-Policy) e remoção de handlers inline.
- [x] Healthcheck com verificação real de banco (503 se indisponível).
- [x] SEO: JSON-LD de padaria/produto, sitemap com produtos e categorias, OG absoluto.
- [x] Backup transacional com retenção para SQLite e PostgreSQL (`backup_db`).
- [x] Documentação de deploy, segurança/LGPD e configuração das integrações.
- [x] 147 testes automatizados passando (contagem atualizada na Fase 0 da expansão).

## Estado final das 10 fases iniciais

Todas as 10 fases iniciais foram entregues e validadas. As integrações externas
(Mercado Pago, WhatsApp e modelo de IA) permanecem **desativadas** até credenciais
reais serem configuradas — nenhuma funcionalidade é simulada.

A evolução para a plataforma completa (17 módulos) continua em
[`EXPANSION_PLAN.md`](EXPANSION_PLAN.md).

Próximos passos operacionais: substituir os assets provisórios, cadastrar dados reais
da marca e ativar integrações conforme `docs/DEPLOY.md`.
