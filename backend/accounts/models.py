import uuid

from django.conf import settings
from django.db import models


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    avatar_url = models.URLField(max_length=500, blank=True, default="")
    theme = models.CharField(max_length=16, default="dark")
    preferred_language = models.CharField(max_length=16, default="en")
    voice_enabled = models.BooleanField(default=True)
    voice_speed = models.FloatField(default=1.0)
    voice_name = models.CharField(max_length=64, default="Kore")
    system_prompt = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def to_dict(self):
        return {
            "theme": self.theme,
            "preferred_language": self.preferred_language,
            "voice_enabled": self.voice_enabled,
            "voice_speed": self.voice_speed,
            "voice_name": self.voice_name,
            "system_prompt": self.system_prompt,
        }


class GeneratedAPIKey(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    credential = models.ForeignKey(
        "chatbot.SessionCredential",
        on_delete=models.CASCADE,
        related_name="api_keys",
    )
    name = models.CharField(max_length=80, default="Workspace API Key")
    prefix = models.CharField(max_length=24)
    key_digest = models.CharField(max_length=64, unique=True)
    is_active = models.BooleanField(default=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
