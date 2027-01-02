"""Tests za wateja wengi: usajili, kutenganisha kamati, vikomo vya kifurushi na malipo ya Pesapal."""
import io
import secrets
import shutil
import tempfile
from datetime import date, timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from . import huduma, malipo
from .forms import MgeniForm
from .ingiza import ingiza_csv
from .models import Harusi, Kifurushi, Malipo, Mgeni, Mwanakamati, Ujumbe, WhatsAppHali

TMP_MEDIA = tempfile.mkdtemp()
# Nenosiri la majaribio linatengenezwa kila mara tests zinapoendeshwa (hakuna nenosiri ndani ya code)
NENOSIRI = secrets.token_urlsafe(16) + "-Aa1"
PESAPAL = {"CONSUMER_KEY": "k", "CONSUMER_SECRET": "s", "ENV": "sandbox", "IPN_ID": "ipn-1", "EMAIL_YA_AKIBA": "a@b.c"}


@override_settings(MEDIA_ROOT=TMP_MEDIA, PESAPAL=PESAPAL, WHATSAPP={
    "BACKEND": "baileys", "TOKEN": "", "PHONE_NUMBER_ID": "", "API_VERSION": "v21.0", "VERIFY_TOKEN": "",
    "APP_SECRET": "", "LANGUAGE": "sw", "TEMPLATES": {"kadi": "k", "kikumbusho": "k", "kikumbusho_salio": "k", "shukrani": "k"},
})
class WatejaMsingi(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def tukio(self, mmiliki, jina="Harusi ya A", hali="rasimu", kifurushi=None, inaisha=None):
        buf = io.BytesIO()
        Image.new("RGB", (512, 768), "white").save(buf, "JPEG")
        h = Harusi(jina=jina, mwenye_harusi="A & B", tarehe_mwisho=date.today() + timedelta(days=30),
                   maelekezo_malipo="M-Pesa 0754 000 000", mmiliki=mmiliki, hali=hali, kifurushi=kifurushi,
                   inaisha_tarehe=inaisha)
        h.kadi_template.save("t.jpg", ContentFile(buf.getvalue()), save=False)
        h.save()
        Mwanakamati.objects.create(harusi=h, mtumiaji=mmiliki, nafasi="mwenyekiti")
        return h

    def setUp(self):
        self.k = Kifurushi.objects.get(kodi="michango")
        self.a = User.objects.create_user("255711000001", password=NENOSIRI)
        self.b = User.objects.create_user("255711000002", password=NENOSIRI)
        self.ha = self.tukio(self.a, "Harusi ya A")
        self.hb = self.tukio(self.b, "Harusi ya B")
        self.mb = Mgeni.objects.create(harusi=self.hb, jina="Mgeni wa B", simu="0722000001")


class KutenganishaTests(WatejaMsingi):
    def test_kamati_inaona_tukio_lake_tu(self):
        self.client.force_login(self.a)
        r = self.client.get(reverse("dashibodi"))
        self.assertContains(r, "Harusi ya A")
        self.assertNotContains(r, "Harusi ya B")
        self.assertEqual(self.client.get(reverse("mgeni", args=[self.mb.pk])).status_code, 404)
        # Hata akiweka id ya tukio la B kwenye session, hapati tukio hilo
        s = self.client.session
        s["tukio_id"] = self.hb.pk
        s.save()
        self.assertNotContains(self.client.get(reverse("wageni")), "Mgeni wa B")
        self.assertEqual(self.client.post(reverse("tukio_chagua", args=[self.hb.pk])).status_code, 404)

    def test_matukio_mengi_yanachaguliwa(self):
        h2 = self.tukio(self.a, "Send-off ya A")
        self.client.force_login(self.a)
        self.assertRedirects(self.client.get(reverse("wageni")), reverse("matukio"))
        self.client.post(reverse("tukio_chagua", args=[h2.pk]))
        self.assertContains(self.client.get(reverse("dashibodi")), "Send-off ya A")

    def test_mtazamaji_haruhusiwi_kubadilisha(self):
        c = User.objects.create_user("255711000003", password=NENOSIRI)
        Mwanakamati.objects.create(harusi=self.hb, mtumiaji=c, nafasi="mtazamaji")
        self.client.force_login(c)
        self.assertEqual(self.client.get(reverse("wageni")).status_code, 200)
        self.client.post(reverse("mgeni_mpya"), {"jina": "Jaribio", "simu": ""})
        self.assertFalse(self.hb.wageni.filter(jina="Jaribio").exists())

    def test_msimamizi_anaona_yote(self):
        self.client.force_login(User.objects.create_user("admin", password=NENOSIRI, is_staff=True))
        r = self.client.get(reverse("matukio"))
        self.assertContains(r, "Harusi ya A")
        self.assertContains(r, "Harusi ya B")


class UsajiliTests(WatejaMsingi):
    def test_kujisajili_na_kuunda_tukio(self):
        r = self.client.post(reverse("jisajili"), {
            "jina": "Neema Mollel", "simu": "0754 123 456", "email": "", "nenosiri": NENOSIRI, "nenosiri2": NENOSIRI,
        })
        self.assertRedirects(r, reverse("tukio_jipya"))
        u = User.objects.get(username="255754123456")
        self.assertEqual(u.first_name, "Neema")
        r = self.client.post(reverse("tukio_jipya"), {
            "aina": "sendoff", "jina": "Send-off ya Neema", "mwenye_harusi": "Neema", "familia": "",
            "tarehe_mwisho": "2027-03-01", "malipo": "M-Pesa 0754 123 456",
        })
        self.assertRedirects(r, reverse("dashibodi"))
        h = Harusi.objects.get(jina="Send-off ya Neema")
        self.assertEqual((h.mmiliki, h.aina, h.hali), (u, "sendoff", "rasimu"))
        self.assertEqual(h.nafasi_ya(u), "mwenyekiti")
        self.assertContains(self.client.get(reverse("dashibodi")), "Gusa hapa kulipa kifurushi")

    def test_namba_iliyopo_hairuhusiwi(self):
        r = self.client.post(reverse("jisajili"), {
            "jina": "X", "simu": "0711000001", "nenosiri": NENOSIRI, "nenosiri2": NENOSIRI,
        })
        self.assertContains(r, "tayari ina akaunti")

    def test_kuingia_kwa_namba_ya_simu(self):
        fomu = {"username": "0711 000 001"}  # namba ya simu kwa muundo wa kawaida, sio 255...
        fomu["password"] = NENOSIRI
        r = self.client.post(reverse("login"), fomu)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.a.pk)


