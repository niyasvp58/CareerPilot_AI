from django.conf import settings
from django.db import migrations


def set_site_domain(apps, schema_editor):
    """
    Sets the Sites-framework row (read by get_current_site(), which builds
    the domain in password-reset emails) to the real deployed host, via
    settings.SITE_DOMAIN. Runs once, when first applied to a given
    database - not re-applied on later migrate runs - so this is what fixes
    both the existing production database (which has already applied every
    earlier migration but not this one) and any future freshly-created
    database (which runs the full history, including this one).
    """
    Site = apps.get_model("sites", "Site")
    Site.objects.update_or_create(
        pk=settings.SITE_ID,
        defaults={"domain": settings.SITE_DOMAIN, "name": "CareerPilot AI"},
    )


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_emailotp"),
        ("sites", "0001_initial"),
    ]

    operations = [
        # Reversing is a no-op rather than restoring "example.com": this
        # migration's own forward operation never recorded what the Site
        # row's domain was before it ran (and production's prior value was
        # never directly verified), so guessing a specific rollback value
        # risks overwriting real data with a wrong assumption. Reversing
        # simply leaves the configured domain in place.
        migrations.RunPython(set_site_domain, migrations.RunPython.noop),
    ]
