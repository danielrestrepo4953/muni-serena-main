import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('agenda_colectiva', '0019_compromiso_vecino_padron'),
        ('atencion_social', '0013_atencioncaso_evidencias'),
    ]

    operations = [
        migrations.AddField(
            model_name='compromiso',
            name='etapa_social',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name='compromisos', to='atencion_social.atencioncaso',
            ),
        ),
    ]
