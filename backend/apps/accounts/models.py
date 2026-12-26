"""Normalized identity, RBAC, profile, address, and OAuth 2.0 models."""
from __future__ import annotations

import uuid
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models, transaction
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from apps.common.models import TimeStampedUUIDModel


class UserManager(BaseUserManager):
    """Custom manager for email-authenticated User model."""

    def create_user(
        self,
        email: str,
        password: str | None = None,
        **extra_fields,
    ) -> "User":
        if not email or not email.strip():
            raise ValueError("A valid email address is required.")
        normalized_email = self.normalize_email(email).strip().lower()
        role = extra_fields.get("role", User.Role.CUSTOMER)
        if role in {User.Role.STAFF, User.Role.ADMIN, User.Role.SUPER_ADMIN}:
            extra_fields.setdefault("is_staff", True)

        user = self.model(email=normalized_email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(
        self,
        email: str,
        password: str,
        **extra_fields,
    ) -> "User":
        extra_fields.setdefault("role", User.Role.SUPER_ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_email_verified", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self.create_user(email=email, password=password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Primary marketplace user supporting 4-tier RBAC."""

    class Role(models.TextChoices):
        SUPER_ADMIN = "SUPER_ADMIN", "Super Admin"
        ADMIN = "ADMIN", "Admin"
        STAFF = "STAFF", "Staff"
        CUSTOMER = "CUSTOMER", "Customer"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, db_index=True)
    first_name = models.CharField(max_length=80, blank=True)
    last_name = models.CharField(max_length=80, blank=True)
    phone_number = models.CharField(max_length=30, blank=True)

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.CUSTOMER,
        db_index=True,
    )
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_email_verified = models.BooleanField(default=False)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)

    date_joined = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    class Meta:
        db_table = "accounts_user"
        ordering = ["-date_joined"]
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                name="uniq_accounts_user_email_ci",
            ),
        ]
        indexes = [
            models.Index(fields=["role", "is_active"], name="idx_user_role_active"),
        ]

    def __str__(self) -> str:
        return f"{self.email} ({self.role})"

    @property
    def full_name(self) -> str:
        full = f"{self.first_name} {self.last_name}".strip()
        return full or self.email.split("@")[0]

    @property
    def is_admin_portal_user(self) -> bool:
        return self.is_active and (
            self.role in {self.Role.STAFF, self.Role.ADMIN, self.Role.SUPER_ADMIN}
            or self.is_superuser
        )

    def save(self, *args, **kwargs) -> None:
        if self.email:
            self.email = self.email.strip().lower()
        if self.is_superuser and self.role == self.Role.CUSTOMER:
            self.role = self.Role.SUPER_ADMIN
        if self.role in {self.Role.STAFF, self.Role.ADMIN, self.Role.SUPER_ADMIN}:
            self.is_staff = True
        elif not self.is_superuser:
            self.is_staff = False
        super().save(*args, **kwargs)


class UserProfile(TimeStampedUUIDModel):
    """Beauty personalization profile and customer preferences."""

    class SkinType(models.TextChoices):
        DRY = "DRY", "Dry"
        OILY = "OILY", "Oily"
        COMBINATION = "COMBINATION", "Combination"
        SENSITIVE = "SENSITIVE", "Sensitive"
        NORMAL = "NORMAL", "Normal"
        ACNE_PRONE = "ACNE_PRONE", "Acne-Prone"
        MATURE = "MATURE", "Mature"

    class HairType(models.TextChoices):
        STRAIGHT = "STRAIGHT", "Straight"
        WAVY = "WAVY", "Wavy"
        CURLY = "CURLY", "Curly"
        COILY = "COILY", "Coily"
        DAMAGED = "DAMAGED", "Damaged"
        COLOR_TREATED = "COLOR_TREATED", "Color-Treated"
        FINE = "FINE", "Fine"
        DRY_SCALP = "DRY_SCALP", "Dry Scalp"

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    avatar_url = models.URLField(max_length=500, blank=True)
    avatar_public_id = models.CharField(max_length=255, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)

    skin_type = models.CharField(
        max_length=24,
        choices=SkinType.choices,
        blank=True,
    )
    hair_type = models.CharField(
        max_length=24,
        choices=HairType.choices,
        blank=True,
    )
    skin_concerns = models.JSONField(default=list, blank=True)
    ingredient_allergies = models.JSONField(default=list, blank=True)
    preferred_currency = models.CharField(max_length=3, default="KRW")
    marketing_opt_in = models.BooleanField(default=False)

    class Meta:
        db_table = "accounts_user_profile"

    def __str__(self) -> str:
        return f"Profile<{self.user.email}>"


class Address(TimeStampedUUIDModel):
    """Customer saved shipping & billing addresses."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="addresses",
    )
    label = models.CharField(max_length=50, default="Home")
    recipient_name = models.CharField(max_length=120)
    phone_number = models.CharField(max_length=30)
    postal_code = models.CharField(max_length=20)
    country_code = models.CharField(max_length=2, default="KR")
    state_province = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100)
    street_address_1 = models.CharField(max_length=255)
    street_address_2 = models.CharField(max_length=255, blank=True)
    delivery_notes = models.CharField(max_length=300, blank=True)

    is_default_shipping = models.BooleanField(default=False)
    is_default_billing = models.BooleanField(default=False)

    class Meta:
        db_table = "accounts_address"
        ordering = ["-is_default_shipping", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(is_default_shipping=True),
                name="uniq_user_default_shipping_address",
            ),
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(is_default_billing=True),
                name="uniq_user_default_billing_address",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.label} - {self.recipient_name} ({self.city})"

    def save(self, *args, **kwargs) -> None:
        with transaction.atomic():
            if self.is_default_shipping:
                Address.objects.filter(
                    user_id=self.user_id, is_default_shipping=True
                ).exclude(pk=self.pk).update(is_default_shipping=False)
            if self.is_default_billing:
                Address.objects.filter(
                    user_id=self.user_id, is_default_billing=True
                ).exclude(pk=self.pk).update(is_default_billing=False)
            super().save(*args, **kwargs)


class SocialAccount(TimeStampedUUIDModel):
    """Linked OAuth 2.0 identity (Google / Kakao)."""

    class Provider(models.TextChoices):
        GOOGLE = "GOOGLE", "Google"
        KAKAO = "KAKAO", "Kakao"

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="social_accounts",
    )
    provider = models.CharField(max_length=20, choices=Provider.choices)
    provider_uid = models.CharField(max_length=191)
    provider_email = models.EmailField(blank=True)
    raw_metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "accounts_social_account"
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "provider_uid"],
                name="uniq_social_provider_uid",
            ),
            models.UniqueConstraint(
                fields=["user", "provider"],
                name="uniq_user_social_provider",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider}:{self.provider_uid} -> {self.user.email}"


class EmailVerificationToken(TimeStampedUUIDModel):
    """SHA-256 hashed single-use email verification token."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="verification_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accounts_email_verification_token"
        ordering = ["-created_at"]

    @property
    def is_valid(self) -> bool:
        return self.used_at is None and self.expires_at > timezone.now()
