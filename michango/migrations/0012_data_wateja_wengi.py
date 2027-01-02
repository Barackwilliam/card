"""Data ya wateja wengi.

- Vifurushi vya mwanzo (bei ni mapendekezo; msimamizi anazibadilisha kwenye admin).
- Matukio ya zamani yanawekwa "imelipwa" (hayana mmiliki, kwa hiyo hayana vikomo).
- Session ya WhatsApp ya zamani (mstari id=1) inaunganishwa na tukio pekee lililopo,
  na funguo zake za wa_auth zinapewa kiambishi "s1:" ili session nyingi zikae pamoja.
"""
from django.db import migrations

VIFURUSHI = [
    # kodi, jina, maelezo, bei, wageni_max, siku, whatsapp, vikumbusho, mpangilio
    ("kadi", "Kadi", "Kadi za wageni wote na kutuma kwa WhatsApp", 20000, 500, 90, True, False, 1),
    ("michango", "Michango", "Kadi, ahadi, malipo, vikumbusho na ripoti ya kamati", 60000, 500, 90, True, True, 2),
    ("kamati_plus", "Kamati Plus", "Michango kwa wageni wengi zaidi na muda mrefu zaidi", 150000, 1500, 120, True, True, 3),
]


def mbele(apps, schema_editor):
    Kifurushi = apps.get_model("michango", "Kifurushi")
    Harusi = apps.get_model("michango", "Harusi")
    WhatsAppHali = apps.get_model("michango", "WhatsAppHali")
    WhatsAppAuth = apps.get_model("michango", "WhatsAppAuth")

    for kodi, jina, maelezo, bei, wageni, siku, wa, vik, mp in VIFURUSHI:
        Kifurushi.objects.get_or_create(
            kodi=kodi,
            defaults=dict(jina=jina, maelezo=maelezo, bei=bei, wageni_max=wageni, siku=siku, whatsapp=wa,
                          vikumbusho=vik, mpangilio=mp),
        )

    Harusi.objects.filter(mmiliki__isnull=True).update(hali="imelipwa")

    zamani = WhatsAppHali.objects.filter(pk=1, harusi__isnull=True).first()
    if zamani:
        matukio = list(Harusi.objects.order_by("-created")[:2])
        if len(matukio) == 1:
            zamani.harusi = matukio[0]
        # Session iliyokuwa hewani iendelee kuwashwa na worker
        zamani.inahitajika = WhatsAppAuth.objects.filter(jina="creds").exists() or zamani.hali == "imeunganishwa"
        zamani.save(update_fields=["harusi", "inahitajika"])
    for a in WhatsAppAuth.objects.exclude(jina__regex=r"^s[0-9]+:"):
        WhatsAppAuth.objects.create(jina=f"s1:{a.jina}", data=a.data)
        a.delete()


def nyuma(apps, schema_editor):
    WhatsAppAuth = apps.get_model("michango", "WhatsAppAuth")
    for a in WhatsAppAuth.objects.filter(jina__startswith="s1:"):
        WhatsAppAuth.objects.create(jina=a.jina[3:], data=a.data)
        a.delete()


class Migration(migrations.Migration):
    dependencies = [("michango", "0011_wateja_wengi")]
    operations = [migrations.RunPython(mbele, nyuma)]
