import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def backfill_history(apps, schema_editor):
    """Give every existing claim a starting history so old claims track too."""
    Claim = apps.get_model("claims", "Claim")
    Log = apps.get_model("claims", "ClaimStatusLog")
    for claim in Claim.objects.all():
        first = Log.objects.create(
            claim=claim, status="PENDING", note="Claim submitted.")
        Log.objects.filter(pk=first.pk).update(created_at=claim.created_at)
        if claim.status != "PENDING":
            latest = Log.objects.create(
                claim=claim, status=claim.status, changed_by=claim.reviewed_by,
                note=claim.remarks[:500])
            if claim.reviewed_at:
                Log.objects.filter(pk=latest.pk).update(
                    created_at=claim.reviewed_at)


class Migration(migrations.Migration):

    dependencies = [
        ("claims", "0004_claim_review_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ClaimStatusLog",
            fields=[
                ("id", models.BigAutoField(
                    auto_created=True, primary_key=True, serialize=False,
                    verbose_name="ID")),
                ("status", models.CharField(
                    choices=[("PENDING", "Pending review"),
                             ("VERIFIED", "Verified"),
                             ("COMPLETED", "Completed"),
                             ("REJECTED", "Rejected")],
                    max_length=10)),
                ("note", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("changed_by", models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="claim_status_changes",
                    to=settings.AUTH_USER_MODEL)),
                ("claim", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="history", to="claims.claim")),
            ],
            options={
                "verbose_name_plural": "claim status history",
                "ordering": ["created_at", "id"],
            },
        ),
        migrations.RunPython(backfill_history, migrations.RunPython.noop),
    ]