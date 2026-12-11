"""Textos base das páginas institucionais, editáveis pelo painel.

São textos genéricos de privacidade/termos — não contêm dados inventados
sobre a proprietária, endereço, CNPJ ou contato.
"""

from django.db import migrations

PAGES = [
    (
        "privacidade",
        "Política de Privacidade",
        (
            "<p>A Fran Menezes Doceria respeita a sua privacidade e está comprometida com a "
            "proteção dos seus dados pessoais, em conformidade com a Lei Geral de Proteção "
            "de Dados (LGPD — Lei nº 13.709/2018).</p>"
            "<h2>Quais dados coletamos</h2>"
            "<p>Podemos coletar dados que você nos informa ao fazer uma encomenda, como nome, "
            "telefone, e-mail, endereço de entrega e detalhes da personalização do pedido. "
            "Também podemos registrar dados técnicos básicos necessários ao funcionamento "
            "e à segurança do site.</p>"
            "<h2>Como usamos os dados</h2>"
            "<p>Os dados são utilizados para processar encomendas, agendar produção e "
            "entrega, responder às suas solicitações e cumprir obrigações legais. "
            "Não vendemos seus dados pessoais.</p>"
            "<h2>Compartilhamento</h2>"
            "<p>Dados podem ser compartilhados apenas com prestadores necessários à "
            "operação, como meios de pagamento e serviços de entrega, sempre que "
            "necessários para a conclusão da sua compra.</p>"
            "<h2>Seus direitos</h2>"
            "<p>Você pode solicitar acesso, correção, exclusão ou portabilidade dos seus "
            "dados, além de informações sobre o tratamento, por meio dos canais oficiais "
            "de contato da doceria.</p>"
            "<h2>Alterações</h2>"
            "<p>Esta política pode ser atualizada. A versão vigente estará sempre "
            "disponível nesta página.</p>"
        ),
    ),
    (
        "termos",
        "Termos de Uso",
        (
            "<p>Ao utilizar este site, você concorda com os termos a seguir.</p>"
            "<h2>Encomendas</h2>"
            "<p>Pedidos de bolos personalizados podem exigir prazo mínimo de antecedência "
            "e confirmação de disponibilidade. O valor final é informado antes da "
            "confirmação da encomenda.</p>"
            "<h2>Pagamento</h2>"
            "<p>Somente pagamentos validados pelos meios oficiais de pagamento são "
            "considerados confirmados. A confirmação não é presumida apenas pelo "
            "retorno à página de sucesso.</p>"
            "<h2>Conteúdo</h2>"
            "<p>Fotografias, textos e elementos visuais deste site são de propriedade da "
            "Fran Menezes Doceria ou foram licenciados para uso aqui, não sendo "
            "permitida a reprodução sem autorização.</p>"
            "<h2>Contato</h2>"
            "<p>Em caso de dúvidas, utilize os canais oficiais de atendimento divulgados "
            "na página de contato.</p>"
        ),
    ),
]


def seed(apps, schema_editor):
    LegalPage = apps.get_model("website", "LegalPage")
    for slug, title, content in PAGES:
        LegalPage.objects.get_or_create(
            slug=slug, defaults={"title": title, "content": content, "is_active": True}
        )


def unseed(apps, schema_editor):
    LegalPage = apps.get_model("website", "LegalPage")
    LegalPage.objects.filter(slug__in=[item[0] for item in PAGES]).delete()


class Migration(migrations.Migration):
    dependencies = [("website", "0002_differentiator_legalpage")]

    operations = [migrations.RunPython(seed, unseed)]
