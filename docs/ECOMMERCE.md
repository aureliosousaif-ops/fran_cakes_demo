# E-commerce — configuração e regras (Fase 3)

## Opções e preços

1. No admin, crie **Grupos de opções** (ex.: Tamanho, Massa, Recheio, Cobertura, Decoração).
2. Dentro de cada grupo, cadastre as **Opções** com o acréscimo de preço (`price_delta`).
   Use `0,00` quando a opção não altera o valor.
3. Vincule os grupos ao produto no campo **Grupos de opções**.

O preço unitário é sempre `preço base + acréscimos das opções`, calculado no backend
(`apps/catalog/pricing.py`). O navegador envia apenas IDs; valores enviados pelo
navegador são ignorados. O campo anterior `size_options` continua funcionando como
fallback para produtos sem grupos cadastrados.

## Personalização

Na página do produto o cliente informa: opções, texto personalizado, data desejada,
observações e quantidade. Marcando **"É uma encomenda especial?"**, o pedido entra
como `Aguardando orçamento` e a forma de pagamento é forçada para orçamento.

## Entrega e retirada

Em **Configuração de entrega** (admin) defina:

- retirada e/ou entrega habilitadas;
- taxa de entrega;
- valor mínimo para entrega grátis (zero desativa);
- instruções exibidas no carrinho.

Sem valores cadastrados, a entrega aparece como **"A combinar"** — nenhuma taxa é
inventada.

Regras por CEP podem ser cadastradas em `AppSetting` com a chave
`delivery_zip_rules`, no formato JSON:
`[{"prefix":"013","fee":"18.50"}]`. O prefixo mais específico vence; sem regra,
usa-se a taxa base. Integração com transportadora exige credenciais externas —
não é simulada.

Horários e datas são validados pela capacidade em `apps.production.services`.

## Cupons

Cadastre código, tipo (percentual ou valor fixo), valor, compra mínima, limite de usos
e validade. O desconto é validado no carrinho **e novamente no checkout**. O contador
de usos é incrementado de forma atômica junto com a criação do pedido.

## Checkout e pedidos

- Dados obrigatórios: nome, e-mail, telefone com DDD e aceite da política de privacidade.
- Entrega exige CEP (8 dígitos), endereço, cidade e estado.
- Pedido criado em transação única: itens, desconto, taxa, cupom e token são gravados juntos.
- Snapshot: nome do produto, opções e preços ficam registrados no item do pedido,
  mesmo que o produto seja depois alterado ou excluído.
- Acesso: o cliente recebe um token de acompanhamento; só a sessão que criou o pedido
  (ou o administrador) consegue abrir os detalhes.

## Pagamentos — estado real

O Mercado Pago **ainda não está integrado** (Fase 8). Ao finalizar com PIX ou cartão,
o pedido fica em `Aguardando pagamento` e nenhum valor é cobrado. A confirmação só
ocorrerá quando o webhook validado do provedor existir — nunca pelo retorno do navegador.
