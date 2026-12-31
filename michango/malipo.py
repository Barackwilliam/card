"""Kulipia kifurushi cha tukio na kulifungua (bila msimamizi kuingilia)."""
import logging
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import Harusi, Malipo
from .pesapal import HALI_ZA_PESAPAL, Pesapal

log = logging.getLogger("michango.malipo")


def anzisha(harusi, kifurushi, user, *, callback_url, ipn_url) -> Malipo:
    """Tengeneza Malipo na uombe link ya Pesapal. Hurudisha Malipo yenye redirect_url."""
    m = Malipo.objects.create(
        harusi=harusi, kifurushi=kifurushi, mtumiaji=user, kiasi=kifurushi.bei,
        kumbukumbu=f"MK{harusi.pk}-{secrets.token_hex(5).upper()}",
    )
    data = Pesapal().agiza(
        kumbukumbu=m.kumbukumbu, kiasi=m.kiasi, sarafu=m.sarafu,
        maelezo=f"{kifurushi.jina}: {harusi.jina}", callback_url=callback_url, ipn_url=ipn_url,
        email=getattr(user, "email", "") or "", simu=user.get_username() if user.get_username().isdigit() else "",
        jina=user.get_full_name(),
    )
    m.order_tracking_id = data["order_tracking_id"]
    m.redirect_url = data["redirect_url"]
    m.save(update_fields=["order_tracking_id", "redirect_url", "updated"])
    return m


def thibitisha(malipo: Malipo) -> Malipo:
    """Uliza Pesapal hali halisi ya malipo, kisha fungua tukio kama yamekamilika."""
    if not malipo.order_tracking_id:
        return malipo
    data = Pesapal().hali(malipo.order_tracking_id)
    return weka_hali(malipo.pk, data)


@transaction.atomic
def weka_hali(malipo_id: int, data: dict) -> Malipo:
    m = Malipo.objects.select_for_update().get(pk=malipo_id)
    hali = HALI_ZA_PESAPAL.get(data.get("status_code"))
    m.raw = data
    m.njia = (data.get("payment_method") or "")[:40]
    m.confirmation_code = (data.get("confirmation_code") or "")[:60]
    ref = data.get("merchant_reference")
    if ref and ref != m.kumbukumbu:
        log.error("Malipo %s: Pesapal imerudisha merchant_reference %s", m.kumbukumbu, ref)
        hali = None
    if hali == "imekamilika":
        try:
            kiasi = float(data.get("amount") or 0)
        except (TypeError, ValueError):
            kiasi = 0
        sarafu = (data.get("currency") or "").upper()
        if kiasi + 0.5 < m.kiasi or (sarafu and sarafu != m.sarafu):
            log.error("Malipo %s: kiasi/sarafu hailingani (%s %s, tunatarajia %s %s)",
                      m.kumbukumbu, kiasi, sarafu, m.kiasi, m.sarafu)
            m.hali = "batili"
        else:
            m.hali = "imekamilika"
            m.imekamilika_at = m.imekamilika_at or timezone.now()
    elif hali:
        m.hali = hali if m.hali != "imekamilika" else m.hali
    m.save()
    if m.hali == "imekamilika" and not m.imetekelezwa:
        fungua_tukio(m)
    return m


def fungua_tukio(m: Malipo):
    """Mara moja tu kwa kila malipo (m.imetekelezwa): weka kifurushi na siku zake."""
    h = Harusi.objects.select_for_update().get(pk=m.harusi_id)
    leo = timezone.localdate()
    mwanzo = leo
    if h.hali == "imelipwa" and h.inaisha_tarehe and h.inaisha_tarehe >= leo:
        mwanzo = h.inaisha_tarehe  # anaongeza muda: siku zinaongezwa juu ya zilizobaki
    h.kifurushi = m.kifurushi
    h.hali = "imelipwa"
    h.inaisha_tarehe = mwanzo + timedelta(days=m.kifurushi.siku)
    h.save(update_fields=["kifurushi", "hali", "inaisha_tarehe"])
    m.imetekelezwa = True
    m.save(update_fields=["imetekelezwa", "updated"])
    log.info("Tukio %s limefunguliwa: %s mpaka %s", h.pk, m.kifurushi.kodi, h.inaisha_tarehe)
