from django.db import migrations


def asignar_items_existentes(apps, schema_editor):
	ItemDesempeno = apps.get_model('ficha_desempeno', 'ItemDesempeno')
	ProgramacionPeriodo = apps.get_model('gestorPeriodosApp', 'ProgramacionPeriodo')
	db_alias = schema_editor.connection.alias

	for programacion in ProgramacionPeriodo.objects.using(db_alias).all().iterator():
		ItemDesempeno.objects.using(db_alias).filter(
			item_meta__periodo_id=programacion.periodo_id,
			funcionario__delegacion_id=programacion.delegacion_id,
			programacion__isnull=True,
		).update(programacion_id=programacion.pk)


class Migration(migrations.Migration):
	dependencies = [
		('ficha_desempeno', '0018_itemdesempeno_programacion'),
		('gestorPeriodosApp', '0002_seed_existing_periodos'),
	]

	operations = [
		migrations.RunPython(asignar_items_existentes, migrations.RunPython.noop),
	]