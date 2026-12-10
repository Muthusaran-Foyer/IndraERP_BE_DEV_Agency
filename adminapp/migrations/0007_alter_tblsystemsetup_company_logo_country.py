from django.db import migrations, models

def alter_system_setup_column_types(apps, schema_editor):
    connection = schema_editor.connection
    with connection.cursor() as cursor:
        if connection.vendor == 'postgresql':
            cursor.execute("""
                ALTER TABLE "Tbl_SystemSetUp" 
                ALTER COLUMN "COMPANY_LOGO" TYPE varchar(500) USING "COMPANY_LOGO"::varchar;
            """)
            cursor.execute("""
                ALTER TABLE "Tbl_SystemSetUp" 
                ALTER COLUMN "COMPANY_COUNTRY" TYPE varchar(500) USING "COMPANY_COUNTRY"::varchar;
            """)

class Migration(migrations.Migration):

    dependencies = [
        ('adminapp', '0006_alter_tblmasterrole_deleted_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='tblsystemsetup',
            name='company_logo',
            field=models.CharField(blank=True, db_column='COMPANY_LOGO', max_length=500, null=True),
        ),
        migrations.AlterField(
            model_name='tblsystemsetup',
            name='company_country',
            field=models.CharField(blank=True, db_column='COMPANY_COUNTRY', max_length=150, null=True),
        ),
        migrations.RunPython(alter_system_setup_column_types, reverse_code=migrations.RunPython.noop),
    ]