class VikomoTests(WatejaMsingi):
    def test_rasimu_haitumi_whatsapp(self):
        m = Mgeni.objects.create(harusi=self.ha, jina="Juma", simu="0733000001")
        self.assertIsNone(huduma.tuma_kadi(m))
        self.assertIn("halijalipiwa", huduma.kwa_nini_hawezi_kutumiwa(m))
        self.assertIn("halijalipiwa", huduma.tuma_vikumbusho(self.ha).sababu)
        self.assertFalse(Ujumbe.objects.exists())

    def test_kifurushi_hai_kinatuma(self):
        self.ha.hali, self.ha.kifurushi, self.ha.inaisha_tarehe = "imelipwa", self.k, date.today() + timedelta(days=5)
        self.ha.save()
        m = Mgeni.objects.create(harusi=self.ha, jina="Juma", simu="0733000001")
        u = huduma.tuma_kadi(m)
        self.assertEqual(u.hali, "kwenye_foleni")

    def test_kifurushi_cha_kadi_hakina_vikumbusho(self):
        kadi = Kifurushi.objects.get(kodi="kadi")
        self.ha.hali, self.ha.kifurushi = "imelipwa", kadi
        self.ha.save()
        self.assertIn("vikumbusho", huduma.tuma_vikumbusho(self.ha).sababu)

    def test_kikomo_cha_wageni(self):
        for i in range(Harusi.RASIMU_WAGENI_MAX):
            Mgeni.objects.create(harusi=self.ha, jina=f"M{i}")
        f = MgeniForm({"jina": "Wa ziada", "simu": ""}, instance=Mgeni(harusi=self.ha), harusi=self.ha)
        self.assertFalse(f.is_valid())
        r = ingiza_csv(self.ha, "jina,simu\nX1,0744000001\nX2,0744000002\n".encode())
        self.assertEqual(r.wapya, 0)
        self.assertIn("hawakuongezwa", r.makosa[0])

    def test_kufunga_yaliyoisha(self):
        self.ha.hali, self.ha.kifurushi, self.ha.inaisha_tarehe = "imelipwa", self.k, date.today() - timedelta(days=1)
        self.ha.save()
        wa = WhatsAppHali.pata(self.ha)
        wa.inahitajika = True
        wa.save()
        self.assertEqual(huduma.funga_yaliyoisha(), 1)
        self.ha.refresh_from_db()
        wa.refresh_from_db()
        self.assertEqual(self.ha.hali, "imeisha")
        self.assertFalse(wa.inahitajika)


def hali_ya_pesapal(m, status_code=1, amount=None, currency="TZS", ref=None):
    return {"status_code": status_code, "amount": m.kiasi if amount is None else amount, "currency": currency,
            "merchant_reference": ref or m.kumbukumbu, "payment_method": "M-Pesa", "confirmation_code": "ABC123"}


