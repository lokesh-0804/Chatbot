import hashlib
import json
import os
import secrets

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import FileResponse, HttpResponse, StreamingHttpResponse
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from chatbot.models import Conversation, Document, Message, SessionCredential
from chatbot.serializers import (
    ConversationCreateSerializer,
    ConversationUpdateSerializer,
    MessageCreateSerializer,
)
from chatbot.services.documents import analyze_dataset, save_upload
from chatbot.services.gemini import (
    AIConfigurationError,
    AIServiceError,
    analyze_nlp,
    generate_answer,
    has_ai_configuration,
    stream_answer,
    synthesize_speech,
    transcribe_audio,
    translate_text,
)
from chatbot.services.rag import (
    delete_document_vectors,
    index_document,
    retrieve_context,
)
from chatbot.services.summarization import summarize_text
from chatbot.services.vision import analyze_video_file


class AIUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "AI service is unavailable."
    default_code = "ai_unavailable"


def _conversation_data(conversation):
    message_count = getattr(conversation, "annotated_message_count", None)
    if message_count is None:
        message_count = conversation.messages.count()
    return {
        "id": str(conversation.id),
        "title": conversation.title,
        "created_at": conversation.created_at.isoformat(),
        "updated_at": conversation.updated_at.isoformat(),
        "message_count": message_count,
    }


def _message_data(message):
    return {
        "id": message.id,
        "role": message.role,
        "content": message.content,
        "sources": message.sources,
        "follow_ups": message.follow_ups,
        "feedback": message.feedback,
        "created_at": message.created_at.isoformat(),
    }


def _current_user(request):
    return getattr(request.auth, "user", None)


def _conversation_queryset(request):
    user = _current_user(request)
    if user is not None:
        return Conversation.objects.filter(user=user)
    return Conversation.objects.filter(owner=request.auth)


def _document_queryset(request):
    user = _current_user(request)
    if user is not None:
        return Document.objects.filter(user=user)
    return Document.objects.filter(owner=request.auth)


def _owned_conversation(request, conversation_id):
    return get_object_or_404(_conversation_queryset(request), id=conversation_id)


def _owned_document(request, document_id, **extra):
    return get_object_or_404(_document_queryset(request), id=document_id, **extra)


def _user_ai_preferences(request):
    user = _current_user(request)
    if user is not None and hasattr(user, "profile"):
        return user.profile.preferred_language, user.profile.system_prompt
    return "auto", ""


def _prepare_generation(conversation, question, prior_messages, documents):
    images = []
    for document in documents:
        if document.kind == Document.Kind.IMAGE:
            with document.file.open("rb") as image_file:
                images.append((image_file.read(), document.content_type))

    context = ""
    sources = []
    text_documents = [
        document
        for document in conversation.documents.all()
        if document.extracted_text.strip()
    ]
    for document in text_documents:
        if not document.indexed:
            try:
                index_document(document)
            except AIConfigurationError:
                break
            document.indexed = True
            document.save(update_fields=["indexed"])
    if text_documents:
        context, sources = retrieve_context(conversation.id, question)

    history = [(message.role, message.content) for message in prior_messages]
    return history, context, images, sources


def _generate(
    conversation,
    question,
    prior_messages,
    documents,
    language="auto",
    system_prompt="",
    timezone="UTC",
):
    history, context, images, sources = _prepare_generation(
        conversation, question, prior_messages, documents
    )
    answer = generate_answer(
        history,
        question,
        context=context,
        images=images,
        language=language,
        system_prompt=system_prompt,
        timezone=timezone,
    )
    return answer, sources


class CreateSessionView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        token = secrets.token_urlsafe(32)
        credential = SessionCredential.objects.create(
            token_digest=hashlib.sha256(token.encode("utf-8")).hexdigest()
        )
        return Response(
            {"token": token, "created_at": credential.created_at.isoformat()},
            status=status.HTTP_201_CREATED,
        )


class ConversationListCreateView(APIView):
    def get(self, request):
        conversations = (
            _conversation_queryset(request)
            .annotate(annotated_message_count=Count("messages"))
            .order_by("-updated_at", "-id")
        )
        search = (request.query_params.get("search") or "").strip()
        if search:
            conversations = conversations.filter(
                Q(title__icontains=search) | Q(messages__content__icontains=search)
            ).distinct()
        page = self.paginate_queryset(request, conversations)
        return self.paginator.get_paginated_response(
            [_conversation_data(conversation) for conversation in page]
        )

    def paginate_queryset(self, request, queryset):
        from rest_framework.pagination import PageNumberPagination

        paginator = PageNumberPagination()
        paginator.page_size = 20
        paginator.page_size_query_param = "page_size"
        paginator.max_page_size = 100
        self.paginator = paginator
        return paginator.paginate_queryset(queryset, request, view=self)

    def post(self, request):
        serializer = ConversationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        conversation = Conversation.objects.create(
            owner=request.auth,
            user=_current_user(request),
            title=serializer.validated_data.get("title", "New conversation"),
        )
        return Response(_conversation_data(conversation), status=status.HTTP_201_CREATED)


