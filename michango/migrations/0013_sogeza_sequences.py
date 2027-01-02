"""
Sogeza sequences za Postgres za michango (Jan 2 2027).

Worker ya zamani iliandika `wa_hali` kwa `id=1` moja kwa moja (`INSERT ... VALUES (1, ...)`),
na `WhatsAppHali.pata()` ilifanya `get_or_create(pk=1)`. Postgres haisogezi sequence id
ikiandikwa hivyo, kwa hiyo tukio jipya la mteja lilipojaribu kupata mstari wake wa
`wa_hali` Postgres ilitoa id=1 tena: "duplicate key ... wa_hali_pkey" na dashibodi ikarudisha 500.
Migration hii inaweka kila sequence ya app hii kwenye MAX(id). Kwenye SQLite haifanyi kitu.
"""
from django.db import migrations


def sogeza(apps, schema_editor):
    from michango.models import sogeza_sequences

    sogeza_sequences(schema_editor.connection, list(apps.get_app_config("michango").get_models()))


class Migration(migrations.Migration):
    dependencies = [("michango", "0012_data_wateja_wengi")]
    operations = [migrations.RunPython(sogeza, migrations.RunPython.noop)]
