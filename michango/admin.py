from django.contrib import admin

from .models import Harusi, Kifurushi, Malipo, Mchango, Mgeni, Mwanakamati, Ujumbe, WhatsAppHali


@admin.register(Kifurushi)
class KifurushiAdmin(admin.ModelAdmin):
    list_display = ["jina", "bei", "wageni_max", "siku", "whatsapp", "vikumbusho", "ipo_hai", "mpangilio"]
    list_editable = ["bei", "wageni_max", "siku", "ipo_hai", "mpangilio"]


class MwanakamatiInline(admin.TabularInline):
    model = Mwanakamati
    extra = 0
    autocomplete_fields = ["mtumiaji"]


@admin.register(Malipo)
class MalipoAdmin(admin.ModelAdmin):
    list_display = ["kumbukumbu", "harusi", "kifurushi", "kiasi", "hali", "imetekelezwa", "created"]
    list_filter = ["hali", "imetekelezwa", "kifurushi"]
    search_fields = ["kumbukumbu", "order_tracking_id", "harusi__jina"]
    readonly_fields = [f.name for f in Malipo._meta.fields]


@admin.register(WhatsAppHali)
class WhatsAppHaliAdmin(admin.ModelAdmin):
    list_display = ["id", "harusi", "namba", "hali", "inahitajika", "imesitishwa", "imesimamishwa_mpaka", "mapigo"]
    list_filter = ["hali", "inahitajika"]
    readonly_fields = ["qr", "mapigo", "kikomo_cha_whatsapp", "updated"]


@admin.register(Harusi)
class HarusiAdmin(admin.ModelAdmin):
    list_display = ["jina", "aina", "mmiliki", "kifurushi", "hali", "inaisha_tarehe", "tarehe_mwisho"]
    list_filter = ["hali", "aina", "kifurushi"]
    search_fields = ["jina", "mwenye_harusi", "mmiliki__username"]
    inlines = [MwanakamatiInline]
    fieldsets = [
        (None, {"fields": ["jina", "aina", "mwenye_harusi", "familia", "tarehe_mwisho", "maelekezo_malipo"]}),
        ("Mteja na kifurushi", {"fields": ["mmiliki", "kifurushi", "hali", "inaisha_tarehe"]}),
        ("Kadi", {"fields": ["kadi_template", "jina_x", "jina_y", "jina_ukubwa", "jina_upana_max", "jina_rangi", "jina_fonti"]}),
        ("Ujumbe wa WhatsApp", {"fields": ["vikumbusho_vimewashwa", "vikumbusho_kwa_siku", "shukrani_zimewashwa"]}),
    ]


class MchangoInline(admin.TabularInline):
    model = Mchango
    extra = 0
    fields = ["kiasi", "tarehe", "njia", "kumbukumbu", "maelezo"]


@admin.register(Mgeni)
class MgeniAdmin(admin.ModelAdmin):
    list_display = ["jina", "simu", "ahadi", "kadi_imetumwa", "amejitoa"]
    list_filter = ["harusi", "amejitoa", ("kadi_imetumwa", admin.EmptyFieldListFilter)]
    search_fields = ["jina", "simu"]
    inlines = [MchangoInline]


@admin.register(Mchango)
class MchangoAdmin(admin.ModelAdmin):
    list_display = ["mgeni", "kiasi", "tarehe", "njia", "kumbukumbu"]
    list_filter = ["njia", "tarehe"]
    search_fields = ["mgeni__jina", "kumbukumbu"]
    autocomplete_fields = ["mgeni"]


@admin.register(Ujumbe)
class UjumbeAdmin(admin.ModelAdmin):
    list_display = ["mgeni", "aina", "hali", "created", "kosa"]
    list_filter = ["aina", "hali"]
    search_fields = ["mgeni__jina", "wa_id"]
    readonly_fields = [f.name for f in Ujumbe._meta.fields]
