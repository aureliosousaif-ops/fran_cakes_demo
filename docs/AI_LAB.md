# Laboratório do Agente IA (Assistente Fran)

Página: `/painel/laboratorio-ia/` (no menu: **Laboratório IA**).
Acesso restrito a usuários autorizados (`is_staff`, permissão `ai_lab.view_labconversation`
e, se `AI_LAB_ALLOWED_USERS` estiver preenchido, apenas e-mails da lista).

## Configuração

No `.env`:

```env
GROQ_API_KEY=sua-chave
GROQ_MODEL=openai/gpt-oss-120b
GROQ_TIMEOUT=30
GROQ_MAX_TOKENS=900
AI_LAB_MAX_MESSAGES=20
AI_LAB_MAX_INPUT_CHARS=1000
AI_LAB_RATE_PER_MINUTE=20
```

A chave fica **somente no backend** (`config.settings.GROQ`) e nunca é enviada ao
navegador nem gravada em logs. O SDK oficial `groq` é usado em `apps/ai_lab/groq_client.py`.

> O modelo sugerido `llama-3.3-70b-versatile` foi testado com a chave atual e
> retornou 404 (sem acesso). O modelo configurado no `.env`, `openai/gpt-oss-120b`,
> está disponível e foi usado nos testes ao vivo.

## Ferramentas controladas

O modelo não acessa ORM nem SQL. Ele escolhe apenas estas funções:

`consultar_produtos`, `consultar_categorias`, `consultar_preco`, `consultar_estoque`,
`consultar_disponibilidade`, `consultar_agenda`, `calcular_orcamento`,
`criar_pedido_pendente`, `consultar_status_pedido`, `encaminhar_humano`.

Todas leem dados reais do banco. `criar_pedido_pendente` exige `confirmar=true`,
valida telefone/opções/capacidade e cria o pedido como **Aguardando pagamento** —
nunca confirma pagamento. Cada chamada é auditada em `LabToolCall`.

## Memória

- `LabConversation` pertence a um usuário; cada conversa tem seu próprio histórico.
- `LabMessage` guarda mensagens (usuário/assistente/ferramenta).
- `LabToolCall` guarda argumentos e resultados das ferramentas.
- `customer_data` fica separado do histórico e não é compartilhado entre conversas.
- `AI_LAB_MAX_MESSAGES` limita o histórico enviado ao modelo e remove mensagens antigas.

## Segurança

- Endpoint `POST /painel/laboratorio-ia/enviar/` exige sessão autenticada e CSRF.
- Mensagens são validadas (não vazias, sem caracteres de controle, até `MAX_INPUT_CHARS`).
- Limite de requisições por minuto por usuário via cache do Django (429 ao exceder).
- Erros da Groq são traduzidos em mensagens amigáveis; a chave é removida de logs.

## Testes executados

- 23 testes automatizados do laboratório (mock da Groq), cobrindo os 10 cenários
  pedidos, memória isolada, limite de histórico, CSRF, LGPD/credenciais e rate limit.
- Testes ao vivo com a Groq real: listagem de produtos, preço e orçamento consultaram
  dados cadastrados corretamente (ex.: bolo de R$ 150,00 + brigadeiro R$ 30,00 =
  R$ 180,00), produto inexistente não recebeu preço inventado e pergunta fora do
  escopo foi redirecionada para o cardápio.

**Limitação observada:** com `openai/gpt-oss-120b`, o modelo às vezes descreve a
criação do pedido em vez de chamar `criar_pedido_pendente`. A ferramenta e as regras
de negócio estão implementadas e testadas; a confiabilidade da decisão depende do
modelo. Se outro modelo com function calling estável estiver disponível, defina-o
em `GROQ_MODEL` sem alterar código.