class MalipoTests(WatejaMsingi):
    def malipo(self):
        return Malipo.objects.create(harusi=self.ha, kifurushi=self.k, mtumiaji=self.a, kiasi=self.k.bei,
                                     kumbukumbu="MK-TEST1", order_tracking_id="trk-1")

    def test_malipo_yanafungua_tukio_mara_moja(self):
        m = self.malipo()
        malipo.weka_hali(m.pk, hali_ya_pesapal(m))
        malipo.weka_hali(m.pk, hali_ya_pesapal(m))  # IPN ya pili haiongezi siku
        self.ha.refresh_from_db()
        self.assertEqual(self.ha.hali, "imelipwa")
        self.assertEqual(self.ha.kifurushi, self.k)
        self.assertEqual(self.ha.inaisha_tarehe, timezone.localdate() + timedelta(days=self.k.siku))
        self.assertTrue(Malipo.objects.get(pk=m.pk).imetekelezwa)

    def test_kiasi_kidogo_au_kumbukumbu_tofauti_haifungui(self):
        m = self.malipo()
        malipo.weka_hali(m.pk, hali_ya_pesapal(m, amount=100))
        self.assertEqual(Malipo.objects.get(pk=m.pk).hali, "batili")
        m2 = Malipo.objects.create(harusi=self.ha, kifurushi=self.k, kiasi=self.k.bei, kumbukumbu="MK-TEST2",
                                   order_tracking_id="trk-2")
        malipo.weka_hali(m2.pk, hali_ya_pesapal(m2, ref="MK-NYINGINE"))
        self.ha.refresh_from_db()
        self.assertEqual(self.ha.hali, "rasimu")

    def test_kuongeza_siku(self):
        self.ha.hali, self.ha.kifurushi, self.ha.inaisha_tarehe = "imelipwa", self.k, timezone.localdate() + timedelta(days=10)
        self.ha.save()
        m = self.malipo()
        malipo.weka_hali(m.pk, hali_ya_pesapal(m))
        self.ha.refresh_from_db()
        self.assertEqual(self.ha.inaisha_tarehe, timezone.localdate() + timedelta(days=10 + self.k.siku))

    def test_ukurasa_wa_lipa_unapeleka_pesapal(self):
        self.client.force_login(self.a)
        self.assertContains(self.client.get(reverse("lipa")), self.k.jina)
        with mock.patch("michango.pesapal.Pesapal.agiza",
                        return_value={"order_tracking_id": "trk-9", "redirect_url": "https://pay.example/x"}) as agiza:
            r = self.client.post(reverse("lipa"), {"kifurushi": self.k.pk})
        self.assertRedirects(r, "https://pay.example/x", fetch_redirect_response=False)
        m = Malipo.objects.get(harusi=self.ha)
        self.assertEqual((m.kiasi, m.order_tracking_id, m.hali), (self.k.bei, "trk-9", "inasubiri"))
        self.assertTrue(agiza.call_args.kwargs["ipn_url"].endswith(reverse("pesapal_ipn")))

    def test_ipn_inathibitisha_kwa_pesapal(self):
        m = self.malipo()
        with mock.patch("michango.pesapal.Pesapal.hali", return_value=hali_ya_pesapal(m)) as hali:
            r = self.client.get(reverse("pesapal_ipn"), {"OrderTrackingId": "trk-1", "OrderMerchantReference": "MK-TEST1",
                                                          "OrderNotificationType": "IPNCHANGE"})
        self.assertEqual(r.json()["status"], 200)
        hali.assert_called_once_with("trk-1")
        self.ha.refresh_from_db()
        self.assertEqual(self.ha.hali, "imelipwa")

    def test_ipn_yenye_tracking_id_tofauti_inakataliwa(self):
        self.malipo()
        with mock.patch("michango.pesapal.Pesapal.hali") as hali:
            r = self.client.get(reverse("pesapal_ipn"), {"OrderTrackingId": "trk-bandia", "OrderMerchantReference": "MK-TEST1"})
        self.assertEqual(r.json()["status"], 500)
        hali.assert_not_called()

    def test_kurudi_kutoka_pesapal(self):
        m = self.malipo()
        self.client.force_login(self.a)
        with mock.patch("michango.pesapal.Pesapal.hali", return_value=hali_ya_pesapal(m)):
            r = self.client.get(reverse("pesapal_rudi"), {"OrderTrackingId": "trk-1", "OrderMerchantReference": "MK-TEST1"},
                                follow=True)
        self.assertContains(r, "Malipo yamepokelewa")
        # Mtu mwingine hawezi kuona malipo ya A
        self.client.force_login(self.b)
        r = self.client.get(reverse("pesapal_rudi"), {"OrderMerchantReference": "MK-TEST1"}, follow=True)
        self.assertContains(r, "Malipo hayakupatikana")


