from django.db import migrations, models


def copy_listing_to_listings(apps, schema_editor):
    """Keep which item each existing purchase request was about."""
    Message = apps.get_model('chat', 'Message')
    for message in Message.objects.exclude(listing=None):
        message.listings.add(message.listing_id)


def copy_listings_to_listing(apps, schema_editor):
    Message = apps.get_model('chat', 'Message')
    for message in Message.objects.all():
        first = message.listings.first()
        if first:
            message.listing = first
            message.save(update_fields=['listing'])


class Migration(migrations.Migration):

    dependencies = [
        ('chat', '0001_initial'),
        ('listings', '0003_listing_available_again_at'),
    ]

    operations = [
        migrations.AddField(
            model_name='message',
            name='listings',
            field=models.ManyToManyField(blank=True, related_name='+', to='listings.listing'),
        ),
        migrations.RunPython(copy_listing_to_listings, copy_listings_to_listing),
        migrations.RemoveField(
            model_name='message',
            name='listing',
        ),
    ]
