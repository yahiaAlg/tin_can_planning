from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import UserProfile


@receiver(post_save, sender=settings.AUTH_USER_MODEL, dispatch_uid="accounts_create_profile")
def create_profile(sender, instance, created, raw=False, **kwargs):
    """Every new User gets a profile: superusers are administrators, others viewers."""
    if created and not raw:
        UserProfile.objects.get_or_create(
            user=instance,
            defaults={"role": UserProfile.Role.ADMIN if instance.is_superuser else UserProfile.Role.VIEWER},
        )
