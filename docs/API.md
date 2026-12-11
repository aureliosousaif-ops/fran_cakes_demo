# API v1 — Fran Menezes Doceria

Base: `/api/v1/`

## Autenticação

- Sessão do Django (cookies + CSRF) — usada pelo site e pelo admin.
- Token DRF — para integrações: envie `Authorization: Token <chave>`.

Crie um token para um usuário da equipe:

```bash
python manage.py drf_create_token usuario@exemplo.com
```

| Endpoint | Método | Descrição | Acesso |
|---|---|---|---|
| `auth/token/` | POST | Login e retorno do token | público |
| `auth/me/` | GET | Dados do usuário autenticado | autenticado |

## Catálogo (público)

| Endpoint | Método | Descrição |
|---|---|---|
| `categorias/` | GET | Categorias ativas |
| `produtos/` | GET | Produtos, com `?search=`, `?ordering=price`, `?category__slug=`, `?is_available=` |
| `produtos/destaques/` | GET | Produtos em destaque disponíveis |
| `produtos/<slug>/` | GET | Detalhe com opções, imagens e personalizações |

## Carrinho e checkout (público, por sessão)

| Endpoint | Método | Descrição |
|---|---|---|
| `carrinho/` | GET | Itens e totais |
| `carrinho/adicionar/` | POST | Adicionar produto com opções |
| `carrinho/remover/<key>/` | POST | Remover item |
| `carrinho/cupom/` | POST / DELETE | Aplicar/remover cupom |
| `carrinho/entrega/` | POST | Definir retirada ou entrega |
| `checkout/` | POST | Criar pedido transacional |

Exemplo — adicionar com opções:

```json
{
  "product_id": 12,
  "options": { "option_3": ["7"] },
  "custom_text": "Feliz aniversário, Ana!",
  "desired_date": "2026-12-20",
  "quantity": 1
}
```

O preço **nunca** é recebido da API: apenas IDs de opções. O backend recalcula tudo.

## Administração (somente equipe)

| Endpoint | Descrição |
|---|---|
| `pedidos/` e `pedidos/<id>/` | Pedidos e itens |
| `clientes/` e `clientes/<id>/` | Clientes e histórico |
| `auditoria/` | Trilha de operações e autenticação |

Usuários sem `is_staff` recebem `403`; sem credenciais, `401`.

## Documentação viva

- OpenAPI: `/api/v1/schema/`
- Swagger UI: `/api/v1/docs/`

Throttling padrão: 60 req/min (anônimo) e 300 req/min (autenticado).

## Regras de segurança

- CSRF aplicado quando a autenticação é por sessão.
- Validação centralizada em `apps/core/validators.py`, reutilizada por forms e serializers.
- Operações administrativas geram `AuditLog` (não editável nem excluível pelo admin).
- Pedidos são acessíveis ao público apenas pelo token de acompanhamento da sessão.
