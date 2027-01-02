"""Kurasa za wateja: kujisajili, matukio yangu, tukio jipya na malipo ya kifurushi."""
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import malipo as malipo_huduma
from .anzisha import anzisha_harusi
from .forms import JisajiliForm, TukioJipyaForm
from .models import Harusi, Kifurushi, Malipo, Mwanakamati
from .pesapal import Pesapal, PesapalError
from .views import harusi_au_setup

log = logging.getLogger("michango")


def jisajili(request):
    if request.user.is_authenticated:
        return redirect("matukio")
    if request.method == "POST":
        form = JisajiliForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            sehemu = d["jina"].strip().split(" ", 1)
            user = get_user_model().objects.create_user(
                username=d["simu"], password=d["nenosiri"], email=d["email"],
                first_name=sehemu[0][:150], last_name=(sehemu[1] if len(sehemu) > 1 else "")[:150],
            )
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, "Karibu! Sasa unda tukio lako la kwanza.")
            return redirect("tukio_jipya")
    else:
        form = JisajiliForm()
    return render(request, "michango/jisajili.html", {"form": form})


@login_required
def matukio(request):
    qs = Harusi.objects.za(request.user).select_related("kifurushi").order_by("-created")
    return render(request, "michango/matukio.html", {
        "matukio": qs, "la_sasa": request.session.get("tukio_id"),
    })


@require_POST
@login_required
def tukio_chagua(request, pk):
    h = get_object_or_404(Harusi.objects.za(request.user), pk=pk)
    request.session["tukio_id"] = h.pk
    return redirect("dashibodi")


@login_required
def tukio_jipya(request):
    kosa = ""
    if request.method == "POST":
        form = TukioJipyaForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            try:
                with transaction.atomic():
                    h = anzisha_harusi(
                        jina=d["jina"], mwenye_harusi=d["mwenye_harusi"], familia=d["familia"],
                        tarehe_mwisho=d["tarehe_mwisho"], malipo=d["malipo"],
                    )
                    h.aina, h.mmiliki, h.hali = d["aina"], request.user, "rasimu"
                    h.save(update_fields=["aina", "mmiliki", "hali"])
                    Mwanakamati.objects.create(harusi=h, mtumiaji=request.user, nafasi="mwenyekiti")
            except Exception as e:
                log.exception("Kuunda tukio kumeshindwa")
                kosa = f"Imeshindwa kuunda tukio ({type(e).__name__}). Jaribu tena baadaye."
            else:
                request.session["tukio_id"] = h.pk
                messages.success(
                    request,
                    f"Tukio limeundwa. Unaweza kujaribu na wageni {Harusi.RASIMU_WAGENI_MAX}; lipa kifurushi ili kutuma kwa WhatsApp.",
                )
                return redirect("dashibodi")
    else:
        form = TukioJipyaForm()
    return render(request, "michango/tukio_jipya.html", {"form": form, "kosa": kosa})


@harusi_au_setup
def lipa(request, harusi):
    vifurushi = list(Kifurushi.objects.filter(ipo_hai=True))
    pesapal = Pesapal()
    if request.method == "POST":
        k = get_object_or_404(Kifurushi, pk=request.POST.get("kifurushi"), ipo_hai=True)
        if harusi.bila_vikomo:
            messages.info(request, "Tukio hili halihitaji kifurushi.")
            return redirect("dashibodi")
        if k.wageni_max < harusi.wageni.count():
            messages.error(request, f"Una wageni {harusi.wageni.count()}; kifurushi cha {k.jina} kinaruhusu {k.wageni_max}.")
            return redirect("lipa")
        if not pesapal.imewekwa:
            messages.error(request, "Malipo ya mtandaoni bado hayajawekwa kwenye mfumo. Wasiliana na JamiiTek.")
            return redirect("lipa")
        try:
            m = malipo_huduma.anzisha(
                harusi, k, request.user,
                callback_url=settings.SITE_URL + reverse("pesapal_rudi"),
                ipn_url=settings.SITE_URL + reverse("pesapal_ipn"),
            )
        except PesapalError as e:
            log.warning("Pesapal: %s", e)
            messages.error(request, "Imeshindwa kufungua ukurasa wa malipo. Jaribu tena baada ya dakika chache.")
            return redirect("lipa")
        return redirect(m.redirect_url)
    return render(request, "michango/lipa.html", {
        "harusi": harusi, "vifurushi": vifurushi, "pesapal_iko": pesapal.imewekwa,
        "malipo": harusi.malipo.select_related("kifurushi")[:10], "wageni": harusi.wageni.count(),
    })


def _malipo_ya_ombi(request):
    ref = request.GET.get("OrderMerchantReference") or request.POST.get("OrderMerchantReference") or ""
    tid = request.GET.get("OrderTrackingId") or request.POST.get("OrderTrackingId") or ""
    m = Malipo.objects.filter(kumbukumbu=ref).first() if ref else None
    if m is None and tid:
        m = Malipo.objects.filter(order_tracking_id=tid).first()
    if m and tid and m.order_tracking_id and m.order_tracking_id != tid:
        return None  # tracking id hailingani na tuliyopewa na Pesapal
    return m, tid, ref


@login_required
def pesapal_rudi(request):
    """Pesapal inamrudisha mteja hapa baada ya kulipa."""
    pata = _malipo_ya_ombi(request)
    m = pata[0] if pata else None
    if not m or not Harusi.objects.za(request.user).filter(pk=m.harusi_id).exists():
        messages.error(request, "Malipo hayakupatikana.")
        return redirect("matukio")
    try:
        m = malipo_huduma.thibitisha(m)
    except Exception:
        log.exception("Kuthibitisha malipo %s kumeshindwa", m.kumbukumbu)
    request.session["tukio_id"] = m.harusi_id
    if m.hali == "imekamilika":
        h = m.harusi
        h.refresh_from_db()
        messages.success(request, f"Asante! Malipo yamepokelewa. Tukio liko hai mpaka {h.inaisha_tarehe:%d.%m.%Y}.")
        return redirect("dashibodi")
    if m.hali == "inasubiri":
        messages.info(request, "Malipo bado yanathibitishwa. Tukio litafunguka lenyewe yakikamilika.")
    else:
        messages.error(request, f"Malipo hayakukamilika ({m.get_hali_display()}). Jaribu tena.")
    return redirect("lipa")


@csrf_exempt
def pesapal_ipn(request):
    """Taarifa kutoka Pesapal (IPN). Hatuamini ombi lenyewe: tunauliza Pesapal hali halisi."""
    pata = _malipo_ya_ombi(request)
    m, tid, ref = pata if pata else (None, "", "")
    jibu = {"orderNotificationType": "IPNCHANGE", "orderTrackingId": tid, "orderMerchantReference": ref}
    if not m:
        return JsonResponse({**jibu, "status": 500})
    try:
        malipo_huduma.thibitisha(m)
    except Exception:
        log.exception("IPN ya malipo %s imeshindwa", m.kumbukumbu)
        return JsonResponse({**jibu, "status": 500})
    return JsonResponse({**jibu, "status": 200})
