"""Endpoints de autenticação e auditoria."""

from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .audit import log_action
from .hierarchy import ROLE_LABELS, apply_role, assert_can_change_role
from .models import AuditLog, User
from .permissions import HasModelPermission, IsDeveloperOrOwner


@extend_schema(
    responses=inline_serializer(
        name="MeResponse",
        fields={
            "id": serializers.IntegerField(),
            "email": serializers.EmailField(),
            "name": serializers.CharField(),
            "is_staff": serializers.BooleanField(),
            "is_superuser": serializers.BooleanField(),
            "role": serializers.CharField(),
            "role_display": serializers.CharField(),
        },
    )
)
class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        return Response(
            {
                "id": user.pk,
                "email": user.email,
                "name": user.name,
                "is_staff": user.is_staff,
                "is_superuser": user.is_superuser,
                "role": user.role,
                "role_display": user.get_role_display(),
            }
        )


class AuditLogSerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source="user.email", read_only=True, default="")
    action_display = serializers.CharField(source="get_action_display", read_only=True)

    class Meta:
        model = AuditLog
        fields = [
            "id", "created_at", "user", "user_email", "action", "action_display",
            "model_label", "object_id", "object_repr", "changes", "ip_address",
        ]


class AuditLogListView(generics.ListAPIView):
    """Somente equipe: trilha de auditoria."""

    serializer_class = AuditLogSerializer
    permission_classes = [HasModelPermission]
    codename = "core.view_auditlog"
    filterset_fields = ["action", "user", "model_label"]
    search_fields = ["object_repr", "ip_address", "user__email"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return AuditLog.objects.select_related("user").all()


class UserSerializer(serializers.ModelSerializer):
    """Serialização segura de usuários: sem hash de senha ou segredos."""

    role_display = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = User
        fields = [
            "id", "email", "name", "role", "role_display", "is_active",
            "is_staff", "date_joined", "last_login",
        ]


class UserListView(generics.ListAPIView):
    """Lista usuários para desenvolvedores e proprietários."""

    serializer_class = UserSerializer
    permission_classes = [IsDeveloperOrOwner]
    filterset_fields = ["role", "is_active"]
    search_fields = ["name", "email"]
    ordering_fields = ["date_joined", "email"]
    ordering = ["email"]

    def get_queryset(self):
        return User.objects.all()


class UserRoleUpdateView(APIView):
    """Altera cargo por API aplicando exatamente as regras do painel.

    Rejeita valores arbitrários de ``role`` e nunca aceita ``is_superuser``
    enviado pelo cliente: o campo é derivado do cargo em ``apply_role``.
    """

    permission_classes = [IsDeveloperOrOwner]
    serializer_class = UserSerializer

    @extend_schema(request=UserSerializer, responses=UserSerializer)
    @transaction.atomic
    def post(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        new_role = request.data.get("role", "")
        assert_can_change_role(request.user, target, new_role)
        old_role = target.role
        apply_role(target, new_role)
        log_action(request, AuditLog.ACTION_UPDATE, target, changes={
            "cargo_anterior": ROLE_LABELS[old_role],
            "cargo_novo": ROLE_LABELS[new_role],
            "alterado_por": request.user.email,
            "data_hora": timezone.now().isoformat(),
            "origem": "api",
        })
        return Response(UserSerializer(target).data, status=status.HTTP_200_OK)
