# Assets da marca

## Situação atual

A logo oficial foi localizada na captura `imagens_fran/logo.mhtml` (arte rosa com
monograma FM e lockup "FRAN MENEZES DOCERIA") e foi **exportada sem redesenho** para:

| Arquivo | Uso |
|---|---|
| `static/assets/brand/logo-oficial.webp` | OG image e lockup completo |
| `static/assets/brand/logo-mono-oficial.webp` | Header, footer, intro e painel |
| `static/assets/brand/favicon-oficial.png` | Favicon |

Os antigos SVGs provisórios (`logo-fm.svg`, `logo-fm-light.svg`, `favicon.svg`)
permanecem no repositório apenas como legado, sem referência nos templates.

As fotografias reais estão em `imagens_loja/` (bolos, doces, salgados e loja) e são
importadas para `media/` pelo comando `import_store_photos`. Placeholders SVG seguem
sendo usados apenas onde ainda não há produto cadastrado.

## Como substituir

1. Coloque os arquivos originais em `static/assets/brand/` e
   `static/assets/images/` (crie a pasta se necessário).
2. Prefira manter os **mesmos nomes de arquivo** acima para não precisar alterar
   templates. Se usar outros nomes, atualize as referências em `templates/`.
3. Preserve as proporções originais da logo. Não a redesenhe.
4. Fotografias: exportar em **WebP ou AVIF**, com largura máxima adequada ao uso
   (ex.: 1600 px para hero, 900 px para cards) e lazy loading quando aplicável.
5. Rodar `python manage.py collectstatic` em produção.

## Ornamentos

Os SVGs em `static/assets/patterns/` (`floral-corner.svg`, `floral-spray.svg`,
`petal.svg`) são **criações originais para o projeto**, não substitutos da logo.
Podem ser usados livremente e ajustados conforme a direção de arte.

## Intro cinematográfica

A abertura é um **plano contínuo** construído com elementos independentes em
SVG/CSS e animados com GSAP — não é uma sequência de quadros nem usa fotografias.
O GIF `imagens_fran/Animação da doce jornada Fran Menezes Doceria.gif` serviu
apenas como referência de aparência, sequência e movimento.

Etapas encadeadas em uma única linha do tempo: massas descem e se encaixam no
suporte, o recheio se espalha, a espátula espalha a cobertura, a ganache desce,
o saco de confeitar cria as rosetas, morangos e flores surgem, o bolo gira e se
dissolve na seda rosa, dando lugar ao monograma FM, ao nome, ao slogan e ao botão.
Há partículas, pétalas, bokeh, parallax e câmera virtual em movimento contínuo.

As fotografias reais em `imagens_loja/` (organizadas em `bolos/`, `doces/`,
`salgados/` e `loja/`) são usadas no **hero, categorias, seção Sobre, galeria e
páginas de produto**. O comando `python manage.py import_store_photos` gera WebP
otimizados em `media/` e cadastra as fotos na galeria de forma idempotente. A
introdução não faz referência a eles. A cena da marca usa o monograma exportado
da arte original (`logo-mono-oficial.webp`), sem redesenho.

Por ser feita com transformações CSS e SVG, a intro não exige WebGL, mantém o
carregamento leve e funciona bem em celulares. Se o GSAP falhar ou o visitante
preferir movimento reduzido, a cena final estática é exibida com os links
"Pular introdução" / "Entrar na doceria" funcionando normalmente.

O GSAP e o ScrollTrigger estão versionados em `static/vendor/` (cópia local, sem CDN),
para que a animação funcione mesmo sem conexão externa. Se o GSAP falhar, o JavaScript
revela todos os elementos e os links "Pular introdução" / "Entrar na doceria" continuam
funcionando como links HTML normais.

## Dados de contato

Telefone/WhatsApp, endereço, horários e mapa **não foram fornecidos**. Preencher
em `.env` (ver `.env.example`) ou no painel administrativo quando implementado.
O template só exibe essas informações quando presentes — nunca usa valores fictícios.
