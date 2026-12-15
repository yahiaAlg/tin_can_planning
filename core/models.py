from django.utils.translation import gettext_lazy
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.utils import timezone

from .common import Currency, dec


class CompanyInformation(models.Model):
    """Single-row table holding the institute's identity and fiscal data
    (header of the printed *Mise au Mille*, exports, reports)."""

    # Identity
    name = models.CharField("raison sociale", max_length=200, default="K-PLAST")
    legal_form = models.CharField("forme juridique", max_length=50, blank=True)
    activity = models.CharField(gettext_lazy("activité"), max_length=200, blank=True)
    department_name = models.CharField(
        "service", max_length=100, default=gettext_lazy("Bureau des Méthodes"),
        help_text="Shown in the header of the Mise au Mille.",
    )
    logo = models.ImageField(upload_to="company/", blank=True)

    # Address and contact
    address = models.CharField("adresse", max_length=255, blank=True)
    postal_code = models.CharField("code postal", max_length=10, blank=True)
    city = models.CharField("ville", max_length=100, blank=True)
    state_region = models.CharField(gettext_lazy("wilaya / région"), max_length=100, blank=True)
    country = models.CharField("pays", max_length=100, default=gettext_lazy("Algérie"))
    phone = models.CharField(gettext_lazy("téléphone"), max_length=30, blank=True)
    fax = models.CharField("fax", max_length=30, blank=True)
    email = models.EmailField(blank=True)
    website = models.URLField(blank=True)

    # Fiscal and legal identifiers
    nif = models.CharField("NIF", max_length=30, blank=True,
                           help_text=gettext_lazy("Numéro d'identification fiscale"))
    nis = models.CharField("NIS", max_length=30, blank=True,
                           help_text=gettext_lazy("Numéro d'identification statistique"))
    rc_number = models.CharField("N° RC", max_length=30, blank=True,
                                 help_text=gettext_lazy("Registre du commerce"))
    article_imposition = models.CharField(gettext_lazy("article d'imposition"), max_length=30, blank=True)
    tva_number = models.CharField("N° TVA", max_length=30, blank=True)
    tva_rate = models.DecimalField(
        "taux de TVA (%)", max_digits=5, decimal_places=2, default=Decimal("19.00"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
    )
    share_capital = dec(verbose_name=gettext_lazy("capital social"), null=True, blank=True)
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.DZD)

    # Banking
    bank_name = models.CharField("banque", max_length=100, blank=True)
    bank_account = models.CharField("RIB / IBAN", max_length=40, blank=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "company information"
        verbose_name_plural = "company information"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.pk = 1  # singleton
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise models.ProtectedError("The company record cannot be deleted.", {self})

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class SystemSetting(models.Model):
    """Key/value settings, e.g. steel_density_kg_m3, default_scrap_tolerance_pct,
    approval_threshold_pct, default_rounding_mode, strap_m_per_pallet, film_g_per_pallet."""

    key = models.CharField(max_length=100, unique=True)
    value = models.CharField(max_length=255)
    description = models.CharField(max_length=255, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["key"]

    def __str__(self):
        return f"{self.key} = {self.value}"

    @classmethod
    def get_decimal(cls, key, default=None):
        """Return the setting as Decimal, or `default` when missing/invalid."""
        try:
            return Decimal(cls.objects.values_list("value", flat=True).get(key=key))
        except (cls.DoesNotExist, ArithmeticError, ValueError):
            return default

    @classmethod
    def get_str(cls, key, default=None):
        return cls.objects.values_list("value", flat=True).filter(key=key).first() or default


class DocumentSequence(models.Model):
    """Sequential counter per prefix and year -> `{PREFIX}-{YYYY}-{NNNN}` (Req. §10.3)."""

    prefix = models.CharField(max_length=10)
    year = models.PositiveSmallIntegerField()
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["prefix", "year"], name="documentsequence_prefix_year_uniq"),
        ]

    def __str__(self):
        return f"{self.prefix}-{self.year}: {self.last_number}"

    @classmethod
    def next_reference(cls, prefix, year=None):
        year = year or timezone.localdate().year
        with transaction.atomic():
            seq, _ = cls.objects.select_for_update().get_or_create(prefix=prefix, year=year)
            seq.last_number += 1
            seq.save(update_fields=["last_number"])
        return f"{prefix}-{year}-{seq.last_number:04d}"


class ImmutableQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Audit log rows are immutable.")

    def bulk_update(self, *args, **kwargs):
        raise ValidationError("Audit log rows are immutable.")

    def delete(self):
        raise ValidationError("Audit log rows cannot be deleted.")


class AuditLog(models.Model):
    """Immutable log of every state-changing action (FS §18.4.3, Req. §13.5)."""

    class Action(models.TextChoices):
        CREATE = "create", "Create"
        UPDATE = "update", "Update"
        CALCULATE = "calculate", "Calculate"
        APPROVE = "approve", "Approve"
        ISSUE = "issue", "Issue"
        CANCEL = "cancel", "Cancel"
        EXPORT = "export", "Export"
        LOGIN = "login", "Login"
        FAILED_LOGIN = "failed_login", "Failed login"

    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.SET_NULL, related_name="audit_entries")
    action_type = models.CharField(max_length=20, choices=Action.choices)
    module = models.CharField(max_length=50)
    entity_type = models.CharField(max_length=100, blank=True)
    entity_id = models.CharField(max_length=50, blank=True)
    entity_reference = models.CharField(max_length=100, blank=True)
    detail_json = models.JSONField(default=dict, blank=True, help_text="before / after values")

    objects = ImmutableQuerySet.as_manager()

    class Meta:
        ordering = ["-timestamp", "-id"]
        indexes = [models.Index(fields=["entity_type", "entity_id"])]

    def __str__(self):
        return f"{self.timestamp:%Y-%m-%d %H:%M} {self.action_type} {self.entity_type} {self.entity_reference}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Audit log rows are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Audit log rows cannot be deleted.")
