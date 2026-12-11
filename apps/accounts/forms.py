"""Formulários da área do cliente."""

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.core.validators import validate_email

from apps.core.hierarchy import ROLE_CLIENT
from apps.core.models import User
from apps.customers.models import Customer
from apps.marketing.models import ProductReview

from .models import Address, Consent

FIELD_CLASS = "w-full rounded-xl border border-brand-line bg-white px-4 py-3 text-sm"


def _style(form):
    for field in form.fields.values():
        field.widget.attrs.setdefault("class", FIELD_CLASS)
    return form


class CustomerRegistrationForm(UserCreationForm):
    name = forms.CharField(label="Nome completo", max_length=150)
    phone = forms.CharField(label="Telefone/WhatsApp", max_length=20, required=False)
    accept_terms = forms.BooleanField(label="Li e aceito os termos e a política de privacidade")

    class Meta:
        model = User
        fields = ("name", "email", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style(self)
        self.fields["email"].label = "E-mail"

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        validate_email(email)
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("Já existe uma conta com este e-mail.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.name = self.cleaned_data["name"].strip()
        user.phone = self.cleaned_data.get("phone", "").strip()
        # Mesmo que alguém injete ``role``/``is_staff``/``is_superuser`` no
        # POST, o cadastro público só produz CLIENTE. Os campos nem existem
        # neste formulário (Meta.fields), mas a atribuição explícita registra
        # a intenção de segurança e protege contra futuras alterações.
        user.role = ROLE_CLIENT
        user.is_staff = False
        user.is_superuser = False
        if commit:
            user.save()
            Customer.objects.update_or_create(
                email=user.email,
                defaults={"name": user.name, "phone": user.phone, "user": user},
            )
            Consent.objects.update_or_create(
                user=user,
                kind="terms",
                defaults={"accepted": True},
            )
        return user


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("name", "email", "phone")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style(self)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Este e-mail já está em uso.")
        return email


class AddressForm(forms.ModelForm):
    class Meta:
        model = Address
        fields = ("label", "recipient", "phone", "cep", "address", "complement", "city", "state", "is_default")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style(self)
        self.fields["state"].widget.attrs["maxlength"] = 2

    def clean_state(self):
        return self.cleaned_data["state"].strip().upper()


class ReviewForm(forms.ModelForm):
    class Meta:
        model = ProductReview
        fields = ("rating", "comment", "image")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style(self)
        self.fields["comment"].widget = forms.Textarea(attrs={"rows": 4, "class": FIELD_CLASS})

    def clean_comment(self):
        comment = self.cleaned_data["comment"].strip()
        if len(comment) < 10:
            raise forms.ValidationError("Escreva ao menos 10 caracteres.")
        return comment
