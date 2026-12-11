# Painel administrativo (Fase 5)

Acesso: `/painel/` (login com o e-mail e a senha de um usuário da equipe).
O admin avançado do Django continua disponível em `/admin/`.

## Dashboard

Indicadores calculados a partir do banco, com filtro por período (7/30/90 dias ou
intervalo personalizado):

- faturamento **confirmado** (status confirmado → concluído);
- variação contra o período anterior;
- pedidos no período, pendentes e concluídos;
- ticket médio;
- gráfico de faturamento diário (Chart.js, arquivo local);
- produtos mais vendidos e pedidos recentes.

**Faturamento não é lucro.** Lucro estimado, despesas e custos de produção aparecem
como *indisponíveis* até as Fases 6 (receitas/estoque) e 7 (financeiro). Nenhum valor
é preenchido com zero ou estimativa inventada. Estoque baixo também depende da Fase 6.

## CRUDs

- Produtos: criar/editar/excluir, incluindo preço, categorias, grupos de opções,
  disponibilidade, destaque, imagem principal e galeria de fotos do produto.
- Categorias: criar/editar/excluir, ordenação, imagem e exibição na homepage.
- Galeria: criar/editar/excluir fotografias, com título, texto alternativo,
  descrição, categoria e ordem. Arraste os cartões (ou use Alt + setas) para
  reordenar; a ordem é salva automaticamente.
- Categorias da galeria: criar/editar/excluir grupos para organizar as fotos.
- Clientes: criar/editar/excluir, com total de pedidos e gasto calculados.

- Estoque e produção: ingredientes, fichas técnicas, dias e horários de produção.
- Cupons e configurações: entrega/retirada, parâmetros do sistema e financeiro.
- Conteúdos: homepage, diferenciais, páginas legais, depoimentos e Instagram.

As fotografias reais ficam em `imagens_loja/` e podem ser importadas para a mídia
com `python manage.py import_store_photos` (idempotente). A imagem principal do
hero e da seção "Sobre" é definida no registro ativo de "Conteúdo da homepage".

## Papéis e permissões

Além de `is_staff`, o painel exige um cargo administrativo
(DESENVOLVEDOR, PROPRIETÁRIO ou GERENTE) e uma permissão de modelo por área.
A hierarquia completa e a matriz estão em
[`ARQUITETURA_PERMISSOES.md`](ARQUITETURA_PERMISSOES.md).

- `/painel/usuarios/` — gestão de contas e cargos (desenvolvedor/proprietário).
- `/painel/permissoes/` — grupos e permissões granulares (somente desenvolvedor).
- `python manage.py setup_roles` cria os grupos (inclui **Gerente**).
- Nenhum cliente da loja recebe acesso ao painel.

Todas as operações geram registro de auditoria.

## Pedidos

Lista com filtros por status, período, número, cliente ou telefone. A tela de detalhe
mostra itens, personalizações, valores, entrega e pagamento.

Transições permitidas:

```
Recebido → Aguardando pagamento / Aguardando orçamento / Confirmado / Cancelado
Aguardando pagamento ou orçamento → Confirmado / Cancelado
Confirmado → Em produção / Pronto / Cancelado
Em produção → Pronto / Cancelado
Pronto → Saiu para entrega / Concluído / Cancelado
Saiu para entrega → Concluído / Cancelado
Concluído e Cancelado → estados finais
```

A observação informada na mudança é gravada na auditoria junto com o usuário, IP e
user-agent.

## Segurança

- Acesso restrito a `is_staff`; visitantes são redirecionados para o login do painel.
- Usuários autenticados sem permissão recebem `403`.
- Todas as ações de alteração usam POST com CSRF.
- O log de auditoria não pode ser editado nem excluído pelo admin.
