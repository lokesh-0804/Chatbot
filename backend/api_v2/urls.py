from django.urls import path
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts import views as account_views
from chatbot import views as chatbot_views


class HealthV2View(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"status": "ok", "version": "v2"})


urlpatterns = [
    path("health/", HealthV2View.as_view(), name="v2-health"),
    # Auth, Own API Keys & Profile
    path("auth/keys/", account_views.APIKeyListCreateView.as_view(), name="v2-auth-keys"),
    path("auth/keys/<uuid:key_id>/", account_views.APIKeyDetailView.as_view(), name="v2-auth-key-detail"),
    path("auth/login/", account_views.APIKeyLoginView.as_view(), name="v2-auth-login"),
    path("auth/guest/", chatbot_views.CreateSessionView.as_view(), name="v2-auth-guest"),
    path("auth/profile/", account_views.ProfileView.as_view(), name="v2-auth-profile"),
    path("auth/logout/", account_views.LogoutView.as_view(), name="v2-auth-logout"),
    # Conversations
    path(
        "conversations/",
        chatbot_views.ConversationListCreateView.as_view(),
        name="v2-conversation-list",
    ),
    path(
        "conversations/<uuid:conversation_id>/",
        chatbot_views.ConversationDetailView.as_view(),
        name="v2-conversation-detail",
    ),
    path(
        "conversations/<uuid:conversation_id>/messages/",
        chatbot_views.MessageListCreateView.as_view(),
        name="v2-message-list",
    ),
    path(
        "conversations/<uuid:conversation_id>/messages/stream/",
        chatbot_views.MessageStreamView.as_view(),
        name="v2-message-stream",
    ),
    path(
        "conversations/<uuid:conversation_id>/messages/<int:message_id>/",
        chatbot_views.MessageDetailView.as_view(),
        name="v2-message-detail",
    ),
    path(
        "conversations/<uuid:conversation_id>/messages/<int:message_id>/regenerate/",
        chatbot_views.RegenerateMessageView.as_view(),
        name="v2-message-regenerate",
    ),
    path(
        "conversations/<uuid:conversation_id>/messages/<int:message_id>/feedback/",
        chatbot_views.MessageFeedbackView.as_view(),
        name="v2-message-feedback",
    ),
    path(
        "conversations/<uuid:conversation_id>/clear/",
        chatbot_views.ClearConversationView.as_view(),
        name="v2-conversation-clear",
    ),
    path(
        "conversations/<uuid:conversation_id>/export/",
        chatbot_views.ConversationExportView.as_view(),
        name="v2-conversation-export",
    ),
    # Documents, Vision & Video
    path(
        "documents/",
        chatbot_views.DocumentListCreateView.as_view(),
        name="v2-document-list",
    ),
    path(
        "documents/<uuid:document_id>/",
        chatbot_views.DocumentDetailView.as_view(),
        name="v2-document-detail",
    ),
    path(
        "documents/<uuid:document_id>/content/",
        chatbot_views.DocumentContentView.as_view(),
        name="v2-document-content",
    ),
    path(
        "documents/<uuid:document_id>/preview/",
        chatbot_views.DocumentPreviewView.as_view(),
        name="v2-document-preview",
    ),
    path(
        "documents/<uuid:document_id>/summarize/",
        chatbot_views.DocumentSummarizeView.as_view(),
        name="v2-document-summarize",
    ),
    path(
        "documents/<uuid:document_id>/analysis/",
        chatbot_views.DatasetAnalysisView.as_view(),
        name="v2-dataset-analysis",
    ),
    path(
        "documents/<uuid:document_id>/understand/",
        chatbot_views.ImageUnderstandingView.as_view(),
        name="v2-image-understand",
    ),
    path(
        "documents/<uuid:document_id>/analyze-video/",
        chatbot_views.VideoAnalyzeView.as_view(),
        name="v2-video-analyze",
    ),
    # Voice, Languages & NLP
    path(
        "voice/transcribe/",
        chatbot_views.VoiceTranscriptionView.as_view(),
        name="v2-voice-transcribe",
    ),
    path(
        "voice/speech/",
        chatbot_views.TextToSpeechView.as_view(),
        name="v2-voice-speech",
    ),
    path(
        "languages/translate/",
        chatbot_views.LanguageTranslateView.as_view(),
        name="v2-language-translate",
    ),
    path(
        "nlp/analyze/",
        chatbot_views.NLPAnalysisView.as_view(),
        name="v2-nlp-analyze",
    ),
]
