# Estoque, receitas e produção (Fase 6)

## Cadastro

- **Ingredientes:** nome, categoria, unidade, quantidade, estoque mínimo, custo unitário,
  fornecedor e validade. `available_quantity = quantity − reserved_quantity`.
- **Receitas:** vincule uma receita ao produto. Informe o **rendimento** (quantas unidades
  a receita produz) e os ingredientes com suas quantidades.
- `custo da receita = Σ (quantidade do ingrediente × custo unitário) + mão de obra + embalagem`.
- `custo por unidade = custo total ÷ rendimento`.
- O painel mostra alertas de estoque abaixo do mínimo e de validade próxima (30 dias).

## Capacidade de produção

- A data desejada é validada no checkout e novamente ao agendar tarefas:
  antecedência mínima (padrão 2 dias), data bloqueada (`ProductionDay.is_blocked`),
  capacidade do dia e capacidade de cada horário (`ProductionSlot`).
- Configurações: `production_min_lead_days` em `AppSetting`; dias/horários no painel.

## Movimentações

Entrada, saída, ajuste, perda, desperdício, reserva, liberação, consumo e reversão.
Cada movimentação guarda saldo após a operação, custo, usuário, pedido (quando aplicável)
e uma **referência única**.

## baixa automática e idempotência

Fluxo disparado pelas transições de status no painel (`/painel/pedidos/`):

| Transição | Ação de estoque |
|---|---|
| → Confirmado | `reserve_order()` cria reservas por ingrediente/receita e tarefas de produção |
| → Em produção | `consume_order()` baixa o estoque físico e marca as reservas como consumidas |
| → Cancelado | `release_order()` libera reservas e/ou devolve insumos já consumidos |

Garantias:

- `transaction.atomic()` envolve status + estoque + auditoria; se uma etapa falha, nada é gravado.
- `select_for_update()` bloqueia linhas no PostgreSQL.
- Reservas e movimentações usam `reference` única: chamar o serviço duas vezes não desconta duas vezes.
- Estoque insuficiente **bloqueia** a confirmação do pedido com mensagem clara.
- Cancelamento após produção gera movimentação de reversão, não exclusão de histórico.

## Agenda de produção

- `ProductionDay`: data + capacidade máxima de pedidos.
- `ProductionSlot`: horários com capacidade própria.
- `ProductionTask`: criada automaticamente por item do pedido, com dia = data desejada
  (ou prazo do produto) e referência única.
- Capacidade esgotada impede novas tarefas na mesma data.
- API pública de disponibilidade: `GET /api/v1/producao/slots/?data=YYYY-MM-DD`.

## Indicadores no dashboard

Agora com dados reais: custo de produção estimado e **resultado bruto**
(faturamento confirmado − custo de produção). O painel deixa explícito que resultado
bruto **não é lucro**: despesas operacionais entram na Fase 7.
