import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('kits', '0001_initial'),
        ('medicines', '0003_medicine_min_quantity'),
        ('notifications', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name='notification',
            name='kind',
            field=models.CharField(choices=[('expiring', 'Термін придатності спливає'), ('expired', 'Термін придатності минув'), ('low_stock', 'Малий залишок')], max_length=10),
        ),
        migrations.AlterField(
            model_name='notification',
            name='package',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='notifications', to='medicines.package'),
        ),
        migrations.AddConstraint(
            model_name='notification',
            constraint=models.UniqueConstraint(condition=models.Q(('package__isnull', True)), fields=('recipient', 'medicine', 'kind', 'event_key'), name='unique_medicine_notification'),
        ),
    ]