class WhatsAppWatejaTests(WatejaMsingi):
    def test_rasimu_haiwezi_kuunganisha_namba(self):
        self.client.force_login(self.a)
        r = self.client.get(reverse("whatsapp"))
        self.assertContains(r, "Unganisha namba yako")
        self.assertContains(r, "halijalipiwa")
        self.client.post(reverse("whatsapp"), {"kitendo": "namba_mpya", "pairing_namba": ""})
        self.assertFalse(WhatsAppHali.pata(self.ha).inahitajika)

    def test_tukio_lililolipiwa_linaunganisha_namba_yake(self):
        self.ha.hali, self.ha.kifurushi, self.ha.inaisha_tarehe = "imelipwa", self.k, date.today() + timedelta(days=5)
        self.ha.save()
        self.client.force_login(self.a)
        self.client.post(reverse("whatsapp"), {"kitendo": "namba_mpya", "pairing_namba": ""})
        wa = WhatsAppHali.pata(self.ha)
        self.assertTrue(wa.inahitajika and wa.anza_upya)
        self.assertEqual(wa.harusi, self.ha)
        self.assertFalse(WhatsAppHali.objects.filter(harusi=self.hb).exists())


class KurasaMpyaTests(WatejaMsingi):
    def test_kurasa_zinafunguka(self):
        self.assertEqual(self.client.get(reverse("jisajili")).status_code, 200)
        self.assertContains(self.client.get(reverse("login")), "Fungua akaunti bure")
        self.client.force_login(self.a)
        for jina in ["matukio", "tukio_jipya", "lipa", "dashibodi", "wageni", "whatsapp", "mipangilio", "michango", "kumbusha"]:
            self.assertEqual(self.client.get(reverse(jina)).status_code, 200, jina)


class WaHaliSequenceTests(TestCase):
    """Dashibodi ya tukio jipya ilirudisha 500 kwenye Postgres (Jan 2 2027): mstari wa zamani
    wa wa_hali (id=1, ulioandikwa moja kwa moja na worker ya zamani) haukusogeza sequence,
    kwa hiyo mstari mpya ulipata id=1 tena. Kwenye SQLite tests hizi zinapita hata bila rekebisho;
    zilithibitishwa kwenye Postgres 16 (zinafeli bila rekebisho, zinapita nalo)."""

    def setUp(self):
        from django.conf import settings
        p = override_settings(WHATSAPP={**settings.WHATSAPP, "BACKEND": "baileys"})
        p.enable()
        self.addCleanup(p.disable)

    def _ingiza_mstari_wa_zamani(self):
        from django.db import connection
        with connection.cursor() as c:
            c.execute(
                "INSERT INTO wa_hali (id, inahitajika, hali, qr, namba, taarifa, imesitishwa, anza_upya,"
                " pairing_namba, kikomo_siku, kikomo_saa, sababu_ya_kusimama, kikomo_cha_whatsapp, updated)"
                " VALUES (1, false, 'haijaanza', '', '', '', false, false, '', 40, 15, '', '', CURRENT_TIMESTAMP)"
            )

    def _tukio_jipya_na_dashibodi(self):
        self.client.post(reverse("jisajili"), {"jina": "Asha", "simu": "0712345678", "email": "",
                                               "nenosiri": NENOSIRI, "nenosiri2": NENOSIRI})
        r = self.client.post(reverse("tukio_jipya"), {
            "aina": "harusi", "jina": "Harusi ya Asha", "mwenye_harusi": "Asha na Juma", "familia": "",
            "tarehe_mwisho": (date.today() + timedelta(days=60)).isoformat(), "malipo": "M-Pesa 0754 000 000"})
        self.assertEqual(r.status_code, 302)
        return self.client.get(reverse("dashibodi"))

    def test_dashibodi_ya_tukio_jipya_baada_ya_migration(self):
        from django.db import connection
        from .models import sogeza_sequences
        self._ingiza_mstari_wa_zamani()
        sogeza_sequences(connection, [WhatsAppHali])   # kama migration 0013 inavyofanya
        r = self._tukio_jipya_na_dashibodi()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(WhatsAppHali.objects.count(), 2)
        self.assertNotEqual(WhatsAppHali.objects.get(harusi__isnull=False).pk, 1)

    def test_pata_bila_tukio_haizuii_mistari_mipya(self):
        self.assertEqual(WhatsAppHali.pata().pk, 1)
        r = self._tukio_jipya_na_dashibodi()
        self.assertEqual(r.status_code, 200)
