import hashlib
import hmac
import io
import json
import shutil
import tempfile
from datetime import date, datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from . import huduma, whatsapp
from .ingiza import ingiza_csv
from .models import Harusi, Mchango, Mgeni, Ujumbe, safisha_simu

EAT = ZoneInfo("Africa/Dar_es_Salaam")
TMP_MEDIA = tempfile.mkdtemp()


def saa(h, d=date(2026, 11, 25)):
    return datetime(d.year, d.month, d.day, h, 0, tzinfo=EAT)


@override_settings(MEDIA_ROOT=TMP_MEDIA, CRON_SECRET="siri123")
class Msingi(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        buf = io.BytesIO()
        Image.new("RGB", (512, 768), "white").save(buf, "JPEG")
        self.h = Harusi(
            jina="Harusi ya Majaribio", mwenye_harusi="Richard Ngelula", tarehe_mwisho=date(2026, 11, 30),
            maelekezo_malipo="M-Pesa 0754 000 000",
        )
        self.h.kadi_template.save("t.jpg", ContentFile(buf.getvalue()), save=False)
        self.h.save()

    def mgeni(self, jina, simu="", ahadi=None, tumwa=True):
        m = Mgeni.objects.create(harusi=self.h, jina=jina, simu=simu, ahadi=ahadi)
        if tumwa:
            m.kadi_imetumwa = saa(9, date(2026, 11, 20))
            m.save()
        return m


class SimuTests(TestCase):
    def test_safisha_simu(self):
        self.assertEqual(safisha_simu("0754 123 456"), "255754123456")
        self.assertEqual(safisha_simu("+255 754-123-456"), "255754123456")
        self.assertEqual(safisha_simu("754123456"), "255754123456")
        self.assertEqual(safisha_simu("+420 600 000 001"), "420600000001")
        self.assertEqual(safisha_simu("00420600000001"), "420600000001")
        self.assertEqual(safisha_simu(""), "")


class TakwimuTests(Msingi):
    def test_jumla_na_salio(self):
        a = self.mgeni("A", "0711000001", ahadi=200_000)
        b = self.mgeni("B", "0711000002", ahadi=150_000)
        self.mgeni("C", "0711000003", tumwa=False)
        Mchango.objects.create(mgeni=a, kiasi=200_000)
        Mchango.objects.create(mgeni=b, kiasi=30_000)
        Mchango.objects.create(mgeni=b, kiasi=20_000)
        t = huduma.takwimu(self.h)
        self.assertEqual(t["wageni"], 3)
        self.assertEqual(t["wametumiwa"], 2)
        self.assertEqual(t["wamechangia"], 2)
        self.assertEqual(t["hawajachangia"], 1)
        self.assertEqual(t["jumla_michango"], 250_000)
        self.assertEqual(t["ahadi"], 350_000)
        self.assertEqual(t["salio_ahadi"], 100_000)

    def test_jumla_haizidishwi_na_jumbe(self):
        a = self.mgeni("A", "0711000001", ahadi=100_000)
        Mchango.objects.create(mgeni=a, kiasi=40_000)
        for _ in range(3):
            Ujumbe.objects.create(mgeni=a, aina="kikumbusho", hali="umetumwa")
        qs = self.h.wageni.wanaostahili_kikumbusho()
        self.assertEqual(qs.get().jumla_iliyotolewa, 40_000)


class VikumbushoTests(Msingi):
    def setUp(self):
        super().setUp()
        self.hajalipa = self.mgeni("Hajalipa", "0711000001")
        self.amelipa = self.mgeni("Amelipa", "0711000002")
        Mchango.objects.create(mgeni=self.amelipa, kiasi=50_000)
        self.sehemu = self.mgeni("Sehemu", "0711000003", ahadi=100_000)
        Mchango.objects.create(mgeni=self.sehemu, kiasi=40_000)
        self.mgeni("Hajatumiwa", "0711000004", tumwa=False)
        self.mgeni("Bila simu", "")
        m = self.mgeni("Amejitoa", "0711000005")
        m.amejitoa = True
        m.save()

    def tuma(self, h):
        with mock.patch("django.utils.timezone.now", return_value=h):
            return huduma.tuma_vikumbusho(self.h, sasa=h)

    def test_wanaostahili(self):
        majina = set(self.h.wageni.wanaostahili_kikumbusho().values_list("jina", flat=True))
        self.assertEqual(majina, {"Hajalipa", "Sehemu"})

    def test_mara_mbili_kwa_siku_tu(self):
        self.h.vikumbusho_kwa_siku = 2
        self.h.save()
        self.assertEqual(self.tuma(saa(9)).vimetumwa, 2)
        # kuitwa tena mara moja: pengo la saa halijafika
        self.assertEqual(self.tuma(saa(9) + timedelta(minutes=5)).vimetumwa, 0)
        self.assertEqual(self.tuma(saa(18)).vimetumwa, 2)
        # siku hiyo hiyo, ya tatu hairuhusiwi
        self.assertEqual(self.tuma(saa(19, ) + timedelta(minutes=59)).vimetumwa, 0)
        # kesho inaanza upya
        self.assertEqual(self.tuma(saa(9, date(2026, 11, 26))).vimetumwa, 2)
        self.assertEqual(Ujumbe.objects.filter(aina="kikumbusho").count(), 6)

    def test_chaguo_msingi_ni_mara_moja_kwa_siku(self):
        self.assertEqual(self.tuma(saa(9)).vimetumwa, 2)
        self.assertEqual(self.tuma(saa(18)).vimetumwa, 0)
        self.assertEqual(self.tuma(saa(9, date(2026, 11, 26))).vimetumwa, 2)

    def test_kikomo_cha_jumla(self):
        self.h.vikumbusho_jumla_max = 2
        self.h.save()
        for d in (25, 26, 27):
            self.tuma(saa(9, date(2026, 11, d)))
        self.assertEqual(Ujumbe.objects.filter(mgeni=self.hajalipa, aina="kikumbusho").count(), 2)

    def test_salio_linatumia_template_ya_salio(self):
        with mock.patch.object(whatsapp, "tuma_template", return_value=whatsapp.Matokeo(ok=True, jaribio=True)) as t:
            self.tuma(saa(9))
        aina = {c.args[0]: (c.args[1], c.args[2]) for c in t.call_args_list}
        self.assertEqual(aina["255711000001"][0], "kikumbusho")
        self.assertEqual(aina["255711000003"][0], "kikumbusho_salio")
        self.assertIn("60,000", aina["255711000003"][1])

    def test_hakuna_baada_ya_tarehe_ya_mwisho(self):
        r = self.tuma(saa(10, date(2026, 12, 1)))
        self.assertEqual(r.vimetumwa, 0)
        self.assertIn("umeisha", r.sababu)

    def test_hakuna_usiku(self):
        self.assertEqual(self.tuma(saa(22)).vimetumwa, 0)
        self.assertEqual(self.tuma(saa(6)).vimetumwa, 0)

    def test_vimezimwa(self):
        self.h.vikumbusho_vimewashwa = False
        self.h.save()
        self.assertEqual(self.tuma(saa(9)).vimetumwa, 0)

    def test_vilivyoshindwa_vinajaribiwa_tena(self):
        with mock.patch.object(whatsapp, "tuma_template", return_value=whatsapp.Matokeo(ok=False, kosa="x")):
            r = self.tuma(saa(9))
        self.assertEqual(r.vimeshindwa, 2)
        self.assertEqual(self.tuma(saa(9) + timedelta(minutes=10)).vimetumwa, 2)


class KadiTests(Msingi):
    def test_jaribio_halitii_alama(self):
        m = self.mgeni("Neema Mollel", "0711000001", tumwa=False)
        u = huduma.tuma_kadi(m)
        m.refresh_from_db()
        self.assertEqual(u.hali, "jaribio")
        self.assertIsNone(m.kadi_imetumwa)
        self.assertTrue(m.kadi)
        with m.kadi.open("rb") as f:
            self.assertEqual(Image.open(f).size, (512, 768))

    def test_kutuma_kweli_kunatia_alama(self):
        m = self.mgeni("Neema Mollel", "0711000001", tumwa=False)
        with mock.patch.object(whatsapp, "tuma_template", return_value=whatsapp.Matokeo(ok=True, wa_id="wamid.1")) as t:
            u = huduma.tuma_kadi(m)
        m.refresh_from_db()
        self.assertEqual(u.hali, "umetumwa")
        self.assertEqual(u.wa_id, "wamid.1")
        self.assertIsNotNone(m.kadi_imetumwa)
        self.assertTrue(t.call_args.kwargs["picha_url"].startswith("http"))

    def test_hatumiwi_bila_simu_au_akijitoa(self):
        self.assertIsNone(huduma.tuma_kadi(self.mgeni("A", "", tumwa=False)))
        m = self.mgeni("B", "0711000009", tumwa=False)
        m.amejitoa = True
        self.assertIsNone(huduma.tuma_kadi(m))

    @override_settings(WHATSAPP={**settings.WHATSAPP, "TOKEN": "t", "PHONE_NUMBER_ID": "1"})
    def test_payload_ya_whatsapp(self):
        resp = mock.Mock(ok=True, status_code=200)
        resp.json.return_value = {"messages": [{"id": "wamid.X"}]}
        with mock.patch("michango.whatsapp.requests.post", return_value=resp) as post:
            r = whatsapp.tuma_template("255711000001", "kadi", ["A", "B"], picha_url="https://x/k.jpg")
        self.assertTrue(r.ok)
        body = post.call_args.kwargs["json"]
        self.assertEqual(body["to"], "255711000001")
        self.assertEqual(body["template"]["name"], "kadi_mchango")
        self.assertEqual(body["template"]["components"][0]["parameters"][0]["image"]["link"], "https://x/k.jpg")
        self.assertEqual([p["text"] for p in body["template"]["components"][1]["parameters"]], ["A", "B"])


class WebhookTests(Msingi):
    def test_hali_inasasishwa_na_kujitoa(self):
        m = self.mgeni("A", "0711000001")
        u = Ujumbe.objects.create(mgeni=m, aina="kadi", hali="umetumwa", wa_id="wamid.9")
        payload = {"entry": [{"changes": [{"value": {
            "statuses": [{"id": "wamid.9", "status": "read"}],
            "messages": [{"from": "255711000001", "type": "text", "text": {"body": " ACHA "}}],
        }}]}]}
        r = self.client.post(reverse("webhook_whatsapp"), json.dumps(payload), content_type="application/json")
        self.assertEqual(r.status_code, 200)
        u.refresh_from_db()
        m.refresh_from_db()
        self.assertEqual(u.hali, "umesomwa")
        self.assertTrue(m.amejitoa)

    @override_settings(WHATSAPP={**settings.WHATSAPP, "APP_SECRET": "s", "VERIFY_TOKEN": "v"})
    def test_sahihi_na_uthibitisho(self):
        url = reverse("webhook_whatsapp")
        self.assertEqual(self.client.post(url, "{}", content_type="application/json").status_code, 403)
        sig = "sha256=" + hmac.new(b"s", b"{}", hashlib.sha256).hexdigest()
        r = self.client.post(url, "{}", content_type="application/json", HTTP_X_HUB_SIGNATURE_256=sig)
        self.assertEqual(r.status_code, 200)
        r = self.client.get(url, {"hub.mode": "subscribe", "hub.verify_token": "v", "hub.challenge": "42"})
        self.assertEqual(r.content, b"42")
        r = self.client.get(url, {"hub.mode": "subscribe", "hub.verify_token": "x", "hub.challenge": "42"})
        self.assertEqual(r.status_code, 403)


class CronTests(Msingi):
    def test_siri_kwenye_url_na_sababu_wazi(self):
        url = reverse("cron_vikumbusho")
        r = self.client.get(url)
        self.assertEqual(r.status_code, 403)
        self.assertIn("haikutumwa", r.content.decode())
        r = self.client.get(url, {"siri": "kosa"})
        self.assertIn("hailingani", r.content.decode())
        self.assertEqual(self.client.get(url, {"siri": "siri123"}).status_code, 200)
        self.assertEqual(self.client.get(url, HTTP_AUTHORIZATION="Bearer siri123 ").status_code, 200)
        with override_settings(CRON_SECRET=""):
            r = self.client.get(url, {"siri": "siri123"})
            self.assertIn("haijawekwa", r.content.decode())

    def test_siri_inahitajika(self):
        url = reverse("cron_vikumbusho")
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertEqual(self.client.post(url, HTTP_AUTHORIZATION="Bearer kosa").status_code, 403)
        r = self.client.post(url, HTTP_AUTHORIZATION="Bearer siri123")
        self.assertEqual(r.status_code, 200)
        self.assertIn(self.h.jina, r.json())


class IngizaTests(Msingi):
    def test_csv_na_kurudia_bila_kuongeza_pesa(self):
        data = "jina,simu,ahadi,ametoa\nJohn Mushi,0711000001,\"200,000\",200000\nAsha Said,0711000002,,\n".encode()
        r = ingiza_csv(self.h, data)
        self.assertEqual((r.wapya, r.michango), (2, 1))
        r = ingiza_csv(self.h, data)
        self.assertEqual((r.wapya, r.wamesasishwa, r.michango), (0, 2, 0))
        sam = Mgeni.objects.get(simu="255711000001")
        self.assertEqual(sam.ahadi, 200_000)
        self.assertEqual(sam.jumla, 200_000)

    def test_bila_vichwa_na_semicolon(self):
        r = ingiza_csv(self.h, "Juma Ali;0711000001\nMaria John;\n".encode())
        self.assertEqual(r.wapya, 2)


class KurasaTests(Msingi):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user("mweka", password="nenosiri-zuri-123", is_staff=True)
        self.client.force_login(self.user)
        self.m = self.mgeni("Neema Mollel", "0711000003", ahadi=150_000)

    def test_kurasa_zinafunguka(self):
        for name in ["dashibodi", "wageni", "michango", "ingiza", "mchango_mpya", "mgeni_mpya"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        for hali in ["hawajatumiwa", "wamechangia", "hawajachangia", "wana_salio", "bila_simu"]:
            self.assertEqual(self.client.get(reverse("wageni"), {"hali": hali, "q": "07"}).status_code, 200)
        self.assertEqual(self.client.get(reverse("mgeni", args=[self.m.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("michango"), {"pakua": "csv"}).status_code, 200)

    def test_kuingiza_mchango_na_shukrani(self):
        r = self.client.post(reverse("mchango_mpya"), {
            "mgeni": self.m.pk, "kiasi": 50000, "tarehe": "2026-11-21", "njia": "mpesa", "tuma_shukrani": "on",
            "rudi": reverse("mgeni", args=[self.m.pk]),
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.m.jumla, 50_000)
        self.assertTrue(Ujumbe.objects.filter(mgeni=self.m, aina="shukrani").exists())
        r = self.client.get(reverse("dashibodi"))
        self.assertContains(r, "50,000")

    def test_namba_isirudiwe(self):
        r = self.client.post(reverse("mgeni_mpya"), {"jina": "Mwingine", "simu": "+255711000003"})
        self.assertContains(r, "tayari ni ya Neema Mollel")

    def test_lazima_uingie(self):
        self.client.logout()
        r = self.client.get(reverse("dashibodi"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("login"), r["Location"])


class StorageTests(TestCase):
    @override_settings(SUPABASE_URL="https://abc.supabase.co")
    def test_link_ya_umma(self):
        from .storage import SupabaseStorage

        st = SupabaseStorage(bucket_name="kadi", access_key="k", secret_key="s", endpoint_url="https://abc.supabase.co/storage/v1/s3")
        self.assertEqual(st.url("kadi/h1/1-a b.jpg"), "https://abc.supabase.co/storage/v1/object/public/kadi/kadi/h1/1-a%20b.jpg")


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class AnzishaTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("m", password="nenosiri-zuri-123", is_staff=True))
        self.data = {"jina": "Harusi ya Majaribio", "mwenye_harusi": "Bwana Harusi", "familia": "",
                     "tarehe_mwisho": "2026-11-30", "malipo": "M-Pesa 0711 000 000"}

    def test_fomu_inaonekana_na_inaanzisha(self):
        r = self.client.get(reverse("wageni"))
        self.assertContains(r, "Anzisha harusi")
        r = self.client.post(reverse("dashibodi"), self.data)
        self.assertRedirects(r, reverse("dashibodi"))
        h = Harusi.objects.get()
        self.assertEqual(h.mwenye_harusi, "Bwana Harusi")
        self.assertTrue(h.kadi_template.name)

    def test_kosa_la_storage_linaonyeshwa(self):
        with mock.patch("django.db.models.fields.files.FieldFile.save", side_effect=RuntimeError("NoSuchBucket: kadi")):
            r = self.client.post(reverse("dashibodi"), self.data)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "NoSuchBucket")
        self.assertContains(r, "Tengeneza bucket")
        self.assertFalse(Harusi.objects.exists())


@override_settings(WHATSAPP={**settings.WHATSAPP, "BACKEND": "baileys"})
class BaileysTests(Msingi):
    def setUp(self):
        super().setUp()
        self.m = self.mgeni("Neema Mollel", "0711000001", tumwa=False)

    def test_kadi_inaingia_foleni_bila_kutia_alama(self):
        u = huduma.tuma_kadi(self.m)
        self.m.refresh_from_db()
        self.assertEqual(u.hali, "kwenye_foleni")
        self.assertEqual(u.simu, "255711000001")
        self.assertIn("Neema Mollel", u.maandishi)
        self.assertIn("30.11.2026", u.maandishi)
        self.assertTrue(u.picha_url.startswith("http"))
        self.assertIsNone(self.m.kadi_imetumwa)  # worker ataweka baada ya kutuma kweli
        # kubofya tena hakuweki kadi ya pili kwenye foleni
        self.assertEqual(huduma.tuma_kadi(self.m).pk, u.pk)
        self.assertEqual(Ujumbe.objects.filter(mgeni=self.m).count(), 1)

    def test_maandishi_yanatofautiana(self):
        from . import jumbe

        params = ["Asha", "Richard", "30.11.2026", "M-Pesa 0711 000 000"]
        matoleo = {jumbe.tunga("kikumbusho", params) for _ in range(40)}
        self.assertGreater(len(matoleo), 5)
        for t in matoleo:
            self.assertIn("Asha", t)
            self.assertIn("ACHA", t)
            self.assertNotIn("http", t)  # hakuna link: zinaongeza alama ya spam
        self.assertIn("60,000", jumbe.tunga("kikumbusho_salio", ["A", "40,000", "R", "60,000", "30.11.2026", "M"]))

    def test_kikumbusho_hakirudiwi_kikiwa_bado_foleni(self):
        self.m.kadi_imetumwa = saa(9, date(2026, 11, 20))
        self.m.save()
        with mock.patch("django.utils.timezone.now", return_value=saa(9)):
            self.assertEqual(huduma.tuma_vikumbusho(self.h, sasa=saa(9)).vimetumwa, 1)
        with mock.patch("django.utils.timezone.now", return_value=saa(9, date(2026, 11, 26))):
            r = huduma.tuma_vikumbusho(self.h, sasa=saa(9, date(2026, 11, 26)))
        self.assertEqual(r.vimetumwa, 0)  # cha jana bado hakijatumwa (worker ilikuwa imezimwa)
        self.assertEqual(Ujumbe.objects.filter(mgeni=self.m, aina="kikumbusho").count(), 1)

    def test_afya(self):
        r = self.client.get(reverse("afya"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["whatsapp"], "baileys")
        self.assertFalse(r.json()["worker_hewani"])

    def test_ukurasa_wa_whatsapp(self):
        from .models import WhatsAppHali

        self.client.force_login(User.objects.create_user("w", password="nenosiri-zuri-123", is_staff=True))
        h = WhatsAppHali.pata(self.h)
        h.hali, h.qr, h.inahitajika = "inasubiri_qr", "2@abc,def", True
        h.mapigo = timezone_now()
        h.save()
        r = self.client.get(reverse("whatsapp"))
        self.assertContains(r, 'data-qr="2@abc,def"')
        self.assertEqual(self.client.get(reverse("whatsapp"), {"json": 1}).json()["hali"], "inasubiri_qr")
        huduma.tuma_kadi(self.m)
        self.client.post(reverse("whatsapp"), {"kitendo": "sitisha"})
        self.assertTrue(WhatsAppHali.pata(self.h).imesitishwa)
        self.client.post(reverse("whatsapp"), {"kitendo": "futa_foleni"})
        self.assertEqual(Ujumbe.objects.get(mgeni=self.m).hali, "imeghairiwa")
        self.client.post(reverse("whatsapp"), {"kitendo": "endelea"})
        self.assertFalse(WhatsAppHali.pata(self.h).imesitishwa)
        r = self.client.get(reverse("dashibodi"))
        self.assertEqual(r.status_code, 200)


def timezone_now():
    from django.utils import timezone

    return timezone.now()


class MipangilioTests(Msingi):
    def setUp(self):
        super().setUp()
        self.client.force_login(User.objects.create_user("p", password="nenosiri-zuri-123", is_staff=True))

    def test_sehemu_zote_zinafunguka(self):
        for s in ("harusi", "kadi", "ujumbe"):
            r = self.client.get(reverse("mipangilio"), {"sehemu": s})
            self.assertEqual(r.status_code, 200, s)
        self.assertContains(self.client.get(reverse("mipangilio"), {"sehemu": "kadi"}), 'name="jina_fonti"')
        self.assertEqual(self.client.get(reverse("password_change")).status_code, 200)

    def test_kubadili_muonekano_wa_kadi(self):
        m = self.mgeni("Asha Said", "0711000002", tumwa=False)
        from .kadi import tengeneza_kadi

        tengeneza_kadi(m)
        u = Ujumbe.objects.create(mgeni=m, aina="kadi", hali="kwenye_foleni")
        r = self.client.post(reverse("mipangilio"), {
            "sehemu": "kadi", "jina_fonti": "Cinzel-Bold.ttf", "jina_ukubwa": 36, "jina_rangi": "#7A5A12",
            "jina_x": "0.5", "jina_y": "0.46", "jina_upana_max": "0.7", "tengeneza_upya": "on",
        })
        self.assertEqual(r.status_code, 302)
        self.h.refresh_from_db()
        m.refresh_from_db()
        u.refresh_from_db()
        self.assertEqual((self.h.jina_fonti, self.h.jina_ukubwa, self.h.jina_rangi), ("Cinzel-Bold.ttf", 36, "#7a5a12"))
        self.assertFalse(m.kadi)  # itatengenezwa upya ikitumwa
        self.assertEqual(u.hali, "imeghairiwa")
        # kadi mpya inatengenezwa kwa fonti mpya bila kosa
        tengeneza_kadi(m)
        self.assertTrue(m.kadi)

    def test_thamani_mbaya_inakataliwa(self):
        r = self.client.post(reverse("mipangilio"), {
            "sehemu": "kadi", "jina_fonti": "Cinzel-Bold.ttf", "jina_ukubwa": 36, "jina_rangi": "nyekundu",
            "jina_x": "2", "jina_y": "0.46", "jina_upana_max": "0.7",
        })
        self.assertEqual(r.status_code, 200)
        self.h.refresh_from_db()
        self.assertNotEqual(self.h.jina_fonti, "Cinzel-Bold.ttf")

    def test_harusi_na_ujumbe(self):
        r = self.client.post(reverse("mipangilio"), {
            "sehemu": "harusi", "jina": "Harusi Mpya", "mwenye_harusi": "Richard", "familia": "",
            "tarehe_mwisho": "2026-12-05", "maelekezo_malipo": "M-Pesa 0711 000 000",
        })
        self.assertEqual(r.status_code, 302)
        r = self.client.post(reverse("mipangilio"), {"sehemu": "ujumbe", "vikumbusho_kwa_siku": 0, "vikumbusho_jumla_max": 2})
        self.h.refresh_from_db()
        self.assertEqual((self.h.jina, self.h.vikumbusho_kwa_siku, self.h.vikumbusho_vimewashwa), ("Harusi Mpya", 0, False))

    def test_fomu_ya_mchango_ina_orodha_ya_kutafuta(self):
        self.mgeni("Asha Said", "0711000002")
        r = self.client.get(reverse("mchango_mpya"))
        self.assertContains(r, 'id="orodha"')
        self.assertContains(r, "Asha Said")

    def test_chagua_wote_wa_kichujio(self):
        for i in range(3):
            self.mgeni(f"M{i}", f"071100001{i}", tumwa=False)
        r = self.client.post(reverse("wageni_kitendo"), {"kitendo": "alama_imetumwa", "wote_wa_kichujio": "1", "hali": "hawajatumiwa"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.h.wageni.filter(kadi_imetumwa__isnull=True).count(), 0)


@override_settings(WHATSAPP={**settings.WHATSAPP, "BACKEND": "baileys"})
class UjumbeWaMtumiajiTests(Msingi):
    def setUp(self):
        super().setUp()
        self.client.force_login(User.objects.create_user("u", password="nenosiri-zuri-123", is_staff=True))
        self.hajalipa = self.mgeni("Asha Said", "0711000001")
        self.sehemu = self.mgeni("Juma Ali", "0711000002", ahadi=100_000)
        Mchango.objects.create(mgeni=self.sehemu, kiasi=40_000)

    def test_ujumbe_wa_mipangilio_unatumika(self):
        self.h.ujumbe_kikumbusho = "Salaam {jina}, tunakusubiri kabla ya {tarehe}. Malipo: {malipo}"
        self.h.ujumbe_salio = "Ndugu {jina}, salio lako ni TSh {salio}."
        self.h.save()
        with mock.patch("django.utils.timezone.now", return_value=saa(9)):
            huduma.tuma_vikumbusho(self.h, sasa=saa(9))
        a = Ujumbe.objects.get(mgeni=self.hajalipa).maandishi
        j = Ujumbe.objects.get(mgeni=self.sehemu).maandishi
        self.assertTrue(a.startswith("Salaam Asha Said, tunakusubiri kabla ya 30.11.2026. Malipo: M-Pesa 0754 000 000"))
        self.assertIn("ACHA", a)  # kinga inaongezwa yenyewe
        self.assertTrue(j.startswith("Ndugu Juma Ali, salio lako ni TSh 60,000."))

    def test_matoleo_yanapokezana(self):
        from . import jumbe

        t = "Habari {jina} A\n---\nSalaam {jina} B\n---\nShikamoo {jina} C"
        matokeo = {jumbe.tunga("kikumbusho", ["X", "R", "1.1", "M"], t).split("\n")[0] for _ in range(60)}
        self.assertEqual(matokeo, {"Habari X A", "Salaam X B", "Shikamoo X C"})

    def test_ukurasa_wa_kumbusha(self):
        r = self.client.get(reverse("kumbusha"))
        self.assertContains(r, "Hawajachangia")
        self.assertContains(r, 'name="maandishi"')
        with mock.patch("django.utils.timezone.now", return_value=saa(10)):
            r = self.client.post(reverse("kumbusha"), {
                "kundi": "hawajachangia", "maandishi": "Habari {jina}, karibu uchangie. Jibu ACHA kusitisha.", "hifadhi": "on",
            })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Ujumbe.objects.filter(aina="kikumbusho").count(), 1)  # kundi moja tu
        u = Ujumbe.objects.get(mgeni=self.hajalipa)
        self.assertEqual(u.maandishi, "Habari Asha Said, karibu uchangie. Jibu ACHA kusitisha.")
        self.h.refresh_from_db()
        self.assertEqual(self.h.ujumbe_kikumbusho, "Habari {jina}, karibu uchangie. Jibu ACHA kusitisha.")

    def test_usiku_unawekwa_foleni(self):
        with mock.patch("django.utils.timezone.now", return_value=saa(22)):
            r = self.client.post(reverse("kumbusha"), {"kundi": "wana_salio", "maandishi": "Salio {salio}"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Ujumbe.objects.get(mgeni=self.sehemu).hali, "kwenye_foleni")

    def test_kishika_kisichojulikana_kinakataliwa(self):
        r = self.client.post(reverse("kumbusha"), {"kundi": "hawajachangia", "maandishi": "Habari {jina}, salio {salio}"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Hivi havijulikani")
        self.assertFalse(Ujumbe.objects.exists())

    def test_mipangilio_ya_ujumbe(self):
        r = self.client.get(reverse("mipangilio"), {"sehemu": "ujumbe"})
        self.assertContains(r, "Kikumbusho: hawajachangia")
        r = self.client.post(reverse("mipangilio"), {
            "sehemu": "ujumbe", "vikumbusho_vimewashwa": "on", "vikumbusho_kwa_siku": 1, "vikumbusho_jumla_max": 4,
            "ujumbe_kadi": "Karibu {jina}", "ujumbe_kikumbusho": "", "ujumbe_salio": "", "ujumbe_shukrani": "Asante {jina} kwa {kiasi}",
        })
        self.assertEqual(r.status_code, 302)
        self.h.refresh_from_db()
        self.assertEqual(self.h.ujumbe_kadi, "Karibu {jina}")
        m = self.mgeni("Neema", "0711000009", tumwa=False)
        self.assertEqual(huduma.tuma_kadi(m).maandishi, "Karibu Neema")
        r = self.client.post(reverse("mipangilio"), {
            "sehemu": "ujumbe", "vikumbusho_kwa_siku": 1, "vikumbusho_jumla_max": 4, "ujumbe_kadi": "Karibu {salio}",
        })
        self.assertContains(r, "Hivi havijulikani")


@override_settings(WHATSAPP={**settings.WHATSAPP, "BACKEND": "baileys"})
class JaribioLaHarakaTests(Msingi):
    def setUp(self):
        super().setUp()
        self.client.force_login(User.objects.create_user("j", password="nenosiri-zuri-123", is_staff=True))
        self.m = self.mgeni("Mimi Mwenyewe", "0711000001", tumwa=False)

    def test_kadi_iliyo_foleni_inapelekwa_mbele(self):
        u = huduma.tuma_kadi(self.m)  # iko foleni, inasubiri asubuhi
        r = self.client.post(reverse("mgeni_kitendo", args=[self.m.pk]), {"kitendo": "jaribio_sasa"}, follow=True)
        self.assertContains(r, "mbele ya foleni")
        u.refresh_from_db()
        self.assertTrue(u.haraka)
        self.assertEqual(Ujumbe.objects.filter(mgeni=self.m).count(), 1)

    def test_majaribio_3_kwa_siku(self):
        for _ in range(3):
            u, sababu = huduma.tuma_jaribio_sasa(self.m)
            self.assertEqual(sababu, "")
            u.hali = "umetumwa"
            u.save()
        u, sababu = huduma.tuma_jaribio_sasa(self.m)
        self.assertIsNone(u)
        self.assertIn("majaribio 3", sababu)

    def test_ukurasa_wa_mgeni_una_kitufe(self):
        self.assertContains(self.client.get(reverse("mgeni", args=[self.m.pk])), "Tuma sasa hivi (jaribio)")


@override_settings(WHATSAPP={**settings.WHATSAPP, "BACKEND": "baileys"})
class UjumbeWaKadiTests(Msingi):
    def test_ujumbe_wa_familia_na_jina_kwa_herufi_kubwa(self):
        import importlib

        mig = importlib.import_module("michango.migrations.0006_ujumbe_wa_kadi")
        self.h.ujumbe_kadi = mig.UJUMBE_WA_KADI
        self.h.save()
        m = self.mgeni("Abeid Karata", "0711000001", tumwa=False)
        t = huduma.tuma_kadi(m).maandishi
        self.assertTrue(t.startswith("HABARI ZA LEO, ABEID KARATA!\n\nTunayo furaha kukujulisha kuhusu maandalizi ya harusi ya ndugu yetu Richard Ngelula."))
        self.assertIn("kabla ya tarehe 30.11.2026.", t)
        self.assertIn("📱 M-PESA\nNamba: 0767753553\nJina: Richard Ngelula", t)
        self.assertIn("📱 AIRTEL MONEY\nNamba: 0681965636", t)
        self.assertTrue(t.endswith("ASANTE SANA KWA KUWA SEHEMU YA FURAHA YETU!"))
        self.assertNotIn("{", t)
        self.assertLess(len(t), 1024)  # kikomo cha maelezo ya picha WhatsApp

    def test_kishika_JINA_kinakubaliwa_na_kikomo_cha_urefu(self):
        from .forms import _kagua_maandishi

        self.assertEqual(_kagua_maandishi("Habari {JINA}", "kikumbusho"), "Habari {JINA}")
        from django import forms as djforms

        with self.assertRaises(djforms.ValidationError):
            _kagua_maandishi("x" * 1200, "kadi")


@override_settings(WHATSAPP={**settings.WHATSAPP, "BACKEND": "baileys"})
class VikumbushoVyaFamiliaTests(Msingi):
    def test_matoleo_matatu_yanapokezana(self):
        import importlib

        from .forms import _kagua_maandishi

        mig = importlib.import_module("michango.migrations.0007_vikumbusho_vya_familia")
        maandishi = "\n---\n".join(mig.MATOLEO)
        _kagua_maandishi(maandishi, "kikumbusho")  # hakuna kishika kisichojulikana
        self.h.ujumbe_kikumbusho = maandishi
        self.h.save()
        m = self.mgeni("Abeid Karata", "0711000001")
        mwanzo = set()
        for _ in range(40):
            t = huduma.tuma_kikumbusho(m).maandishi
            mwanzo.add(t.split("\n")[0])
            self.assertIn("Richard Ngelula", t)
            self.assertIn("30.11.2026", t)
            self.assertIn("0767753553", t)
            self.assertTrue(t.endswith("(Jibu ACHA kama hutaki kupokea vikumbusho.)"))
            self.assertNotIn("{", t)
        self.assertEqual(mwanzo, {"HABARI ZA LEO, ABEID KARATA!", "SALAAM ABEID KARATA,", "HABARI YAKO, ABEID KARATA!"})


class OrodhaNaPdfTests(Msingi):
    def setUp(self):
        super().setUp()
        self.client.force_login(User.objects.create_user("o", password="nenosiri-zuri-123", is_staff=True))
        self.a = self.mgeni("Asha Said", "0711000001", ahadi=100_000)
        Mchango.objects.create(mgeni=self.a, kiasi=40_000)
        self.b = self.mgeni("Baraka Mwita", "")
        self.c = self.mgeni("Chausiku Juma", "")

    def test_pdf_za_vichujio(self):
        for k in ("wamechangia", "hawajachangia", "wana_salio", "bila_simu", "wote", "hakuna-kama-hiki"):
            r = self.client.get(reverse("wageni_pdf"), {"hali": k})
            self.assertEqual(r.status_code, 200, k)
            self.assertEqual(r["Content-Type"], "application/pdf")
            self.assertTrue(r.content.startswith(b"%PDF"), k)
            self.assertIn("attachment", r["Content-Disposition"])

    def test_pdf_ndefu_kurasa_nyingi(self):
        for i in range(60):
            m = self.mgeni(f"Mgeni Namba {i}", f"07120{i:05d}")
            Mchango.objects.create(mgeni=m, kiasi=10_000 + i)
        r = self.client.get(reverse("wageni_pdf"), {"hali": "wamechangia"})
        self.assertEqual(r.status_code, 200)
        self.assertGreater(r.content.count(b"/Type /Page\n") + r.content.count(b"/Type /Page "), 1)

    def test_maandishi_ya_kunakili(self):
        t = huduma.maandishi_ya_orodha(self.h, "bila_simu", list(self.h.wageni.na_jumla().filter(simu="").order_by("jina")))
        self.assertTrue(t.startswith("*WAGENI AMBAO HATUNA NAMBA ZAO*"))
        self.assertIn("1. Baraka Mwita\n2. Chausiku Juma", t)
        t = huduma.maandishi_ya_orodha(self.h, "wamechangia", list(self.h.wageni.na_jumla().filter(jumla_iliyotolewa__gt=0)))
        self.assertIn("1. Asha Said – TSh 40,000", t)
        self.assertIn("*Jumla: TSh 40,000*", t)
        self.assertNotIn("0711", t)  # namba za watu hazibandikwi kwenye group

    def test_ukurasa_wa_bila_namba_na_kuweka_namba(self):
        r = self.client.get(reverse("bila_namba"))
        self.assertContains(r, "Wageni 2 hawana namba")
        self.assertContains(r, 'data-nakili="#orodha-ya-kunakili"')
        r = self.client.post(reverse("bila_namba"), {"mgeni": self.b.pk, "simu": "0754 123 456"}, follow=True)
        self.assertContains(r, "imehifadhiwa")
        self.b.refresh_from_db()
        self.assertEqual(self.b.simu, "255754123456")
        r = self.client.post(reverse("bila_namba"), {"mgeni": self.c.pk, "simu": "0711000001"}, follow=True)
        self.assertContains(r, "tayari ni ya Asha Said")
        self.c.refresh_from_db()
        self.assertEqual(self.c.simu, "")

    def test_kurasa_zina_vitufe(self):
        r = self.client.get(reverse("wageni"), {"hali": "wamechangia"})
        self.assertContains(r, "Nakili orodha kwa WhatsApp")
        self.assertContains(r, "Pakua PDF")
        self.assertContains(r, "hawana namba ya simu")
        self.assertContains(self.client.get(reverse("dashibodi")), "Waliochangia (PDF)")


@override_settings(WHATSAPP={**settings.WHATSAPP, "BACKEND": "baileys"})
class UjumbeWaSalioTests(Msingi):
    def test_ujumbe_wa_salio_wa_familia(self):
        import importlib

        from .forms import _kagua_maandishi

        mig = importlib.import_module("michango.migrations.0009_ujumbe_wa_salio")
        _kagua_maandishi(mig.UJUMBE_WA_SALIO, "kikumbusho_salio")
        self.h.ujumbe_salio = mig.UJUMBE_WA_SALIO
        self.h.maelekezo_malipo = "📱 M-PESA\nNamba: 0711000000\nJina: Familia"
        self.h.save()
        m = self.mgeni("Juma Ali", "0711000002", ahadi=100_000)
        Mchango.objects.create(mgeni=m, kiasi=40_000)
        t = huduma.tuma_kikumbusho(m).maandishi
        self.assertTrue(t.startswith("HABARI YAKO JUMA ALI!\n\nTunapenda kukushukuru kwa mchango wako wa TSh 40,000 kwa ajili ya harusi ya ndugu yetu Richard Ngelula."))
        self.assertIn("salio la ahadi yako ni TSh 60,000, ambalo tunaomba likamilishwe kabla ya tarehe 30.11.2026.", t)
        self.assertIn("NAMBA ZA MALIPO:\n\n📱 M-PESA\nNamba: 0711000000\nJina: Familia\n\n", t)
        self.assertIn("Asante sana, Mungu akubariki!\n(Jibu ACHA kama hutaki kupokea vikumbusho.)", t)

    def test_malipo_ya_mistari_kwenye_mipangilio(self):
        self.client.force_login(User.objects.create_user("s", password="nenosiri-zuri-123", is_staff=True))
        r = self.client.post(reverse("mipangilio"), {
            "sehemu": "harusi", "jina": "H", "mwenye_harusi": "Richard Ngelula", "familia": "", "tarehe_mwisho": "2026-11-30",
            "maelekezo_malipo": "📱 M-PESA\r\nNamba: 0767753553\r\nJina: Richard Ngelula",
        })
        self.assertEqual(r.status_code, 302)
        self.h.refresh_from_db()
        self.assertEqual(self.h.maelekezo_malipo, "📱 M-PESA\nNamba: 0767753553\nJina: Richard Ngelula")


class NambaZaMalipoTests(TestCase):
    def test_namba_mbili_kwenye_migration(self):
        import importlib

        mig = importlib.import_module("michango.migrations.0009_ujumbe_wa_salio")
        self.assertIn("0767753553", mig.MALIPO)
        self.assertIn("0681965636", mig.MALIPO)

    def test_ujumbe_wa_kawaida_na_malipo_ya_mistari(self):
        from . import jumbe

        t = jumbe.tunga("kikumbusho", ["A", "R", "30.11.2026", "📱 M-PESA\nNamba: 1\n\n📱 AIRTEL\nNamba: 2"])
        self.assertIn("Malipo:\n📱 M-PESA\nNamba: 1\n\n📱 AIRTEL\nNamba: 2", t)
        self.assertIn("Malipo: M-Pesa 1", jumbe.tunga("kikumbusho", ["A", "R", "30.11.2026", "M-Pesa 1"]))


class MifanoYaUjumbeTests(TestCase):
    def test_mifano_ina_vishika_halali_tu(self):
        from . import jumbe

        for k, t in jumbe.MFANO.items():
            self.assertEqual(jumbe.vishika_visivyojulikana(t, k), [], k)
            self.assertNotIn("_malipo", t)


@override_settings(WHATSAPP={**settings.WHATSAPP, "BACKEND": "baileys"})
class NambaMpyaTests(Msingi):
    def setUp(self):
        super().setUp()
        self.client.force_login(User.objects.create_user("w2", password="nenosiri-zuri-123", is_staff=True))

    def test_kuunganisha_namba_nyingine(self):
        from .models import WhatsAppAuth, WhatsAppHali

        h = WhatsAppHali.pata(self.h)
        WhatsAppAuth.objects.create(jina=f"{h.kiambishi}creds", data="{}")
        WhatsAppAuth.objects.create(jina="s999:creds", data="{}")  # session ya tukio lingine ibaki
        h.hali, h.namba = "imeunganishwa", "+255700000000"
        h.save()
        r = self.client.post(reverse("whatsapp"), {"kitendo": "namba_mpya", "pairing_namba": "0711 000 009"}, follow=True)
        self.assertContains(r, "code ya kuunganisha")
        h.refresh_from_db()
        self.assertTrue(h.anza_upya)
        self.assertEqual(h.pairing_namba, "255711000009")
        self.assertEqual((h.hali, h.namba), ("inaunganisha", ""))
        self.assertTrue(h.inahitajika)
        self.assertEqual(list(WhatsAppAuth.objects.values_list("jina", flat=True)), ["s999:creds"])
        r = self.client.post(reverse("whatsapp"), {"kitendo": "namba_mpya", "pairing_namba": "0711"}, follow=True)
        self.assertContains(r, "Namba si kamili")

    def test_kasi_ya_kutuma(self):
        from .models import WhatsAppHali

        self.client.post(reverse("whatsapp"), {"kitendo": "vikomo", "kikomo_saa": "10", "kikomo_siku": "20"})
        h = WhatsAppHali.pata(self.h)
        self.assertEqual((h.kikomo_saa, h.kikomo_siku), (10, 20))
        self.client.post(reverse("whatsapp"), {"kitendo": "vikomo", "kikomo_saa": "999", "kikomo_siku": "1"})
        h.refresh_from_db()
        self.assertEqual((h.kikomo_saa, h.kikomo_siku), (30, 5))  # vinabanwa ndani ya mipaka salama
        r = self.client.get(reverse("whatsapp"))
        self.assertContains(r, "Unganisha namba nyingine")
        self.assertContains(r, "Kasi ya kutuma")


class IngizaNambaMpyaTests(Msingi):
    def test_mgeni_bila_namba_anaongezewa_namba(self):
        m = self.mgeni("Juma Mfano", "")
        r = ingiza_csv(self.h, "jina,simu\nJuma Mfano,+1 555 000 0001\nAsha Mfano,0711000099\n".encode())
        self.assertEqual((r.wapya, r.wamesasishwa), (1, 1))
        m.refresh_from_db()
        self.assertEqual(m.simu, "15550000001")
        self.assertEqual(self.h.wageni.filter(jina="Juma Mfano").count(), 1)
