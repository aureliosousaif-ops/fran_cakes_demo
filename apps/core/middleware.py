"""Middlewares de segurança do núcleo da plataforma.

Além dos cabeçalhos de defesa, este módulo mantém o cargo gravado na sessão
sincronizado com o banco. Assim, uma promoção ou rebaixamento realizado no
painel invalida imediatamente sessões antigas — sem exigir logout manual.
"""

from django.contrib.auth import logout
from django.contrib.auth.models import AnonymousUser


class RoleSessionMiddleware:
    """Invalida a sessão quando o cargo do usuário mudou no servidor.

    O cargo é espelhado na sessão no primeiro acesso após o login. Se o valor
    gravado divergir do cargo atual do banco, a sessão é encerrada e o usuário
    é tratado como anônimo; as views protegidas redirecionam para o login.
    """

    SESSION_KEY = "_fran_user_role"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            stored = request.session.get(self.SESSION_KEY)
            if stored is None:
                # Sessões antigas (criadas antes deste middleware) são
                # adotadas: não faz sentido deslogar usuários legítimos.
                request.session[self.SESSION_KEY] = user.role
            elif stored != user.role:
                logout(request)
                request.user = AnonymousUser()
        return self.get_response(request)


class SecurityHeadersMiddleware:
    CSP = (
        "default-src 'self'; "
        "img-src 'self' data: https:; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "script-src 'self'; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Content-Security-Policy", self.CSP)
        response.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        response.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        return response
