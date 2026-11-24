from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('configurarMetasApp', '0007_periodo_cerrado_por_periodo_delegacion_and_more'),
        ('ficha_desempeno', '0010_itemdesempeno_item_meta'),
    ]

    operations = [
        migrations.AddField(
            model_name='reconocimiento',
            name='valor',
            field=models.DecimalField(
                decimal_places=2, default=0, max_digits=5,
                help_text='Ej. -20 para reclamo o +10 para felicitación.',
                verbose_name='Valor (puntos porcentuales)',
            ),
        ),
        migrations.CreateModel(
            name='SemaforoAjuste',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('licencias', models.PositiveIntegerField(default=0, verbose_name='Licencias')),
                ('vacaciones', models.PositiveIntegerField(default=0, verbose_name='Vacaciones')),
                ('emergencias', models.PositiveIntegerField(default=0, verbose_name='Emergencias')),
                ('compensatorios', models.PositiveIntegerField(default=0, verbose_name='Compensatorios administrativos')),
                ('actualizado_en', models.DateTimeField(auto_now=True, verbose_name='Actualizado el')),
                ('funcionario', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='ajustes_semaforo',
                    to='ficha_desempeno.funcionario',
                    verbose_name='Funcionario',
                )),
                ('periodo', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='ajustes_semaforo',
                    to='configurarMetasApp.periodo',
                    verbose_name='Período',
                )),
            ],
            options={
                'verbose_name': 'Ajuste de semáforo',
                'verbose_name_plural': 'Ajustes de semáforo',
            },
        ),
        migrations.AddConstraint(
            model_name='semaforoajuste',
            constraint=models.UniqueConstraint(
                fields=('funcionario', 'periodo'), name='semaforo_ajuste_unico',
            ),
        ),
    ]
