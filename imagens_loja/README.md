# Fotografias reais da loja

Fotografias reais da Fran Menezes Doceria, extraídas das capturas do Instagram
em `imagens_fran/` (arquivos `.mhtml`), sem redesenho, corte ou distorção do bolo.

**Estas fotos não são usadas na introdução.** A intro é um plano contínuo
construído em SVG/CSS com GSAP, inspirado no GIF de referência. As fotos desta
pasta alimentam site, catálogo e galeria: execute
`python manage.py import_store_photos` para gerar os WebP em `media/` e
cadastrá-las no banco (hero, sobre, categorias e galeria).

| Arquivo | Captura de origem |
|---|---|
| `bolo-frutas-vermelhas.jpg` | `bolo_barbie.mhtml` |
| `bolo-red-velvet-morangos.jpg` | `bolo_barbie.mhtml` |
| `bolo-chocolate-coco.jpg` | `bolo_barbie.mhtml` |
| `bolo-nude-morangos.jpg` | `fran3.mhtml` |

Versões otimizadas (WebP, proporções preservadas) estão em `media/` e são usadas
em hero, seção Sobre, categorias e galeria. A introdução é animação em SVG/CSS e
não utiliza fotografias.
