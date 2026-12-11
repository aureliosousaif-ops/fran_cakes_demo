# Auditoria de performance, SEO e acessibilidade

## Imagens

- Auditoria dos templates: **0 imagens sem `alt`**.
- `loading="lazy" decoding="async"` adicionados às imagens abaixo da dobra:
  favoritos, miniaturas do carrinho, prévia de galeria no painel, fotos de avaliações
  e cards de produtos (catálogo e homepage).
- Imagens acima da dobra mantiveram carregamento prioritário:
  hero da homepage (`fetchpriority="high"`), foto principal do produto
  (`fetchpriority="high"`) e cena da intro em SVG/CSS — todas com `decoding="async"`.
- Logos decorativos e SVGs florais pequenos permaneceram sem lazy (são críticos para
  identidade visual e custam poucos bytes).

## Skeleton loading

Aplicado **somente** onde existe carregamento assíncrono real (imagens lazy dos cards
de produto no catálogo e na homepage):

- CSS: `.skeleton-wrap::after` com shimmer e `.is-loaded` para ocultar.
- JS: `static/js/main.js` marca o wrapper como carregado no evento `load`/`error`
  (ou imediatamente se a imagem já veio do cache).
- Sem inline JS — compatível com a CSP existente.

## Índices criados (após análise dos filtros reais do código)

| Índice | Modelo | Justificativa |
|---|---|---|
| `idx_catalog_available_featured` | `Product(is_available, is_featured)` | Filtros recorrentes em catálogo, API de destaques, homepage, IA e WhatsApp |
| `idx_review_product_approved` | `ProductReview(product, is_approved)` | Página do produto e painel de moderação filtram por produto + aprovação |

Não foram criados índices para tabelas pequenas (cupons, contas, configurações) nem
para campos já indexados por FK/unique.

## Acessibilidade e responsividade

- Todos os `<button>` possuem `type` explícito.
- Labels envolvem checkbox/radio de personalização, entrega e LGPD.
- Skip link, `aria-live` no toast/chat e `aria-hidden` em elementos decorativos preservados.
- Tabelas administrativas permanecem dentro de contêineres com `overflow-x-auto`.

## Validação

- `node --check static/js/main.js` → OK.
- `python manage.py check` (dev e produção) → sem problemas.
- `makemigrations --check --dry-run` → sem mudanças pendentes.
- `python manage.py test` → **238/238 OK** (nenhuma funcionalidade existente quebrada).
- Backup anterior preservado em `backups/`.

## Não iniciado

Deploy em VPS — aguardando autorização.
