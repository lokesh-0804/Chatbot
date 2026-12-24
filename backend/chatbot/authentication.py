import hashlib

from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from accounts.models import GeneratedAPIKey
from chatbot.models import SessionCredential


class WorkspacePrincipal:
    def __init__(self, credential):
        self.credential = credential
        self.pk = credential.pk
        self.is_authenticated = True
        self.is_anonymous = False


class WorkspaceTokenAuthentication(BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        api_key_header = request.headers.get("X-API-Key", "").strip()
        raw_token = api_key_header
        if not raw_token:
            header = request.headers.get("Authorization", "")
            parts = header.split()
            if not parts:
                return None
            if len(parts) != 2 or parts[0].lower() != self.keyword.lower():
                raise AuthenticationFailed("Use a valid Bearer token or X-API-Key.")
            raw_token = parts[1]

        digest = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        credential = SessionCredential.objects.filter(token_digest=digest).first()
        if credential is not None:
            return WorkspacePrincipal(credential), credential

        key_obj = (
            GeneratedAPIKey.objects.filter(key_digest=digest, is_active=True)
            .select_related("credential")
            .first()
        )
        if key_obj is not None:
            key_obj.last_used_at = timezone.now()
            key_obj.save(update_fields=["last_used_at"])
            return WorkspacePrincipal(key_obj.credential), key_obj.credential

        raise AuthenticationFailed("API key or session token is invalid or expired.")

    def authenticate_header(self, request):
        return self.keyword
