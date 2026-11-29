from django.db import migrations, models

def populate_site_type(apps, schema_editor):
    Project = apps.get_model("ai_builder", "Project")
    Project.objects.filter(pages=[]).update(site_type="landing")
    Project.objects.exclude(pages=[]).update(site_type="multipage")

class Migration(migrations.Migration):
    dependencies = [("ai_builder", "0009_project_pages")]
    operations = [
        migrations.AddField(model_name="project", name="site_type", field=models.CharField(default="landing", max_length=16)),
        migrations.RunPython(populate_site_type, migrations.RunPython.noop),
    ]
