from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("ai_builder", "0008_block_edit_scope")]
    operations = [migrations.AddField(model_name="project", name="pages", field=models.JSONField(default=list, blank=True))]
