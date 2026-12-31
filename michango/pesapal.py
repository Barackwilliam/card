"""Pesapal API 3.0: malipo ya vifurushi vya matukio.

Imenakiliwa kutoka JamiiTek (apps/pesapal_client.py) na kurahisishwa.
Pesa za michango ya wageni HAZIPITI hapa; ni ada ya kifurushi tu.

Env: PESAPAL_CONSUMER_KEY, PESAPAL_CONSUMER_SECRET, PESAPAL_ENV (sandbox|live),
     PESAPAL_IPN_ID (hiari: ikikosekana, IPN inasajiliwa yenyewe na kuwekwa cache).
"""
import hashlib
import logging

import requests
from django.conf import settings
from django.core.cache import cache

log = logging.getLogger("michango.pesapal")

TIMEOUT = 30

# status_code ya Pesapal -> hali ya Malipo
HALI_ZA_PESAPAL = {0: "batili", 1: "imekamilika", 2: "imeshindwa", 3: "imerudishwa"}


class PesapalError(Exception):
    pass


class Pesapal:
    def __init__(self):
        self.key = settings.PESAPAL["CONSUMER_KEY"]
        self.secret = settings.PESAPAL["CONSUMER_SECRET"]
        self.env = (settings.PESAPAL["ENV"] or "sandbox").lower()
        self.base = "https://pay.pesapal.com/v3" if self.env == "live" else "https://cybqa.pesapal.com/pesapalv3"

    @property
    def imewekwa(self) -> bool:
        return bool(self.key and self.secret)

    def _jibu(self, r, url):
        try:
            data = r.json()
        except ValueError as e:
            raise PesapalError(f"Jibu si JSON kutoka {url}: HTTP {r.status_code}") from e
        err = data.get("error") if isinstance(data, dict) else None
        if err and (err.get("code") or err.get("message")):
            raise PesapalError(f"Pesapal: {err.get('message') or err.get('code')}")
        if r.status_code >= 400:
            raise PesapalError(f"Pesapal HTTP {r.status_code}")
        return data

    def _ombi(self, method, path, token=None, **kw):
        url = f"{self.base}{path}"
        h = {"Accept": "application/json", "Content-Type": "application/json"}
        if token:
            h["Authorization"] = f"Bearer {token}"
        try:
            r = requests.request(method, url, headers=h, timeout=TIMEOUT, **kw)
        except requests.RequestException as e:
            raise PesapalError(f"Mtandao umeshindikana: {e}") from e
        return self._jibu(r, url)

    def token(self) -> str:
        if not self.imewekwa:
            raise PesapalError("PESAPAL_CONSUMER_KEY na PESAPAL_CONSUMER_SECRET hazijawekwa.")
        ck = f"pesapal_token:{self.env}"
        t = cache.get(ck)
        if t:
            return t
        data = self._ombi("POST", "/api/Auth/RequestToken", json={"consumer_key": self.key, "consumer_secret": self.secret})
        t = data.get("token")
        if not t:
            raise PesapalError("Pesapal haikutoa token.")
        cache.set(ck, t, 240)  # token inaisha baada ya dakika 5
        return t

    def ipn_id(self, ipn_url: str) -> str:
        if settings.PESAPAL["IPN_ID"]:
            return settings.PESAPAL["IPN_ID"]
        ck = f"pesapal_ipn:{self.env}:{hashlib.md5(ipn_url.encode()).hexdigest()[:8]}"
        i = cache.get(ck)
        if i:
            return i
        data = self._ombi("POST", "/api/URLSetup/RegisterIPN", token=self.token(),
                          json={"url": ipn_url, "ipn_notification_type": "GET"})
        i = data.get("ipn_id")
        if not i:
            raise PesapalError("Kusajili IPN kumeshindikana.")
        cache.set(ck, i, 60 * 60 * 24 * 30)
        return i

    def agiza(self, *, kumbukumbu, kiasi, sarafu, maelezo, callback_url, ipn_url, email="", simu="", jina=""):
        billing = {}
        if email:
            billing["email_address"] = email
        if simu:
            billing["phone_number"] = simu
        if jina:
            sehemu = jina.split(" ", 1)
            billing["first_name"] = sehemu[0]
            if len(sehemu) > 1:
                billing["last_name"] = sehemu[1]
        if "email_address" not in billing and "phone_number" not in billing:
            billing["email_address"] = settings.PESAPAL["EMAIL_YA_AKIBA"]
        data = self._ombi("POST", "/api/Transactions/SubmitOrderRequest", token=self.token(), json={
            "id": kumbukumbu,
            "currency": sarafu,
            "amount": float(kiasi),
            "description": (maelezo or "Michango & Kadi")[:100],
            "callback_url": callback_url,
            "notification_id": self.ipn_id(ipn_url),
            "billing_address": billing,
        })
        if not data.get("redirect_url") or not data.get("order_tracking_id"):
            raise PesapalError("Pesapal haikutoa link ya kulipa.")
        return data

    def hali(self, order_tracking_id: str) -> dict:
        return self._ombi("GET", "/api/Transactions/GetTransactionStatus", token=self.token(),
                          params={"orderTrackingId": order_tracking_id})
