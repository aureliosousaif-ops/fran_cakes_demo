"""Formulário de checkout (validação no backend)."""

from datetime import date

from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from apps.core.validators import validate_future_date, validate_phone

from .models import Order, ShippingConfig


class CheckoutForm(forms.Form):
    customer_name = forms.CharField(label=_("Nome completo"), max_length=150)
    email = forms.EmailField(label=_("E-mail"))
    phone = forms.CharField(label=_("Telefone/WhatsApp"), max_length=20)

    delivery_mode = forms.ChoiceField(label=_("Receber"), choices=Order.DELIVERY_CHOICES)
    cep = forms.CharField(label=_("CEP"), max_length=9, required=False)
    address = forms.CharField(label=_("Endereço"), max_length=220, required=False)
    complement = forms.CharField(label=_("Complemento"), max_length=120, required=False)
    city = forms.CharField(label=_("Cidade"), max_length=100, required=False)
    state = forms.CharField(label=_("Estado"), max_length=2, required=False)

    desired_date = forms.DateField(label=_("Data desejada"), required=False, input_formats=["%Y-%m-%d"])
    desired_time = forms.CharField(label=_("Horário desejado"), max_length=30, required=False)
    payment_method = forms.ChoiceField(label=_("Forma de pagamento"), choices=Order.PAYMENT_CHOICES)
    notes = forms.CharField(label=_("Observações"), widget=forms.Textarea, required=False)
    accept_lgpd = forms.BooleanField(label=_("Li e aceito a política de privacidade"))

    def __init__(self, *args, cart=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.cart = cart
        for field in self.fields.values():
            field.widget.attrs.setdefault(
                "class",
                "w-full rounded-xl border border-brand-line bg-brand-cream px-4 py-3 text-sm "
                "text-brand-cocoa focus:border-brand-rose focus:outline-none",
            )
        self.fields["notes"].widget.attrs["rows"] = 3

    def clean_phone(self):
        return validate_phone(self.cleaned_data["phone"])

    def clean_delivery_mode(self):
        mode = self.cleaned_data["delivery_mode"]
        if mode == "delivery" and not ShippingConfig.get_solo().delivery_enabled:
            raise ValidationError(_("A entrega não está disponível no momento."))
        return mode

    def clean(self):
        cleaned = super().clean()
        from apps.production.services import validate_capacity_for_date

        desired_date = cleaned.get("desired_date")
        if desired_date:
            try:
                validate_capacity_for_date(desired_date)
            except ValidationError as exc:
                self.add_error("desired_date", exc)
        mode = cleaned.get("delivery_mode")

        if mode == "delivery":
            cep_digits = "".join(ch for ch in cleaned.get("cep", "") if ch.isdigit())
            if len(cep_digits) != 8:
                self.add_error("cep", _("Informe um CEP válido com 8 dígitos."))
            for field in ("address", "city"):
                if not cleaned.get(field):
                    self.add_error(field, _("Campo obrigatório para entrega."))
            if not cleaned.get("state"):
                self.add_error("state", _("Informe o estado."))

        desired_date = cleaned.get("desired_date")
        if desired_date:
            try:
                validate_future_date(desired_date)
            except ValidationError as exc:
                self.add_error("desired_date", exc)

        if self.cart and any(i.get("requires_quote") for i in self.cart):
            cleaned["payment_method"] = Order.PAYMENT_QUOTE

        return cleaned
