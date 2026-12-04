from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('medicines', '0002_package_usage'),
    ]

    operations = [
        migrations.AddField(
            model_name='medicine',
            name='min_quantity',
            field=models.PositiveIntegerField(default=0),
        ),
    ]
