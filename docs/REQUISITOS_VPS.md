# Requisitos mínimos e recomendados da VPS — Fran Menezes Doceria

**Data:** 23/11/2026  
**Natureza:** estimativa de preparação, **não validada em servidor real**. Os números abaixo
devem ser revisados após medir a aplicação em staging (Fase 6 do
`docs/GUIA_IMPLANTACAO_VPS.md`). Nenhuma VPS foi contratada ou configurada nesta etapa.

## 1. Requisitos de software (bloqueantes)

| Componente | Mínimo aceitável | Recomendado | Por quê |
|---|---|---|---|
| Sistema operacional | Ubuntu 24.04 LTS | Ubuntu 24.04 LTS (ou 26.04 LTS após conferir Python) | LTS com suporte até mai/2029 (24.04) / mai/2031 (26.04) |
| Python | **3.11** | **3.12** | Pillow 13.0.0 e django-filter 26.2 exigem `>=3.11`; Django 5.2 suporta 3.10–3.14. Ubuntu 22.04 traz 3.10 → **incompatível com os pins atuais** |
| PostgreSQL | **14** | **16** (padrão do Ubuntu 24.04) | Django 5.2 suporta PostgreSQL 14+ |
| Driver | psycopg 3.2+ (`[binary]`) | 3.3.x | Django exige psycopg 3.1.8+; já fixado em `requirements.txt` |
| Servidor WSGI | Gunicorn 23.0.0 | 23.0.0 | Já fixado em `requirements.txt`; requer Linux (`fcntl`) |
| Proxy TLS | Nginx + Certbot | Nginx + Certbot (`python3-certbot-nginx`) | Terminação TLS e `/static/`, `/media/` |
| Cliente PostgreSQL | `postgresql-client` | `postgresql-client` | `backup_db` usa `pg_dump` em produção |
| Git | qualquer versão LTS | 2.40+ | Deploy por código versionado; `.env`/`media/` fora do repo |

## 2. Dimensionamento da VPS

| Recurso | Mínimo | Recomendado | Observação |
|---|---:|---:|---|
| vCPU | 2 | 4 | Gunicorn `gthread`: padrão 3 workers × 2 threads |
| RAM | 2 GB | 4 GB | Reservar ~150–300 MB por worker + PostgreSQL (`shared_buffers` ≈ 25% da RAM) + sistema |
| Disco SSD | 20 GB | 40–80 GB NVMe | Código ~0,1 GB; estáticos ~alguns MB; mídia cresce com fotos; logs com rotação |
| Volume de backup | 10 GB | 20–40 GB separado | Backup diário de banco + `media/`; retenção padrão 14 dias |
| Tráfego | ~1 TB/mês | ~2 TB/mês ou mais | Fotos e estáticos servidos pelo Nginx; ajustar após medir |
| Rede | 1 IPv4 | IPv4 + IPv6 | DNS real é decisão humana; portas 22/80/443 abertas, 8000 **fechada** |
| Snapshots | — | 1 snapshot semanal + cópia externa de backup | Rollback e sobrevivência à perda da VPS |
| Localização | Região próxima ao público | Região próxima + backup em região distinta | Latência e resiliência |

**Regra prática de memória para o Gunicorn:**

```
memória aproximada = (WEB_CONCURRENCY × WEB_THREADS × 150–300 MB) + PostgreSQL + sistema
```

Exemplo com os padrões (3×2 = 6 threads): ~0,9–1,8 GB para a app + ~0,5 GB PostgreSQL +
~0,3 GB sistema → **2 GB é o mínimo apertado; 4 GB é confortável**. Reduzir
`WEB_CONCURRENCY` para 2 em VPS de 2 GB se houver pressão de memória.

## 3. Requisitos de configuração (checklist rápido)

- [ ] `python3 --version` ≥ 3.11 na host.
- [ ] `pg_isready` OK; role `fran_app` com senha fora do código e `CREATEDB` **apenas**
      durante os testes de staging.
- [ ] PostgreSQL com `client_encoding=UTF8` e `timezone=UTC` para o role da app
      (`USE_TZ=True` no projeto).
- [ ] `max_connections` ≥ `WEB_CONCURRENCY × WEB_THREADS + margem`.
- [ ] `.env` com `640 root:www-data`, ignorado pelo Git, sem valores fictícios confundíveis
      com credenciais reais.
- [ ] `TRUSTED_PROXY_IPS=127.0.0.1`, `TRUST_X_FORWARDED_FOR=False` com Nginx local.
- [ ] `SECURE_SSL_REDIRECT=True` somente após HTTPS externo funcionando.
- [ ] `collectstatic` executado **antes** de iniciar o Gunicorn (manifesto do WhiteNoise).
- [ ] `logs/`, `media/`, `staticfiles/` e `/var/backups/fran` com owner/permissões corretos.
- [ ] `client_max_body_size` do Nginx ≥ `MAX_UPLOAD_MB` (padrão 8 MB) com folga.
- [ ] Backup diário (banco + mídia + manifesto SHA-256) e ensaio de restauração em banco
      separado antes do go-live.
- [ ] Cópia externa do backup definida como decisão humana; retenção local não basta.

## 4. Explicitamente fora do escopo nesta etapa

- Nenhuma credencial real, domínio ou DNS foi configurado.
- Nenhuma migração SQLite → PostgreSQL foi executada; o procedimento está documentado no
  guia, mas o resultado é desconhecido.
- Nenhuma VPS foi contratada, acessada ou testada. **Não declarar o ambiente pronto.**
- Redis, Sentry, CI e uptime externo são recomendações futuras (P1), não requisitos deste
  preparatório; o pacote `redis` sequer está em `requirements.txt`.
