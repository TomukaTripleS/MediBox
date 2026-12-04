import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('kits', '0001_initial'),
        ('medicines', '0002_package_usage'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Notification',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kind', models.CharField(choices=[('expiring', 'Термін придатності спливає'), ('expired', 'Термін придатності минув')], max_length=10)),
                ('event_key', models.CharField(max_length=50)),
                ('message', models.TextField()),
                ('is_read', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('kit', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='notifications', to='kits.kit')),
                ('medicine', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='notifications', to='medicines.medicine')),
                ('package', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='notifications', to='medicines.package')),
                ('recipient', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='notifications', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-created_at', '-id'],
                'constraints': [models.UniqueConstraint(fields=('recipient', 'package', 'kind', 'event_key'), name='unique_package_notification')],
            },
        ),
    ]
