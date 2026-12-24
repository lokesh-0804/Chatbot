import hashlib
import secrets

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import GeneratedAPIKey, UserProfile
from chatbot.models import SessionCredential


def _key_data(api_key_obj, raw_key=None):
    data = {
        "id": str(api_key_obj.id),
        "name": api_key_obj.name,
        "prefix": api_key_obj.prefix,
        "is_active": api_key_obj.is_active,
        "created_at": api_key_obj.created_at.isoformat(),
        "last_used_at": api_key_obj.last_used_at.isoformat()
        if api_key_obj.last_used_at
        else None,
    }
    if raw_key is not None:
        data["api_key"] = raw_key
    return data


class APIKeyListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [AllowAny()]
        return super().get_permissions()

    def get(self, request):
        keys = GeneratedAPIKey.objects.filter(
            credential=request.auth, is_active=True
        ).order_by("-created_at")
        return Response([_key_data(k) for k in keys])

    def post(self, request):
        name = (request.data.get("name") or "Workspace API Key").strip()[:80]
        credential = request.auth
        if credential is None:
            raw_session = secrets.token_urlsafe(32)
            credential = SessionCredential.objects.create(
                token_digest=hashlib.sha256(raw_session.encode("utf-8")).hexdigest()
            )
        raw_key = f"atlas_{secrets.token_urlsafe(28)}"
        key_obj = GeneratedAPIKey.objects.create(
            credential=credential,
            name=name or "Workspace API Key",
            prefix=raw_key[:14] + "...",
            key_digest=hashlib.sha256(raw_key.encode("utf-8")).hexdigest(),
        )
        return Response(_key_data(key_obj, raw_key=raw_key), status=status.HTTP_201_CREATED)


class APIKeyDetailView(APIView):
    def delete(self, request, key_id):
        key_obj = get_object_or_404(
            GeneratedAPIKey, id=key_id, credential=request.auth
        )
        key_obj.is_active = False
        key_obj.save(update_fields=["is_active"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class APIKeyLoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        raw_key = (request.data.get("api_key") or "").strip()
        if not raw_key:
            return Response(
                {"detail": "API key is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        key_obj = (
            GeneratedAPIKey.objects.filter(key_digest=digest, is_active=True)
            .select_related("credential")
            .first()
        )
        if not key_obj:
            return Response(
                {"detail": "Invalid or revoked API key."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        return Response(
            {
                "token": raw_key,
                "key": _key_data(key_obj),
                "user": {
                    "id": str(key_obj.id),
                    "name": key_obj.name,
                    "email": key_obj.prefix,
                    "avatar_url": "",
                    "is_guest": False,
                    "profile": {
                        "theme": "dark",
                        "preferred_language": "auto",
                        "voice_enabled": True,
                        "voice_speed": 1.0,
                        "voice_name": "Kore",
                        "system_prompt": "",
                    },
                },
            }
        )


class ProfileView(APIView):
    def get(self, request):
        user = getattr(request.auth, "user", None)
        if not user:
            active_key = GeneratedAPIKey.objects.filter(
                credential=request.auth, is_active=True
            ).first()
            return Response(
                {
                    "id": str(active_key.id) if active_key else None,
                    "email": active_key.prefix if active_key else "",
                    "name": active_key.name if active_key else "Workspace Session",
                    "avatar_url": "",
                    "is_guest": active_key is None,
                    "profile": {
                        "theme": "dark",
                        "preferred_language": "auto",
                        "voice_enabled": True,
                        "voice_speed": 1.0,
                        "voice_name": "Kore",
                        "system_prompt": "",
                    },
                }
            )
        profile, _ = UserProfile.objects.get_or_create(user=user)
        return Response(
            {
                "id": user.id,
                "email": user.email,
                "name": user.username,
                "avatar_url": profile.avatar_url,
                "is_guest": False,
                "profile": profile.to_dict(),
            }
        )

    def patch(self, request):
        user = getattr(request.auth, "user", None)
        if not user:
            return Response(
                {
                    "id": None,
                    "email": "",
                    "name": "Workspace Session",
                    "avatar_url": "",
                    "is_guest": False,
                    "profile": {
                        "theme": request.data.get("theme", "dark"),
                        "preferred_language": request.data.get("preferred_language", "auto"),
                        "voice_enabled": bool(request.data.get("voice_enabled", True)),
                        "voice_speed": float(request.data.get("voice_speed", 1.0)),
                        "voice_name": request.data.get("voice_name", "Kore"),
                        "system_prompt": request.data.get("system_prompt", ""),
                    },
                }
            )
        profile, _ = UserProfile.objects.get_or_create(user=user)
        if "theme" in request.data and request.data["theme"] in {"light", "dark"}:
            profile.theme = request.data["theme"]
        if "preferred_language" in request.data:
            profile.preferred_language = str(request.data["preferred_language"])[:16]
        if "voice_enabled" in request.data:
            profile.voice_enabled = bool(request.data["voice_enabled"])
        if "voice_speed" in request.data:
            try:
                profile.voice_speed = min(2.0, max(0.5, float(request.data["voice_speed"])))
            except (TypeError, ValueError):
                pass
        if "voice_name" in request.data:
            profile.voice_name = str(request.data["voice_name"])[:64]
        if "system_prompt" in request.data:
            profile.system_prompt = str(request.data["system_prompt"])[:2000]
        profile.save()
        return Response(
            {
                "id": user.id,
                "email": user.email,
                "name": user.username,
                "avatar_url": profile.avatar_url,
                "is_guest": False,
                "profile": profile.to_dict(),
            }
        )


class LogoutView(APIView):
    def post(self, request):
        return Response(status=status.HTTP_204_NO_CONTENT)
