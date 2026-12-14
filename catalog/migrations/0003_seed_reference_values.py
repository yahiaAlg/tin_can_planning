from django.db import migrations


def seed(apps, schema_editor):
    from catalog.reference_defaults import seed as seed_rows
    seed_rows(apps.get_model("catalog", "ReferenceValue"))


class Migration(migrations.Migration):
    dependencies = [("catalog", "0002_reference_values")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
