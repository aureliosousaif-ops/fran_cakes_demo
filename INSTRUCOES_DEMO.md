# FranCakes Demo (Protótipo Independente)

## Importante (integridade do projeto original)
- Este protótipo está em: `C:\Users\kitiz\Documents\francakes-demo`
- O projeto original em `C:\Users\kitiz\Documents\francakes` **não foi alterado** por este processo (cópia independente + banco/venv próprios).

## Requisitos (Windows 11)
- Python 3.12+ recomendado (testado no ambiente atual)
- Não requer Docker/WSL/VPS/serviços externos/credenciais reais

## Como iniciar (PowerShell)
Abra o PowerShell em `C:\Users\kitiz\Documents\francakes-demo`:

```powershell
cd C:\Users\kitiz\Documents\francakes-demo
.venv\Scripts\Activate.ps1
python manage.py runserver 8001
```

Se preferir sem ativar o venv explicitamente:
```powershell
cd C:\Users\kitiz\Documents\francakes-demo
.venv\Scripts\python manage.py runserver 8001
```

## Endereço local
- Site/health: http://127.0.0.1:8001/health/
- Painel admin (login): http://127.0.0.1:8001/painel/login/

## Usuário de demonstração
- **E-mail:** `admin@francakes.demo`
- **Senha:** `AdminDemo123!`
- Papel: superusuário (acesso amplo ao painel)

## Banco demonstrativo
- SQLite local: `db.sqlite3` (já criado e populado)
- Para **reiniciar** a base demo do zero (apaga dados atuais):
```powershell
cd C:\Users\kitiz\Documents\francakes-demo
Remove-Item db.sqlite3 -ErrorAction SilentlyContinue
.venv\Scripts\python manage.py migrate
.venv\Scripts\python seed_demo.py
```

## Dados de demonstração incluídos (seed)
- Usuário admin demo
- Categorias: Bolos, Doces
- Produtos: Bolo de Chocolate, Brigadeiro Gourmet (cx 12), Torta de Limão
- Ingredientes: Farinha de trigo, Açúcar, Chocolate em pó (com estoque/custos)
- Receita de exemplo (Bolo de Chocolate)
- Clientes: Maria Silva, João Souza
- Categorias financeiras + despesas/entradas de exemplo
- Pedido demo: `FM-DEMO-0001` (cliente Maria, confirmado, retirada, PIX) + tarefa de produção no dia atual

## Fluxo funcional sugerido (painel)
No painel (`/painel/`), logado como admin demo: cadastre/listar clientes, ver pedidos, atualizar status, produção, estoque e financeiro (passos 1,6–10 do roteiro do enunciado). Há pedido demo `FM-DEMO-0001`.

## Loja virtual (cliente) — fluxo de vendas
- Home: http://127.0.0.1:8001/
- Cardápio: http://127.0.0.1:8001/cardapio/
- Exemplo bolo (personalizável): http://127.0.0.1:8001/produto/bolo-chocolate/

Fluxo sugerido:
1. Acessar o cardápio e abrir um bolo (ex.: Bolo de Chocolate).
2. Usar o **personalizador** (opções de formato, tamanho, massa, recheio, cobertura, cor, topper, extras) e ver a **prévia** e o preço estimado atualizarem.
3. Preencher mensagem/observações/data desejada e adicionar ao carrinho.
4. No carrinho: alterar quantidade, editar personalização (“Editar personalização”), definir entrega/retirada e aplicar cupom (se houver).
5. Ir em Finalizar encomenda, preencher dados e confirmar (pedido demonstrativo, sem pagamento real).
6. No painel (`/painel/pedidos/`) o pedido aparece; é possível abrir detalhes e atualizar status (ex.: para Em produção / Concluído).

## Observações
- Integrações externas (WhatsApp/Mercado Pago reais) não são exigidas; o foco é o protótipo local demonstrável.
- IA/WhatsApp podem exigir credenciais; não configuradas neste demo.

