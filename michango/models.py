import re

from django.conf import settings
from django.db import connection, models
from django.db.models import OuterRef, Q, Subquery, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone


def safisha_simu(simu: str) -> str:
    """Badilisha namba kuwa muundo wa kimataifa bila '+', mfano 0754123456 -> 255754123456."""
    if not simu:
        return ""
    s = simu.strip()
    plus = s.startswith("+") or s.startswith("00")
    digits = re.sub(r"\D", "", s)
    if s.startswith("00"):
        digits = digits[2:]
    if not plus:
        if digits.startswith("0") and len(digits) == 10:  # 07xx / 06xx ya Tanzania
            digits = "255" + digits[1:]
        elif len(digits) == 9 and digits[0] in "67":  # 754123456
            digits = "255" + digits
    return digits


class Kifurushi(models.Model):
    """Kifurushi kinachouzwa kwa tukio (bei na vikomo vinawekwa na msimamizi kwenye admin)."""

    kodi = models.SlugField("Kodi", max_length=30, unique=True)
    jina = models.CharField(max_length=60)
    maelezo = models.CharField(max_length=300, blank=True)
    bei = models.PositiveIntegerField("Bei (TSh)")
    wageni_max = models.PositiveIntegerField("Wageni wa juu", default=500)
    siku = models.PositiveSmallIntegerField("Siku za kufanya kazi", default=90)
    whatsapp = models.BooleanField("Kutuma kadi kwa WhatsApp", default=True)
    vikumbusho = models.BooleanField("Vikumbusho na shukrani", default=True)
    ipo_hai = models.BooleanField("Inauzwa", default=True)
    mpangilio = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "Kifurushi"
        verbose_name_plural = "Vifurushi"
        ordering = ["mpangilio", "bei"]

    def __str__(self):
        return f"{self.jina} (TSh {self.bei:,})"


class HarusiQuerySet(models.QuerySet):
    def za(self, user):
        """Matukio ambayo mtumiaji huyu anaruhusiwa kuyaona (msimamizi anaona yote)."""
        if not user.is_authenticated:
            return self.none()
        if user.is_staff:
            return self
        return self.filter(kamati__mtumiaji=user).distinct()


