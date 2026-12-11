# Arquitetura

## Visão geral

```
config/            Projeto Django (settings por ambiente, URLs raiz, WSGI/ASGI)
apps/
  core/            Usuário, modelos abstratos, utilitários, context processor
  website/         Páginas públicas e conteúdos institucionais editáveis
  catalog/         Produtos, categorias, variações, receitas (Fase 4/5)
  inventory/       Ingredientes, estoque, movimentações (Fase 6)
  orders/          Pedidos, itens, carrinho (Fase 3/4)
  customers/       Clientes e histórico (Fase 5)
  finance/         Receitas, despesas, fluxo de caixa (Fase 7)
  production/      Agenda, capacidade e ordens de produção (Fase 6)
  payments/        Mercado Pago, PIX, webhooks (Fase 8)
  whatsapp/        Webhook, agente, conversas, atendimento humano (Fase 9)
  marketing/       Galeria, depoimentos, Instagram manual (Fase 2)
  admin_panel/     Dashboard e rotas administrativas (Fase 5)
templates/         Templates HTML (base, website, páginas de erro)
static/
  src/             Fonte do CSS (Tailwind + design tokens)
  dist/            CSS compilado, versionado
  assets/brand/    Logo provisória, versões e favicon
  assets/patterns/ Ornamentos florais
  assets/placeholders/ Fotos provisórias
docs/              Documentação
```

## Convenções

- **Configurações**: `base.py` + `development.py` / `production.py` / `testing.py`.
  Nunca colocar segredos no código; sempre via `.env`.
- **Modelos**: herdar de `TimeStampedModel`. Histórico financeiro usa `SoftDeleteModel`.
- **Dinheiro**: sempre `Decimal`, nunca `float`. Helpers em `apps.core.utils`.
- **Baixa de estoque**: obrigatoriamente transacional (`transaction.atomic`) e
  idempotente por pedido, para evitar desconto duplicado (Fase 6).
- **Pagamentos**: confirmação somente via webhook validado no backend (Fase 8).
- **IA**: nenhum acesso direto a ORM pelo modelo; apenas ferramentas registradas
  e autorizadas pelo backend (Fase 9).
- **Dados da marca**: textos editáveis no painel; campos não informados permanecem
  vazios. Nada é inventado.

## Status das integrações

O context processor `apps.core.context_processors.brand` expõe `integrations` com
`mercadopago`, `whatsapp` e `ai`. O frontend deve usar esses sinais para mostrar o
estado real da integração — nunca um texto que sugira funcionamento sem credenciais.
