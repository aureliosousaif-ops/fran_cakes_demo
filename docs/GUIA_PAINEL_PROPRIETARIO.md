# Guia do painel do proprietário

Acesso: `/painel/`. Use o e-mail e a senha da conta com cargo PROPRIETÁRIO
(ou DESENVOLVEDOR). O Django Admin em `/admin/` continua disponível apenas
para uso técnico do desenvolvedor — a operação diária não depende dele.

O menu lateral mostra somente os módulos permitidos ao cargo. Em telas pequenas
o menu vira uma barra rolável. Mensagens de sucesso/erro aparecem no topo do
conteúdo e ações destrutivas pedem confirmação.

## Visão geral (Dashboard)

Indicadores do período (7/30/90 dias ou intervalo personalizado):
faturamento confirmado, variação contra o período anterior, pedidos,
pendentes, concluídos, ticket médio, gráfico diário, produtos mais vendidos,
pedidos recentes, alertas de estoque baixo e custo de produção estimado.

**Faturamento não é lucro.** O resultado estimado aparece identificado como
tal; o lucro realizado (caixa) fica em Financeiro → Resultado estimado/Relatório.

## Gestão visual da loja

| O que editar | Onde no painel |
|---|---|
| Nome comercial, e-mail, telefone, WhatsApp, Instagram, Facebook, endereço, Google Maps, horários, entrega, banner e texto do banner | Conteúdos → Perfil da loja |
| Textos da homepage, imagens de destaque e da seção Sobre, ativação | Conteúdos → Conteúdo da homepage |
| Perguntas frequentes (ordem e ativação) | Conteúdos → Perguntas frequentes |
| Diferenciais, depoimentos, Instagram manual, páginas legais | Conteúdos → (cada item) |
| Categorias e ordem de exibição | Categorias |
| Fotografias da doceria, categorias e ordem (arraste ou Alt+setas) | Galeria |
| Entrega/retirada, taxas e instruções | Configurações → Entrega e retirada |
| Textos de privacidade e termos | Conteúdos → Páginas legais |

Campos deixados em branco no Perfil da loja fazem o site usar os valores do
ambiente (`settings.BRAND`). Nenhum texto é inventado automaticamente.
**Nunca informe tokens, senhas ou chaves de API nesses formulários.**

## Produtos e catálogo

- Produtos: criar, editar, arquivar/excluir (com confirmação), preço,
  descrição, disponibilidade, destaque, grupos de opções/adicionais, imagem
  principal e galeria de fotos.
- O painel mostra o preço sugerido e a margem; preço manual só é permitido
  quando a configuração técnica correspondente autoriza.
- Categorias: nome, slug, imagem, posição, exibição na homepage e ativação.

## Pedidos e produção

- Pedidos: filtros por status, período, número, cliente e telefone; detalhe com
  itens, personalizações, entrega e pagamento.
- Status: transições válidas são validadas no backend (ex.: `Confirmado` reserva
  estoque e cria tarefas; `Em produção` consome; `Cancelado` estorna).
- Produção: agenda por dia/horário, capacidade, dias bloqueados e tarefas.
- Histórico de alterações: Auditoria (quem, quando, IP e observação).

## Estoque e receitas

- Ingredientes: cadastro, unidade, quantidade, mínimo, custo, fornecedor,
  validade e ativação.
- Fichas técnicas: rendimento, custo de mão de obra/embalagem e relação de
  ingredientes; o custo por unidade é calculado automaticamente.
- Movimentações: entradas, saídas, perdas, desperdício e ajustes; entradas
  podem gerar despesa financeira.
- Alertas de estoque baixo e vencimento em até 30 dias na tela de estoque.

Regras preservadas: baixa transacional e idempotente por pedido, reserva,
consumo e estorno — nunca altere código para "corrigir" estoque manualmente;
use uma movimentação registrada.

## Financeiro

- Dashboard com faturamento, recebido, custo de produção, despesas, resultado
  estimado, lucro realizado, saldo de caixa e gráficos.
- Despesas, outras entradas, contas a pagar/receber e recorrências.
- Exportação CSV e PDF.
- Estornos: a operação é idempotente e registra o motivo; resultados incertos
  exigem conciliação manual no provedor.

Faturamento, recebido e lucro são grandezas distintas e aparecem separadas.

## Configurações e integrações

O proprietário administra configurações **comerciais** (entrega, parâmetros
de negócio, conteúdos e agente de IA dentro dos limites do formulário).
Parâmetros técnicos, credenciais, tokens e chaves de API ficam restritos ao
DESENVOLVEDOR e nunca são exibidos por completo no painel.

## Usuários e cargos

Ver `GUIA_GERENCIAMENTO_USUARIOS.md`.