class Harusi(models.Model):
    """Tukio moja (harusi, send-off, msiba, ...). Jina la model linabaki "Harusi" kwa sababu za historia."""

    AINA = [
        ("harusi", "Harusi"),
        ("sendoff", "Send-off"),
        ("kitchen_party", "Kitchen party"),
        ("mahafali", "Mahafali"),
        ("harambee", "Harambee"),
        ("msiba", "Msiba"),
        ("nyingine", "Shughuli nyingine"),
    ]
    HALI = [("rasimu", "Rasimu (haijalipiwa)"), ("imelipwa", "Imelipiwa"), ("imeisha", "Muda umeisha")]
    # Tukio la rasimu (halijalipiwa) linaruhusiwa wageni wachache ili kamati ijaribu mfumo
    RASIMU_WAGENI_MAX = 10

    # (faili, jina linaloonyeshwa, CSS ya onyesho kwenye browser)
    FONTI_ZOTE = [
        ("PlayfairDisplay-BoldItalic.ttf", "Playfair", "italic 700 {px}px 'Playfair Display'"),
        ("DancingScript-Bold.ttf", "Dancing Script", "700 {px}px 'Dancing Script'"),
        ("Cinzel-Bold.ttf", "Cinzel", "700 {px}px 'Cinzel'"),
        ("Poppins-SemiBold.ttf", "Poppins", "600 {px}px 'Poppins'"),
        ("Montserrat-Bold.ttf", "Montserrat", "700 {px}px 'Montserrat'"),
        ("Allura-Regular.ttf", "Allura", "400 {px}px 'Allura'"),
        ("GreatVibes-Regular.ttf", "Great Vibes", "400 {px}px 'Great Vibes'"),
    ]
    FONTI = [(f, jina) for f, jina, _ in FONTI_ZOTE]

    jina = models.CharField("Jina la shughuli", max_length=200, help_text="Mfano: Harusi ya Richard Ngelula")
    mwenye_harusi = models.CharField("Bwana/Bibi harusi", max_length=120, help_text="Mfano: Richard Ngelula")
    familia = models.CharField(max_length=200, blank=True, help_text="Mfano: Familia ya Bw. & Bi. Michael Mchome")
    tarehe_mwisho = models.DateField("Mwisho wa kuchangia")
    maelekezo_malipo = models.CharField(
        "Maelekezo ya malipo",
        max_length=500,
        help_text="Yanaingia kwenye ujumbe. Mfano: M-Pesa 0754 000 000 (Michael Mchome)",
    )

    kadi_template = models.ImageField("Picha ya kadi (bila jina)", upload_to="templates/")
    jina_x = models.FloatField("Jina: nafasi ya mlalo (0-1)", default=0.499)
    jina_y = models.FloatField("Jina: mstari wa chini wa herufi (0-1)", default=0.4538)
    jina_ukubwa = models.PositiveSmallIntegerField("Jina: ukubwa (kwa upana wa 1024px)", default=40)
    jina_upana_max = models.FloatField("Jina: upana mkubwa zaidi (0-1)", default=0.72)
    jina_rangi = models.CharField("Jina: rangi", max_length=7, default="#0d1b4d")
    jina_fonti = models.CharField("Jina: aina ya herufi", max_length=60, choices=FONTI, default="PlayfairDisplay-BoldItalic.ttf")

    vikumbusho_vimewashwa = models.BooleanField("Tuma vikumbusho", default=True)
    vikumbusho_kwa_siku = models.PositiveSmallIntegerField(
        "Vikumbusho kwa siku",
        default=1,
        help_text="Mgeni mmoja hapokei zaidi ya idadi hii kwa siku. Kwa Baileys, 1 ni salama zaidi kuliko 2.",
    )
    vikumbusho_jumla_max = models.PositiveSmallIntegerField(
        "Vikumbusho vya juu kwa mgeni (jumla)",
        default=4,
        help_text="Baada ya hapo mgeni hatumiwi vikumbusho tena. Kurudia ujumbe mara nyingi huongeza ripoti za spam.",
    )
    shukrani_zimewashwa = models.BooleanField("Tuma shukrani mchango ukipokelewa", default=True)

    # Maandishi ya ujumbe yaliyoandikwa na mtumiaji (Baileys). Yakiwa wazi, mfumo
    # unatumia maandishi yake ya kawaida. Matoleo kadhaa yanatenganishwa na mstari "---".
    ujumbe_kadi = models.TextField("Ujumbe wa kadi", blank=True, default="")
    ujumbe_kikumbusho = models.TextField("Kikumbusho (hawajachangia)", blank=True, default="")
    ujumbe_salio = models.TextField("Kikumbusho (wenye salio la ahadi)", blank=True, default="")
    ujumbe_shukrani = models.TextField("Ujumbe wa shukrani", blank=True, default="")

    # Wateja wengi: mmiliki, kifurushi na hali ya malipo.
    # Tukio lisilo na mmiliki (limeanzishwa na msimamizi au mfumo wa zamani) halina vikomo.
    aina = models.CharField(max_length=20, choices=AINA, default="harusi", db_default="harusi")
    mmiliki = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="matukio_yake"
    )
    kifurushi = models.ForeignKey(Kifurushi, null=True, blank=True, on_delete=models.PROTECT)
    hali = models.CharField(max_length=12, choices=HALI, default="rasimu", db_default="rasimu")
    inaisha_tarehe = models.DateField("Inafanya kazi mpaka", null=True, blank=True)

    created = models.DateTimeField(auto_now_add=True)

    objects = HarusiQuerySet.as_manager()

    class Meta:
        verbose_name = "Tukio"
        verbose_name_plural = "Matukio"

    def __str__(self):
        return self.jina

    @classmethod
    def ya_sasa(cls):
        return cls.objects.order_by("-created").first()

    # ---------- Vikomo vya kifurushi ----------
    @property
    def bila_vikomo(self) -> bool:
        return self.mmiliki_id is None

    @property
    def iko_hai(self) -> bool:
        """Limelipiwa na muda wake haujaisha."""
        if self.bila_vikomo:
            return True
        if self.hali != "imelipwa":
            return False
        return self.inaisha_tarehe is None or self.inaisha_tarehe >= timezone.localdate()

    @property
    def wageni_max(self) -> int | None:
        if self.bila_vikomo:
            return None
        if self.iko_hai and self.kifurushi_id:
            return self.kifurushi.wageni_max
        return self.RASIMU_WAGENI_MAX

    def kwa_nini_hawezi_kutuma(self, vikumbusho=False) -> str | None:
        if self.bila_vikomo:
            return None
        if not self.iko_hai:
            if self.hali == "rasimu":
                return "Tukio hili bado halijalipiwa. Lipa kifurushi ili kutuma kwa WhatsApp."
            return "Muda wa kifurushi cha tukio hili umeisha."
        if self.kifurushi_id and not self.kifurushi.whatsapp:
            return "Kifurushi chako hakina kutuma kwa WhatsApp."
        if vikumbusho and self.kifurushi_id and not self.kifurushi.vikumbusho:
            return "Kifurushi chako hakina vikumbusho. Badilisha kifurushi ili kuvitumia."
        return None

    def nafasi_ya(self, user) -> str | None:
        """Nafasi ya mtumiaji kwenye kamati ('mwenyekiti', 'mweka_hazina', 'mtazamaji') au None."""
        if user.is_staff:
            return "mwenyekiti"
        m = self.kamati.filter(mtumiaji=user).first()
        return m.nafasi if m else None


