"""Formulários do painel administrativo."""

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.forms import inlineformset_factory

from apps.core.hierarchy import ROLE_CHOICES, ROLE_LABELS
from apps.core.models import User
from apps.catalog.models import Category, Product, ProductImage
from apps.customers.models import Customer
from apps.finance.models import Expense, OtherIncome
from apps.inventory.models import Ingredient, Recipe, RecipeIngredient, StockMovement
from apps.marketing.models import GalleryCategory, GalleryImage
from apps.orders.models import Order
from apps.whatsapp.models import AgentConfig


def _style_fields(form):
    for field in form.fields.values():
        field.widget.attrs.setdefault(
            "class", "w-full rounded-xl border border-brand-line bg-white px-4 py-3 text-sm"
        )
    return form


ProductImageFormSet = inlineformset_factory(
    Product,
    ProductImage,
    fields=("image", "alt", "position"),
    extra=2,
    can_delete=True,
)


class PainelLoginForm(AuthenticationForm):
    username = forms.EmailField(label="E-mail")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "w-full rounded-xl border border-brand-line bg-white px-4 py-3 text-sm")


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name", "slug", "category", "option_groups", "short_description", "description",
            "price", "size_options", "lead_time_days", "is_available", "is_featured",
            "image", "ingredients_info",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "w-full rounded-xl border border-brand-line bg-white px-4 py-3 text-sm")


