from django.db import migrations


def rename_default_root(apps, schema_editor):
    Page = apps.get_model('wagtailcore', 'Page')
    Page.objects.filter(depth=2, slug='home', title='Welcome to your new Wagtail site!').update(
        title='Новости', draft_title='Новости',
    )


class Migration(migrations.Migration):
    dependencies = [('news', '0001_initial')]
    operations = [migrations.RunPython(rename_default_root, migrations.RunPython.noop)]