class ConversationDetailView(APIView):
    def get(self, request, conversation_id):
        conversation = _owned_conversation(request, conversation_id)
        return Response(_conversation_data(conversation))

    def patch(self, request, conversation_id):
        conversation = _owned_conversation(request, conversation_id)
        serializer = ConversationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        conversation.title = serializer.validated_data["title"]
        conversation.save(update_fields=["title", "updated_at"])
        return Response(_conversation_data(conversation))

    def delete(self, request, conversation_id):
        conversation = _owned_conversation(request, conversation_id)
        for document in conversation.documents.all():
            delete_document_vectors(document)
            document.file.delete(save=False)
        conversation.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MessageListCreateView(APIView):
    def get(self, request, conversation_id):
        conversation = _owned_conversation(request, conversation_id)
        from rest_framework.pagination import PageNumberPagination

        paginator = PageNumberPagination()
        paginator.page_size = 50
        paginator.page_size_query_param = "page_size"
        paginator.max_page_size = 100
        page = paginator.paginate_queryset(
            conversation.messages.order_by("-created_at", "-id"),
            request,
            view=self,
        )
        return paginator.get_paginated_response(
            [_message_data(message) for message in reversed(page)]
        )

    def post(self, request, conversation_id):
        conversation = _owned_conversation(request, conversation_id)
        serializer = MessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        content = serializer.validated_data["content"]
        document_ids = serializer.validated_data.get("document_ids", [])
        documents = list(
            _document_queryset(request)
            .filter(Q(conversation=conversation) | Q(conversation__isnull=True))
            .filter(id__in=document_ids)
        )
        if len(documents) != len(set(document_ids)):
            return Response(
                {"detail": "One or more attachments are unavailable."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if sum(document.kind == Document.Kind.IMAGE for document in documents) > 4:
            return Response(
                {"detail": "Attach no more than four images per message."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        default_lang, system_prompt = _user_ai_preferences(request)
        language = (request.data.get("language") or default_lang or "auto").strip()
        timezone = (request.data.get("timezone") or "UTC").strip()
        previous = list(conversation.messages.order_by("-created_at")[:20])
        previous.reverse()
        try:
            answer, sources = _generate(
                conversation,
                content,
                previous,
                documents,
                language=language,
                system_prompt=system_prompt,
                timezone=timezone,
            )
        except AIConfigurationError as exc:
            raise AIUnavailable(str(exc)) from exc
        except AIServiceError as exc:
            raise AIUnavailable(str(exc)) from exc

        user_message = Message.objects.create(
            conversation=conversation, role=Message.Role.USER, content=content
        )
        user_message.attachments.set(documents)
        assistant_message = Message.objects.create(
            conversation=conversation,
            role=Message.Role.ASSISTANT,
            content=answer,
            sources=sources,
        )
        if conversation.messages.count() == 2:
            conversation.title = content[:60]
        conversation.save(update_fields=["title", "updated_at"])
        return Response(
            {
                "user_message": _message_data(user_message),
                "assistant_message": _message_data(assistant_message),
                "sources": sources,
            },
            status=status.HTTP_201_CREATED,
        )


class ClearConversationView(APIView):
    def post(self, request, conversation_id):
        conversation = _owned_conversation(request, conversation_id)
        conversation.messages.all().delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class RegenerateMessageView(APIView):
    def post(self, request, conversation_id, message_id):
        conversation = _owned_conversation(request, conversation_id)
        assistant_message = get_object_or_404(
            Message,
            id=message_id,
            conversation=conversation,
            role=Message.Role.ASSISTANT,
        )
        preceding = list(
            conversation.messages.filter(id__lt=assistant_message.id)
            .order_by("created_at", "id")
        )
        user_message = next(
            (message for message in reversed(preceding) if message.role == Message.Role.USER),
            None,
        )
        if user_message is None:
            return Response(
                {"detail": "No user question is available to regenerate."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        history = [message for message in preceding if message.id != user_message.id][-20:]
        try:
            answer, sources = _generate(
                conversation,
                user_message.content,
                history,
                list(user_message.attachments.all()),
            )
        except AIConfigurationError as exc:
            raise AIUnavailable(str(exc)) from exc
        except AIServiceError as exc:
            raise AIUnavailable(str(exc)) from exc
        assistant_message.content = answer
        assistant_message.sources = sources
        assistant_message.save(update_fields=["content", "sources"])
        return Response(
            {"assistant_message": _message_data(assistant_message), "sources": sources}
        )


class DocumentListCreateView(APIView):
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request):
        documents = _document_queryset(request).values(
            "id", "conversation_id", "original_name", "content_type", "kind",
            "size", "indexed", "created_at",
        )
        return Response(
            [
                {
                    **document,
                    "id": str(document["id"]),
                    "conversation_id": str(document["conversation_id"])
                    if document["conversation_id"]
                    else None,
                    "created_at": document["created_at"].isoformat(),
                }
                for document in documents
            ]
        )

    def post(self, request):
        uploaded_file = request.FILES.get("file")
        if uploaded_file is None:
            return Response(
                {"detail": "Choose a file to upload."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        conversation = None
        conversation_id = request.data.get("conversation_id")
        if conversation_id:
            conversation = _owned_conversation(request, conversation_id)
        try:
            document, created = save_upload(
                request.auth,
                uploaded_file,
                conversation,
                user=_current_user(request),
            )
            if (
                created
                and conversation
                and document.extracted_text.strip()
                and has_ai_configuration()
            ):
                index_document(document)
                document.indexed = True
                document.save(update_fields=["indexed"])
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages[0]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except (AIConfigurationError, AIServiceError) as exc:
            raise AIUnavailable(str(exc)) from exc
        return Response(
            {
                "id": str(document.id),
                "name": document.original_name,
                "kind": document.kind,
                "content_type": document.content_type,
                "size": document.size,
                "indexed": document.indexed,
                "created": created,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class DocumentDetailView(APIView):
    def delete(self, request, document_id):
        document = _owned_document(request, document_id)
        delete_document_vectors(document)
        document.file.delete(save=False)
        document.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class DocumentContentView(APIView):
    def get(self, request, document_id):
        document = _owned_document(
            request,
            document_id,
            kind__in=[Document.Kind.IMAGE, Document.Kind.VIDEO],
        )
        return FileResponse(
            document.file.open("rb"),
            content_type=document.content_type,
        )


class ImageUnderstandingView(APIView):
    def post(self, request, document_id):
        document = _owned_document(
            request, document_id, kind=Document.Kind.IMAGE
        )
        task = request.data.get("task", "describe")
        prompts = {
            "describe": (
                "Describe the visible image accurately, including objects, charts, "
                "diagrams, relationships, and any legible text. State uncertainty."
            ),
            "ocr": (
                "Transcribe all readable text in this image, preserving line breaks "
                "and layout where practical. Do not infer unreadable text."
            ),
        }
        if task not in prompts:
            return Response(
                {"detail": "Choose either 'describe' or 'ocr'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with document.file.open("rb") as image_file:
            image = image_file.read()
        try:
            result = generate_answer(
                [],
                prompts[task],
                images=[(image, document.content_type)],
            )
        except AIConfigurationError as exc:
            raise AIUnavailable(str(exc)) from exc
        except AIServiceError as exc:
            raise AIUnavailable(str(exc)) from exc
        return Response({"result": result})


class DatasetAnalysisView(APIView):
    def get(self, request, document_id):
        document = _owned_document(request, document_id)
        try:
            return Response(analyze_dataset(document))
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages[0]},
                status=status.HTTP_400_BAD_REQUEST,
            )


class DocumentPreviewView(APIView):
    def get(self, request, document_id):
        document = _owned_document(request, document_id)
        return Response(
            {
                "name": document.original_name,
                "content_type": document.content_type,
                "size": document.size,
                "text": document.extracted_text[:12000],
            }
        )


class DocumentSummarizeView(APIView):
    def post(self, request, document_id):
        document = _owned_document(request, document_id)
        if not document.extracted_text.strip():
            return Response(
                {"detail": "This file has no extracted text to summarize."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            summary = summarize_text(document.extracted_text)
        except AIConfigurationError as exc:
            raise AIUnavailable(str(exc)) from exc
        except AIServiceError as exc:
            raise AIUnavailable(str(exc)) from exc
        return Response({"summary": summary})


class VoiceTranscriptionView(APIView):
    parser_classes = [MultiPartParser, FormParser]
    allowed_mime_types = {
        "audio/webm",
        "audio/wav",
        "audio/x-wav",
        "audio/mpeg",
        "audio/mp4",
        "audio/ogg",
    }

    def post(self, request):
        audio = request.FILES.get("audio")
        if audio is None:
            return Response(
                {"detail": "Record or choose audio to transcribe."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not 0 < audio.size <= 10 * 1024 * 1024:
            return Response(
                {"detail": "Audio must be no larger than 10 MB."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        mime_type = (audio.content_type or "").split(";")[0].lower()
        if mime_type not in self.allowed_mime_types:
            return Response(
                {"detail": "Unsupported audio format."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        audio_data = audio.read(10 * 1024 * 1024 + 1)
        signatures = {
            "audio/wav": lambda value: value.startswith(b"RIFF")
            and value[8:12] == b"WAVE",
            "audio/x-wav": lambda value: value.startswith(b"RIFF")
            and value[8:12] == b"WAVE",
            "audio/webm": lambda value: value.startswith(b"\x1aE\xdf\xa3"),
            "audio/ogg": lambda value: value.startswith(b"OggS"),
            "audio/mpeg": lambda value: value.startswith(b"ID3")
            or (
                len(value) > 1
                and value[0] == 0xFF
                and value[1] & 0xE0 == 0xE0
            ),
            "audio/mp4": lambda value: b"ftyp" in value[:16],
        }
        if not signatures[mime_type](audio_data):
            return Response(
                {"detail": "The audio contents do not match the declared format."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            transcript = transcribe_audio(audio_data, mime_type)
        except AIConfigurationError as exc:
            raise AIUnavailable(str(exc)) from exc
        except AIServiceError as exc:
            raise AIUnavailable(str(exc)) from exc
        return Response({"transcript": transcript})


class TextToSpeechView(APIView):
    voices = {
        "Achernar",
        "Achird",
        "Aoede",
        "Charon",
        "Fenrir",
        "Kore",
        "Leda",
        "Orus",
        "Puck",
        "Zephyr",
    }

    def post(self, request):
        text = request.data.get("text", "")
        voice = request.data.get("voice", "Kore")
        if not isinstance(text, str) or not text.strip() or len(text) > 5000:
            return Response(
                {"detail": "Text must contain 1 to 5,000 characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if voice not in self.voices:
            return Response(
                {"detail": "Choose a supported voice."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            audio = synthesize_speech(text, voice)
        except AIConfigurationError as exc:
            raise AIUnavailable(str(exc)) from exc
        except AIServiceError as exc:
            raise AIUnavailable(str(exc)) from exc
        return HttpResponse(audio, content_type="audio/wav")


class NLPAnalysisView(APIView):
    def post(self, request):
        text = request.data.get("text", "")
        if not isinstance(text, str) or not text.strip() or len(text) > 5000:
            return Response(
                {"detail": "Text must contain 1 to 5,000 characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            result = analyze_nlp(text.strip())
        except AIConfigurationError as exc:
            raise AIUnavailable(str(exc)) from exc
        except AIServiceError as exc:
            raise AIUnavailable(str(exc)) from exc
        return Response(result)


class MessageStreamView(APIView):
    def post(self, request, conversation_id):
        conversation = _owned_conversation(request, conversation_id)
        serializer = MessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        content = serializer.validated_data["content"]
        document_ids = serializer.validated_data.get("document_ids", [])
        documents = list(
            _document_queryset(request)
            .filter(Q(conversation=conversation) | Q(conversation__isnull=True))
            .filter(id__in=document_ids)
        )
        if len(documents) != len(set(document_ids)):
            return Response(
                {"detail": "One or more attachments are unavailable."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if sum(document.kind == Document.Kind.IMAGE for document in documents) > 4:
            return Response(
                {"detail": "Attach no more than four images per message."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        default_lang, system_prompt = _user_ai_preferences(request)
        language = (request.data.get("language") or default_lang or "auto").strip()
        timezone = (request.data.get("timezone") or "UTC").strip()
        previous = list(conversation.messages.order_by("-created_at")[:20])
        previous.reverse()

        try:
            history, context, images, sources = _prepare_generation(
                conversation, content, previous, documents
            )
        except (AIConfigurationError, AIServiceError) as exc:
            raise AIUnavailable(str(exc)) from exc

        def event_stream():
            collected = []
            try:
                for chunk in stream_answer(
                    history,
                    content,
                    context=context,
                    images=images,
                    language=language,
                    system_prompt=system_prompt,
                    timezone=timezone,
                ):
                    collected.append(chunk)
                    yield f"data: {json.dumps({'type': 'chunk', 'content': chunk})}\n\n"
            except (AIConfigurationError, AIServiceError) as exc:
                yield f"data: {json.dumps({'type': 'error', 'detail': str(exc)})}\n\n"
                return

            full_answer = "".join(collected).strip()
            user_message = Message.objects.create(
                conversation=conversation, role=Message.Role.USER, content=content
            )
            user_message.attachments.set(documents)
            assistant_message = Message.objects.create(
                conversation=conversation,
                role=Message.Role.ASSISTANT,
                content=full_answer,
                sources=sources,
            )
            if conversation.messages.count() == 2:
                conversation.title = content[:60]
            conversation.save(update_fields=["title", "updated_at"])
            yield (
                "data: "
                + json.dumps(
                    {
                        "type": "done",
                        "user_message": _message_data(user_message),
                        "assistant_message": _message_data(assistant_message),
                        "sources": sources,
                    }
                )
                + "\n\n"
            )

        response = StreamingHttpResponse(
            event_stream(), content_type="text/event-stream"
        )
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response


class MessageDetailView(APIView):
    def patch(self, request, conversation_id, message_id):
        conversation = _owned_conversation(request, conversation_id)
        message = get_object_or_404(
            Message, id=message_id, conversation=conversation
        )
        content = request.data.get("content")
        if not isinstance(content, str) or not content.strip():
            return Response(
                {"detail": "Message content cannot be empty."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        message.content = content.strip()
        message.save(update_fields=["content"])
        return Response(_message_data(message))

    def delete(self, request, conversation_id, message_id):
        conversation = _owned_conversation(request, conversation_id)
        message = get_object_or_404(
            Message, id=message_id, conversation=conversation
        )
        message.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MessageFeedbackView(APIView):
    def post(self, request, conversation_id, message_id):
        conversation = _owned_conversation(request, conversation_id)
        message = get_object_or_404(
            Message,
            id=message_id,
            conversation=conversation,
            role=Message.Role.ASSISTANT,
        )
        feedback = (request.data.get("feedback") or "").strip()
        if feedback not in {"", "like", "dislike"}:
            return Response(
                {"detail": "Feedback must be 'like', 'dislike', or empty."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        message.feedback = feedback
        message.save(update_fields=["feedback"])
        return Response(_message_data(message))


class ConversationExportView(APIView):
    def get(self, request, conversation_id):
        conversation = _owned_conversation(request, conversation_id)
        fmt = (request.query_params.get("export_format") or "markdown").lower()
        messages = list(conversation.messages.order_by("created_at", "id"))
        if fmt == "json":
            payload = {
                "conversation": _conversation_data(conversation),
                "messages": [_message_data(message) for message in messages],
            }
            return HttpResponse(
                json.dumps(payload, indent=2),
                content_type="application/json",
            )
        lines = [f"# {conversation.title}\n"]
        for message in messages:
            speaker = "User" if message.role == Message.Role.USER else "Assistant"
            lines.append(f"## {speaker} ({message.created_at.isoformat()})\n\n{message.content}\n")
        return HttpResponse("\n".join(lines), content_type="text/markdown; charset=utf-8")


class VideoAnalyzeView(APIView):
    def post(self, request, document_id):
        document = _owned_document(
            request, document_id, kind=Document.Kind.VIDEO
        )
        question = (request.data.get("question") or "").strip()
        try:
            interval = max(1, int(request.data.get("interval_seconds", 5)))
        except (TypeError, ValueError):
            interval = 5
        try:
            result = analyze_video_file(
                document.file.path,
                question=question,
                interval_seconds=interval,
            )
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except (AIConfigurationError, AIServiceError) as exc:
            raise AIUnavailable(str(exc)) from exc
        if result.get("summary") and not document.extracted_text:
            document.extracted_text = result["summary"]
            document.save(update_fields=["extracted_text"])
        return Response(result)


class LanguageTranslateView(APIView):
    def post(self, request):
        text = request.data.get("text", "")
        target_language = (request.data.get("target_language") or "en").strip()
        source_language = (request.data.get("source_language") or "auto").strip()
        if not isinstance(text, str) or not text.strip() or len(text) > 10000:
            return Response(
                {"detail": "Text must contain 1 to 10,000 characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            translated = translate_text(
                text.strip(),
                target_language=target_language,
                source_language=source_language,
            )
        except (AIConfigurationError, AIServiceError) as exc:
            raise AIUnavailable(str(exc)) from exc
        return Response(
            {
                "translated_text": translated,
                "target_language": target_language,
                "source_language": source_language,
            }
        )