class GalleryImageForm(forms.ModelForm):
    class Meta:
        model = GalleryImage
        fields = ["title", "image", "alt", "description", "category", "position", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class GalleryCategoryForm(forms.ModelForm):
    class Meta:
        model = GalleryCategory
        fields = ["name", "slug", "description", "position", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "slug", "description", "image", "is_active", "show_in_home", "position"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "w-full rounded-xl border border-brand-line bg-white px-4 py-3 text-sm")


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["name", "email", "phone", "cep", "address", "complement", "city", "state", "notes", "accepts_marketing"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "w-full rounded-xl border border-brand-line bg-white px-4 py-3 text-sm")


class OrderStatusForm(forms.ModelForm):
    note = forms.CharField(label="Observação da alteração", required=False, widget=forms.Textarea)

    class Meta:
        model = Order
        fields = ["status"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].widget.attrs["class"] = "w-full rounded-xl border border-brand-line bg-white px-4 py-3 text-sm"
        self.fields["note"].widget.attrs["rows"] = 2
        self.fields["note"].widget.attrs["class"] = "w-full rounded-xl border border-brand-line bg-white px-4 py-3 text-sm"


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["description", "category", "amount", "date", "due_date", "is_paid",
                  "paid_at", "supplier", "payment_method", "notes"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "w-full rounded-xl border border-brand-line bg-white px-4 py-3 text-sm")


class OtherIncomeForm(forms.ModelForm):
    class Meta:
        model = OtherIncome
        fields = ["description", "category", "amount", "date", "is_received", "received_at", "notes"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "w-full rounded-xl border border-brand-line bg-white px-4 py-3 text-sm")


class AgentConfigForm(forms.ModelForm):
    working_days = forms.MultipleChoiceField(
        label="Dias de atendimento",
        choices=[
            (0, "Segunda"), (1, "Terça"), (2, "Quarta"), (3, "Quinta"),
            (4, "Sexta"), (5, "Sábado"), (6, "Domingo"),
        ],
        required=False,
    )

    class Meta:
        model = AgentConfig
        fields = [
            "is_enabled", "ai_enabled", "persona_instructions", "greeting",
            "away_message", "fallback_message", "working_hours_start",
            "working_hours_end", "closed_dates", "handoff_note",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.working_days:
            self.initial["working_days"] = [str(d) for d in self.instance.working_days]
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "w-full rounded-xl border border-brand-line bg-white px-4 py-3 text-sm")

    def clean_working_days(self):
        return [int(v) for v in self.cleaned_data.get("working_days", [])]


RecipeIngredientFormSet = inlineformset_factory(
    Recipe,
    RecipeIngredient,
    fields=("ingredient", "quantity", "notes"),
    extra=2,
    can_delete=True,
)


class RecipeForm(forms.ModelForm):
    class Meta:
        model = Recipe
        fields = ["product", "name", "yield_quantity", "labor_cost", "packaging_cost", "notes", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class StockMovementForm(forms.Form):
    TYPES = [
        (StockMovement.TYPE_IN, "Entrada de ingredientes"),
        (StockMovement.TYPE_OUT, "Saída manual"),
        (StockMovement.TYPE_LOSS, "Perda"),
        (StockMovement.TYPE_WASTE, "Desperdício"),
        (StockMovement.TYPE_ADJUSTMENT, "Ajuste de inventário"),
    ]

    ingredient = forms.ModelChoiceField(queryset=Ingredient.objects.filter(is_active=True))
    movement_type = forms.ChoiceField(choices=TYPES, label="Tipo de movimentação")
    quantity = forms.DecimalField(min_value=0.001, max_digits=12, decimal_places=3)
    unit_cost = forms.DecimalField(min_value=0, max_digits=10, decimal_places=2, required=False)
    date = forms.DateField(required=False)
    reason = forms.CharField(max_length=240, required=False)
    generate_expense = forms.BooleanField(
        required=False, label="Gerar despesa financeira (apenas entradas)"
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class OrderFilterForm(forms.Form):
    status = forms.ChoiceField(choices=[], required=False)
    de = forms.DateField(label="De", required=False, input_formats=["%Y-%m-%d"])
    ate = forms.DateField(label="Até", required=False, input_formats=["%Y-%m-%d"])
    q = forms.CharField(label="Buscar", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = [("", "Todos")] + Order.STATUS_CHOICES


class UserCreateForm(forms.Form):
    """Criação de conta interna sem expor campos de privilégio no POST.

    O cargo permitido é limitado pelo cargo de quem cria. A conta nasce sem
    senha utilizável; o envio do link de redefinição é feito na view.
    """

    name = forms.CharField(label="Nome completo", max_length=150)
    email = forms.EmailField(label="E-mail")
    role = forms.ChoiceField(label="Cargo", choices=[])

    def __init__(self, *args, allowed_roles=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.allowed_roles = tuple(allowed_roles)
        self.fields["role"].choices = [
            (value, label) for value, label in ROLE_CHOICES if value in self.allowed_roles
        ]
        _style_fields(self)

    def clean_role(self):
        role = self.cleaned_data["role"]
        if role not in self.allowed_roles:
            raise ValidationError("Cargo não permitido para o seu nível de acesso.")
        return role

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        validate_email(email)
        if User.objects.filter(email=email).exists():
            raise ValidationError("Já existe uma conta com este e-mail.")
        return email


class UserFilterForm(forms.Form):
    """Filtros da tela de gerenciamento de usuários."""

    q = forms.CharField(label="Nome ou e-mail", required=False)
    role = forms.ChoiceField(label="Cargo", choices=[], required=False)
    is_active = forms.ChoiceField(
        label="Situação",
        choices=[("", "Todas"), ("1", "Ativa"), ("0", "Bloqueada")],
        required=False,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].choices = [("", "Todos")] + list(ROLE_CHOICES)
        _style_fields(self)


class RoleChangeForm(forms.Form):
    """Formulário de troca de cargo com confirmação explícita.

    Os cargos oferecidos são calculados no servidor a partir do cargo de quem
    edita. Um POST manipulado com um cargo fora dessa lista é rejeitado pelo
    ``clean_role`` antes de qualquer alteração no banco.
    """

    role = forms.ChoiceField(label="Novo cargo", choices=[])
    confirmado = forms.BooleanField(
        label="Confirmo a alteração de cargo deste usuário", required=True
    )
    motivo = forms.CharField(label="Motivo (registrado na auditoria)", required=False, max_length=300)

    def __init__(self, *args, allowed_roles=(), target=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.allowed_roles = tuple(allowed_roles)
        # Nunca pré-selecionar o cargo atual: ele não é um destino válido e um
        # clique em "Confirmo a alteração" poderia promover a conta por engano.
        self.fields["role"].choices = [("", "Selecione o novo cargo")] + [
            (value, label) for value, label in ROLE_CHOICES if value in self.allowed_roles
        ]
        if target is not None:
            self.initial.setdefault("motivo", "")
        _style_fields(self)

    def clean_role(self):
        role = self.cleaned_data["role"]
        if role not in self.allowed_roles:
            raise ValidationError("Cargo não permitido para o seu nível de acesso.")
        return role

    @property
    def role_label(self) -> str:
        """Rótulo legível do cargo escolhido (para a auditoria)."""

        return ROLE_LABELS.get(self.cleaned_data.get("role", ""), "")
