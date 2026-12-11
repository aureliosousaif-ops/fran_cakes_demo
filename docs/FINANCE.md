# Módulo financeiro (Fase 7)

Acesso: `/painel/financeiro/`. Cadastros avançados também em `/admin/`.

## Conceitos (mantidos separados de propósito)

| Indicador | Origem |
|---|---|
| Faturamento bruto | Pedidos confirmados + outras entradas (competência) |
| Valores recebidos | `PaymentTransaction` aprovada (valor da transação) + pedidos pagos manualmente (`paid_at`) + entradas marcadas como recebidas |
| Custo de produção | Receitas cadastradas (Fase 6) |
| Despesas operacionais | Despesas cadastradas no período |
| Resultado estimado | Faturamento − custo de produção − despesas |
| Saldo em caixa | Saldo inicial + pagamentos recebidos − pagamentos efetuados até a data final |
| A receber / a pagar | Contas em aberto |

**Resultado estimado não é lucro líquido**: não inclui impostos nem custos não cadastrados.
O painel deixa essa ressalva explícita, incluindo `/painel/financeiro/resultado/`.

A conciliação usa transações aprovadas: quando existe `PaymentTransaction` aprovada,
o valor recebido é o da transação (revisitada pelo webhook), não o `paid_at` do pedido.
Pedidos pendentes nunca entram como receita.

## Cadastros

- Categorias financeiras (entrada/despesa).
- Despesas: valor, data, vencimento, pago, fornecedor, forma de pagamento e categoria.
- Outras entradas: valor, data, recebido e categoria.
- Contas a pagar/receber com vencimento e status (marcação de pago/recebido no painel).
- Despesas recorrentes: semanal, mensal ou anual; o botão **Gerar vencidas** cria
  despesas com referência única (não duplica).
- Saldo inicial em `FinanceSettings` (admin avançado).

## Confirmação de pagamento dos pedidos

Como o Mercado Pago ainda não está integrado (Fase 8), o painel permite marcar
manualmente `pagamento recebido` em cada pedido. Isso alimenta os indicadores de caixa
e gera registro de auditoria. Quando a integração existir, essa confirmação passará a
ser feita pelo webhook validado.

## Relatórios e exportação

- Filtro por período (7/30/90 dias ou intervalo personalizado).
- Gráfico de fluxo de caixa diário (Chart.js local).
- Tabela de lançamentos do período.
- Exportação CSV (com BOM para Excel) e PDF (ReportLab).

## API

`GET /api/v1/financeiro/resumo/` — somente equipe (`is_staff`).
