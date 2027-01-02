"""Kuingia kwa namba ya simu kwa muundo wowote (0754..., +255754..., 754...)."""
from django.contrib.auth.backends import ModelBackend

from .models import safisha_simu


class SimuBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or not any(c.isdigit() for c in username) or any(c.isalpha() for c in username):
            return None
        simu = safisha_simu(username)
        if not simu or simu == username:
            return None
        return super().authenticate(request, username=simu, password=password, **kwargs)
