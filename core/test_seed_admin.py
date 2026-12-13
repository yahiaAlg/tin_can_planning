import io
import os
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.test import TestCase

from catalog.models import SteelSheet


def seed(env, *args):
    with mock.patch.dict(os.environ, env):
        call_command("seed_initial_data", *args, stdout=io.StringIO())


class SeedAdmin(TestCase):
    ENV = {"DJANGO_SUPERUSER_USERNAME": "boss", "DJANGO_SUPERUSER_PASSWORD": "Str0ng-pass-phrase!"}

    def test_admin_is_created_once_and_a_redeploy_keeps_edits(self):
        seed(self.ENV, "--if-empty")
        user = User.objects.get(username="boss")
        self.assertTrue(user.is_superuser)
        self.assertEqual(user.profile.role, "admin")
        SteelSheet.objects.filter(code="01").update(coil_trim_mm=7)
        seed({**self.ENV, "DJANGO_SUPERUSER_PASSWORD": "Another-pass-phrase-9"}, "--if-empty")
        user.refresh_from_db()
        self.assertTrue(user.check_password("Str0ng-pass-phrase!"))
        self.assertEqual(SteelSheet.objects.get(code="01").coil_trim_mm, 7)

    def test_no_password_no_admin_and_weak_password_fails(self):
        seed({"DJANGO_SUPERUSER_PASSWORD": ""})
        self.assertFalse(User.objects.exists())
        with self.assertRaises(CommandError):
            seed({"DJANGO_SUPERUSER_PASSWORD": "123"}, "--if-empty")