class Mwanakamati(models.Model):
    NAFASI = [("mwenyekiti", "Mwenyekiti"), ("mweka_hazina", "Mweka hazina"), ("mtazamaji", "Mtazamaji")]

    harusi = models.ForeignKey(Harusi, on_delete=models.CASCADE, related_name="kamati")
    mtumiaji = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="kamati_zake")
    nafasi = models.CharField(max_length=20, choices=NAFASI, default="mwenyekiti")
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Mwanakamati"
        verbose_name_plural = "Wanakamati"
        constraints = [models.UniqueConstraint(fields=["harusi", "mtumiaji"], name="mwanakamati_mmoja")]

    def __str__(self):
        return f"{self.mtumiaji} ({self.get_nafasi_display()}) - {self.harusi}"


class Malipo(models.Model):
    """Malipo ya kifurushi kupitia Pesapal. Pesa za michango ya wageni HAZIPITI hapa."""

    HALI = [
        ("inasubiri", "Inasubiri"),
        ("imekamilika", "Imekamilika"),
        ("imeshindwa", "Imeshindwa"),
        ("imerudishwa", "Imerudishwa"),
        ("batili", "Batili"),
    ]

    harusi = models.ForeignKey(Harusi, on_delete=models.CASCADE, related_name="malipo")
    kifurushi = models.ForeignKey(Kifurushi, on_delete=models.PROTECT)
    mtumiaji = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    kiasi = models.PositiveIntegerField("Kiasi (TSh)")
    sarafu = models.CharField(max_length=8, default="TZS")
    kumbukumbu = models.CharField("Merchant reference", max_length=50, unique=True)
    order_tracking_id = models.CharField(max_length=100, blank=True, db_index=True)
    hali = models.CharField(max_length=12, choices=HALI, default="inasubiri")
    njia = models.CharField("Njia ya malipo", max_length=40, blank=True)
    confirmation_code = models.CharField(max_length=60, blank=True)
    redirect_url = models.URLField(max_length=600, blank=True)
    imetekelezwa = models.BooleanField("Tukio limefunguliwa", default=False)
    raw = models.JSONField(default=dict, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)
    imekamilika_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Malipo"
        verbose_name_plural = "Malipo"
        ordering = ["-created"]

    def __str__(self):
        return f"{self.kumbukumbu} - TSh {self.kiasi:,} ({self.get_hali_display()})"


class MgeniQuerySet(models.QuerySet):
    def na_jumla(self):
        # Subquery (si join) ili jumla isizidishwe ikichanganywa na annotate nyingine
        sub = (
            Mchango.objects.filter(mgeni=OuterRef("pk"))
            .values("mgeni")
            .annotate(s=Sum("kiasi"))
            .values("s")
        )
        return self.annotate(jumla_iliyotolewa=Coalesce(Subquery(sub), 0))

    def wametumiwa(self):
        return self.filter(kadi_imetumwa__isnull=False)

    def wamechangia(self):
        return self.filter(michango__isnull=False).distinct()

    def hawajachangia(self):
        return self.filter(michango__isnull=True)

    def wanaostahili_kikumbusho(self):
        """Wametumiwa kadi, wana simu, hawajajitoa, na bado hawajamaliza.

        "Hawajamaliza" = hawajatoa chochote, au wameahidi kiasi na bado wana salio.
        """
        qs = self.na_jumla().filter(kadi_imetumwa__isnull=False, amejitoa=False).exclude(simu="")
        return qs.filter(Q(jumla_iliyotolewa=0) | Q(ahadi__gt=models.F("jumla_iliyotolewa")))


