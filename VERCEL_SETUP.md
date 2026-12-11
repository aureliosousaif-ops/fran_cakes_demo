# Configuração Vercel — FranCakes Demo (Django)

Site alvo: https://democakes.vercel.app  
Projeto Vercel (exemplo): https://vercel.com/aurelioap46-3803s-projects/demo_cakes  
Repo: https://github.com/aureliosousaif-ops/fran_cakes_demo

## Variáveis de ambiente (Settings → Environment Variables)
Configure em **Production** (e Preview se desejar):

- `DJANGO_SETTINGS_MODULE` = `config.settings.production`
- `SECRET_KEY` = chave longa aleatória (obrigatória em prática)
- `ALLOWED_HOSTS` = `democakes.vercel.app,.vercel.app`
- `CSRF_TRUSTED_ORIGINS` = `https://democakes.vercel.app,https://*.vercel.app`
- `DATABASE_URL` = `postgresql://...` (obrigatório para funcionamento real; SQLite não é persistente/confiável em serverless)

Opcional (conforme uso): `SECURE_SSL_REDIRECT` (default true em production), email/integrações — deixe vazio se não usar.

## Banco de dados
- Use **PostgreSQL externo** (Neon, Supabase, Railway, etc.). 
- Após criar o banco, coloque a URL em `DATABASE_URL`.
- Migrações: este projeto usa Django migrations; em deploy serverless pode ser necessário rodar `python manage.py migrate` em um passo controlado (job/CI) ou localmente apontando para o DB de produção **com cuidado**. **Não rode migrações destrutivas.**

## Observações importantes
- Arquivos em `media/` enviados em runtime não persistem na Vercel (filesystem efêmero). Para produção real, use storage externo (S3 etc.) — não incluso neste demo.
- O build pode falhar por tamanho se muitas deps pesadas forem instaladas; já há `.vercelignore` para excluir imagens/docs pesados do repo.

## Após alterar variáveis
Faça **Redeploy** (Disable cache se o build anterior falhou por cache).