class Mgeni(models.Model):
    harusi = models.ForeignKey(Harusi, on_delete=models.CASCADE, related_name="wageni")
    jina = models.CharField(max_length=150)
    simu = models.CharField(max_length=20, blank=True, help_text="Namba ya WhatsApp. Mfano 0754123456")
    ahadi = models.PositiveIntegerField("Ahadi (TSh)", null=True, blank=True)
    kadi = models.ImageField(upload_to="kadi/", blank=True)
    kadi_imetumwa = models.DateTimeField("Kadi ilitumwa", null=True, blank=True)
    amejitoa = models.BooleanField("Hataki ujumbe", default=False, help_text="Ameomba asitumiwe ujumbe tena.")
    maelezo = models.CharField(max_length=300, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    objects = MgeniQuerySet.as_manager()

    class Meta:
        verbose_name = "Mgeni"
        verbose_name_plural = "Wageni"
        ordering = ["jina"]
        constraints = [
            models.UniqueConstraint(
                fields=["harusi", "simu"], condition=~Q(simu=""), name="simu_moja_kwa_harusi"
            )
        ]

    def __str__(self):
        return self.jina

    def save(self, *args, **kwargs):
        self.simu = safisha_simu(self.simu)
        super().save(*args, **kwargs)

    @property
    def jumla(self):
        val = getattr(self, "jumla_iliyotolewa", None)
        if val is None:
            val = self.michango.aggregate(s=Sum("kiasi"))["s"] or 0
        return val

    @property
    def salio(self):
        if not self.ahadi:
            return 0
        return max(self.ahadi - self.jumla, 0)

    @property
    def hali(self):
        if self.jumla and (not self.ahadi or self.jumla >= self.ahadi):
            return "amemaliza"
        if self.jumla:
            return "sehemu"
        if self.kadi_imetumwa:
            return "anasubiriwa"
        return "hajatumiwa"


class Mchango(models.Model):
    NJIA = [
        ("mpesa", "M-Pesa"),
        ("mixx", "Mixx by Yas (Tigo Pesa)"),
        ("airtel", "Airtel Money"),
        ("halopesa", "HaloPesa"),
        ("benki", "Benki"),
        ("taslimu", "Taslimu"),
        ("nyingine", "Nyingine"),
    ]

    mgeni = models.ForeignKey(Mgeni, on_delete=models.CASCADE, related_name="michango")
    kiasi = models.PositiveIntegerField("Kiasi (TSh)")
    tarehe = models.DateField(default=timezone.localdate)
    njia = models.CharField(max_length=20, choices=NJIA, default="mpesa")
    kumbukumbu = models.CharField("Namba ya muamala", max_length=60, blank=True)
    maelezo = models.CharField(max_length=300, blank=True)
    aliyeingiza = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Mchango"
        verbose_name_plural = "Michango"
        ordering = ["-tarehe", "-created"]

    def __str__(self):
        return f"{self.mgeni} - TSh {self.kiasi:,}"


class Ujumbe(models.Model):
    AINA = [("kadi", "Kadi"), ("kikumbusho", "Kikumbusho"), ("shukrani", "Shukrani")]
    HALI = [
        ("jaribio", "Jaribio (haukutumwa)"),
        ("kwenye_foleni", "Kwenye foleni"),
        ("imeghairiwa", "Umeghairiwa"),
        ("umetumwa", "Umetumwa"),
        ("umefika", "Umefika"),
        ("umesomwa", "Umesomwa"),
        ("umeshindwa", "Umeshindwa"),
    ]

    mgeni = models.ForeignKey(Mgeni, on_delete=models.CASCADE, related_name="jumbe")
    aina = models.CharField(max_length=20, choices=AINA)
    hali = models.CharField(max_length=20, choices=HALI)
    wa_id = models.CharField("WhatsApp message id", max_length=120, blank=True, db_index=True)
    kosa = models.TextField(blank=True)
    # Kwa Baileys: ujumbe unaandaliwa hapa, kisha worker anautuma polepole.
    simu = models.CharField(max_length=20, blank=True)
    maandishi = models.TextField(blank=True)
    picha_url = models.URLField(max_length=500, blank=True)
    majaribio = models.PositiveSmallIntegerField(default=0)
    umetumwa_at = models.DateTimeField(null=True, blank=True)
    # Jaribio la haraka: linatumwa mbele ya foleni hata nje ya saa za kutuma
    haraka = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    HALI_ZISIZOHESABIKA = ("umeshindwa", "imeghairiwa")

    class Meta:
        verbose_name = "Ujumbe"
        verbose_name_plural = "Jumbe"
        ordering = ["-created"]
        indexes = [models.Index(fields=["mgeni", "aina", "created"]), models.Index(fields=["hali", "created"])]

    def __str__(self):
        return f"{self.get_aina_display()} kwa {self.mgeni} ({self.get_hali_display()})"


class WhatsAppHali(models.Model):
    """Hali ya muunganisho wa Baileys kwa namba moja (tukio moja).

    Inaandikwa na worker wa Node, inasomwa na Django. Kila tukio lina mstari wake
    (`harusi`). Funguo za session ziko `wa_auth` zikianza na `s<id>:`.
    """

    HALI = [
        ("haijaanza", "Worker haijaanza"),
        ("inasubiri_qr", "Inasubiri kuscan QR"),
        ("inaunganisha", "Inaunganisha"),
        ("imeunganishwa", "Imeunganishwa"),
        ("imeondolewa", "Imeondolewa kwenye simu"),
    ]

    harusi = models.OneToOneField(
        Harusi, null=True, blank=True, on_delete=models.CASCADE, related_name="whatsapp_hali"
    )
    # Worker inafungua session hii tu ikiwa True (kamati imebofya "Unganisha" na tukio liko hai)
    inahitajika = models.BooleanField(default=False, db_default=False)
    hali = models.CharField(max_length=20, choices=HALI, default="haijaanza")
    qr = models.TextField(blank=True)
    namba = models.CharField(max_length=40, blank=True)
    taarifa = models.TextField("Taarifa ya mwisho", blank=True)
    imesitishwa = models.BooleanField("Utumaji umesitishwa na msimamizi", default=False)
    # Ombi la kuunganisha namba nyingine: worker anafuta session na kuanza upya
    anza_upya = models.BooleanField(default=False)
    pairing_namba = models.CharField("Namba ya kuunganisha kwa code", max_length=20, blank=True)
    # Vikomo vya kutuma (worker anatumia kidogo kati ya hivi na vya mipangilio yake)
    kikomo_siku = models.PositiveSmallIntegerField("Jumbe kwa siku", default=40)
    kikomo_saa = models.PositiveSmallIntegerField("Jumbe kwa saa", default=15)
    imesimamishwa_mpaka = models.DateTimeField("Kinga: imesimama mpaka", null=True, blank=True)
    sababu_ya_kusimama = models.TextField(blank=True)
    kikomo_cha_whatsapp = models.TextField("Taarifa ya kikomo kutoka WhatsApp", blank=True)
    mapigo = models.DateTimeField("Worker alionekana mara ya mwisho", null=True, blank=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "wa_hali"
        verbose_name = "Hali ya WhatsApp"
        verbose_name_plural = "Hali ya WhatsApp"

    @classmethod
    def pata(cls, harusi=None):
        if harusi is None:
            obj, mpya = cls.objects.get_or_create(pk=1)
            if mpya:   # id=1 imeandikwa moja kwa moja: Postgres haisogezi sequence yenyewe
                sogeza_sequences(connection, [cls])
            return obj
        obj, _ = cls.objects.get_or_create(harusi=harusi)
        return obj

    @property
    def kiambishi(self) -> str:
        """Mwanzo wa majina ya funguo za session hii kwenye wa_auth."""
        return f"s{self.pk}:"

    def futa_session(self):
        WhatsAppAuth.objects.filter(jina__startswith=self.kiambishi).delete()

    @property
    def worker_yuko_hewani(self):
        from datetime import timedelta

        from django.utils import timezone

        return bool(self.mapigo and timezone.now() - self.mapigo < timedelta(minutes=3))


class WhatsAppAuth(models.Model):
    """Funguo za session za Baileys (zinaandikwa na worker). Jina linaanza na `s<id ya wa_hali>:`."""

    jina = models.CharField(max_length=255, primary_key=True)
    data = models.TextField()

    class Meta:
        db_table = "wa_auth"


def sogeza_sequences(conn, models_):
    """Weka sequence za id za models hizi kwenye MAX(id) (Postgres tu; SQLite haina haja).

    Mstari ukiandikwa kwa id ya moja kwa moja (kama `wa_hali` id=1), Postgres haisogezi
    sequence, na INSERT inayofuata inapata id ile ile (IntegrityError, 500).
    """
    from django.core.management.color import no_style

    sql = conn.ops.sequence_reset_sql(no_style(), models_)
    if sql:
        with conn.cursor() as c:
            for q in sql:
                c.execute(q)
