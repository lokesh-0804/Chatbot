import hashlib
import io
import os
import tempfile
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from chatbot.models import Conversation, Message, SessionCredential
from chatbot.services.documents import save_upload
from chatbot.services.rag import close_vector_store, index_document, retrieve_context


class ChatApiTests(TestCase):
    def setUp(self):
        env_patch = patch.dict(os.environ, {}, clear=False)
        env_patch.start()
        self.addCleanup(env_patch.stop)
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("NVIDIA_API_KEY", None)

        self.client = APIClient()
        media = tempfile.TemporaryDirectory()
        settings_override = override_settings(MEDIA_ROOT=media.name)
        settings_override.enable()
        self.addCleanup(settings_override.disable)
        self.addCleanup(media.cleanup)
        self.addCleanup(close_vector_store)
        session_response = self.client.post("/api/v2/auth/guest/", {}, format="json")
        self.assertEqual(session_response.status_code, 201)
        token = session_response.data["token"]
        self.owner = SessionCredential.objects.get(
            token_digest=hashlib.sha256(token.encode("utf-8")).hexdigest()
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        response = self.client.post(
            "/api/v2/conversations/", {"title": "Test chat"}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        self.conversation_id = response.data["id"]

    def test_conversation_messages_are_scoped_to_session(self):
        other_client = APIClient()
        token = other_client.post("/api/v2/auth/guest/", {}, format="json").data["token"]
        other_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        response = other_client.get(
            f"/api/v2/conversations/{self.conversation_id}/messages/"
        )

        self.assertEqual(response.status_code, 404)

    def test_conversation_can_be_renamed_and_deleted(self):
        response = self.client.patch(
            f"/api/v2/conversations/{self.conversation_id}/",
            {"title": "Project notes"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["title"], "Project notes")

        response = self.client.delete(
            f"/api/v2/conversations/{self.conversation_id}/"
        )
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.get("/api/v2/conversations/").data["count"], 0)

    def test_message_history_is_paginated_newest_first_by_page(self):
        conversation = Conversation.objects.get(id=self.conversation_id)
        Message.objects.bulk_create(
            [
                Message(
                    conversation=conversation,
                    role=Message.Role.USER,
                    content=f"Question {index}",
                )
                for index in range(55)
            ]
        )

        response = self.client.get(
            f"/api/v2/conversations/{self.conversation_id}/messages/?page=1&page_size=10"
        )

        self.assertEqual(response.data["count"], 55)
        self.assertEqual(len(response.data["results"]), 10)
        self.assertIsNotNone(response.data["next"])
        self.assertEqual(response.data["results"][0]["content"], "Question 45")
        self.assertEqual(response.data["results"][-1]["content"], "Question 54")

    def test_message_works_with_local_ai_engine_without_external_keys(self):
        response = self.client.post(
            f"/api/v2/conversations/{self.conversation_id}/messages/",
            {"content": "Hello"},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertIn("Atlas AI", response.data["assistant_message"]["content"])
        self.assertEqual(
            len(
                self.client.get(
                    f"/api/v2/conversations/{self.conversation_id}/messages/"
                ).data["results"]
            ),
            2,
        )

    def test_message_persists_provider_answer_and_context(self):
        with patch("chatbot.views.generate_answer", return_value="Actual provider answer"):
            response = self.client.post(
                f"/api/v2/conversations/{self.conversation_id}/messages/",
                {"content": "Hello"},
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["assistant_message"]["content"], "Actual provider answer")
        self.assertEqual(response.data["user_message"]["content"], "Hello")
        self.assertEqual(response.data["sources"], [])

    def test_upload_rejects_mismatched_or_unsupported_files(self):
        upload = SimpleUploadedFile("bad.exe", b"not allowed")

        response = self.client.post(
            "/api/v2/documents/",
            {"file": upload, "conversation_id": self.conversation_id},
            format="multipart",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("Unsupported", response.data["detail"])

    def test_document_summary_uses_the_summary_service(self):
        upload = SimpleUploadedFile(
            "brief.txt",
            b"The project launches on 2026-03-15.",
            content_type="text/plain",
        )
        response = self.client.post(
            "/api/v2/documents/",
            {"file": upload, "conversation_id": self.conversation_id},
            format="multipart",
        )
        with patch(
            "chatbot.views.summarize_text",
            return_value="The launch date is 2026-03-15.",
        ):
            summary = self.client.post(
                f"/api/v2/documents/{response.data['id']}/summarize/"
            )

        self.assertEqual(summary.status_code, 200)
        self.assertIn("2026-03-15", summary.data["summary"])

    def test_image_ocr_uses_the_uploaded_image_and_validates_task(self):
        image_buffer = io.BytesIO()
        Image.new("RGB", (4, 4), color="white").save(image_buffer, format="PNG")
        upload = SimpleUploadedFile(
            "diagram.png", image_buffer.getvalue(), content_type="image/png"
        )
        response = self.client.post(
            "/api/v2/documents/",
            {"file": upload, "conversation_id": self.conversation_id},
            format="multipart",
        )

        with patch("chatbot.views.generate_answer", return_value="Atlas project") as ai:
            ocr = self.client.post(
                f"/api/v2/documents/{response.data['id']}/understand/",
                {"task": "ocr"},
                format="json",
            )
        invalid = self.client.post(
            f"/api/v2/documents/{response.data['id']}/understand/",
            {"task": "delete"},
            format="json",
        )

        self.assertEqual(ocr.status_code, 200)
        self.assertEqual(ocr.data["result"], "Atlas project")
        self.assertEqual(ai.call_args.kwargs["images"][0][1], "image/png")
        self.assertEqual(invalid.status_code, 400)

    def test_nlp_endpoint_returns_provider_analysis_and_validates_text(self):
        with patch(
            "chatbot.views.analyze_nlp",
            return_value={
                "intent": "schedule",
                "entities": [{"text": "Friday", "type": "DATE"}],
                "keywords": ["meeting"],
                "sentiment": "neutral",
            },
        ) as analysis:
            response = self.client.post(
                "/api/v2/nlp/analyze/",
                {"text": "Schedule a meeting Friday."},
                format="json",
            )
        invalid = self.client.post(
            "/api/v2/nlp/analyze/",
            {"text": " "},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["intent"], "schedule")
        self.assertEqual(analysis.call_args.args[0], "Schedule a meeting Friday.")
        self.assertEqual(invalid.status_code, 400)

    def test_voice_endpoints_validate_input_and_synthesize_wav(self):
        transcription = self.client.post("/api/v2/voice/transcribe/")
        speech = self.client.post(
            "/api/v2/voice/speech/",
            {"text": "Hello."},
            format="json",
        )

        self.assertEqual(transcription.status_code, 400)
        self.assertEqual(speech.status_code, 200)
        self.assertEqual(speech["Content-Type"], "audio/wav")

    def test_regenerate_reuses_images_attached_to_the_original_question(self):
        image_buffer = io.BytesIO()
        Image.new("RGB", (4, 4), color="white").save(image_buffer, format="PNG")
        upload = SimpleUploadedFile(
            "diagram.png", image_buffer.getvalue(), content_type="image/png"
        )
        document_response = self.client.post(
            "/api/v2/documents/",
            {"file": upload, "conversation_id": self.conversation_id},
            format="multipart",
        )
        with patch("chatbot.views.generate_answer", return_value="First description"):
            response = self.client.post(
                f"/api/v2/conversations/{self.conversation_id}/messages/",
                {
                    "content": "Describe this image.",
                    "document_ids": [document_response.data["id"]],
                },
                format="json",
            )
        self.assertEqual(response.status_code, 201)
        with patch(
            "chatbot.views.generate_answer",
            return_value="Regenerated description",
        ) as ai:
            regenerated = self.client.post(
                f"/api/v2/conversations/{self.conversation_id}/messages/"
                f"{response.data['assistant_message']['id']}/regenerate/"
            )

        self.assertEqual(regenerated.status_code, 200)
        self.assertEqual(regenerated.data["assistant_message"]["content"], "Regenerated description")
        self.assertEqual(len(ai.call_args.kwargs["images"]), 1)

    def test_upload_extracts_text_and_dataset_analysis(self):
        upload = SimpleUploadedFile(
            "metrics.csv",
            b"team,score\nblue,2\nred,4\n",
            content_type="text/csv",
        )

        response = self.client.post(
            "/api/v2/documents/",
            {"file": upload, "conversation_id": self.conversation_id},
            format="multipart",
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["indexed"])
        preview = self.client.get(
            f"/api/v2/documents/{response.data['id']}/preview/"
        )
        self.assertIn("team,score", preview.data["text"])
        analysis = self.client.get(
            f"/api/v2/documents/{response.data['id']}/analysis/"
        )
        self.assertEqual(analysis.status_code, 200)
        self.assertEqual(analysis.data["rows"], 2)
        self.assertEqual(analysis.data["numeric_summary"]["score"]["sum"], 6.0)

    def test_document_chunks_are_indexed_and_cited_from_chroma(self):
        uploaded = SimpleUploadedFile(
            "notes.txt",
            b"The release date is 2026-03-15. The project is named Atlas.",
            content_type="text/plain",
        )
        document, _ = save_upload(
            self.owner,
            uploaded,
        )
        document.conversation_id = self.conversation_id
        document.save(update_fields=["conversation"])

        with patch(
            "chatbot.services.rag.embed_texts",
            side_effect=lambda texts, **kwargs: [[1.0, 0.0] for _ in texts],
        ):
            index_document(document)
            context, sources = retrieve_context(self.conversation_id, "release date")
        self.addCleanup(close_vector_store)

        self.assertIn("2026-03-15", context)
        self.assertEqual(sources[0]["name"], "notes.txt")


class LocalAIEngineTests(TestCase):
    def setUp(self):
        from chatbot.services.gemini import reset_usage_stats

        reset_usage_stats()

    def test_local_rag_embeddings_and_answer_work_without_external_keys(self):
        from chatbot.services.gemini import embed_texts, generate_answer, get_usage_stats

        vectors = embed_texts(["Atlas AI local embeddings", "Document chunk"])
        self.assertEqual(len(vectors), 2)
        self.assertEqual(len(vectors[0]), 256)

        answer = generate_answer(
            [],
            "What is the release date?",
            context="[notes.txt]\nThe release date is 2026-03-15.",
        )
        self.assertIn("2026-03-15", answer)
        self.assertEqual(get_usage_stats()["local"]["requests"], 2)

    def test_faq_json_answers_matching_questions(self):
        from chatbot.services.gemini import generate_answer

        self.assertIn("multimodal AI assistant", generate_answer([], "What is Atlas AI?"))
        self.assertIn("New Delhi", generate_answer([], "What is the capital of India?"))
        self.assertIn("Machine Learning", generate_answer([], "What is Machine Learning?"))
        self.assertIn("def greet", generate_answer([], "What is Python?"))

    def test_math_solver_follow_ups_misspellings_and_languages(self):
        from chatbot.services.gemini import generate_answer

        # Math: arithmetic, percentage, average, linear algebra, unit conversion
        self.assertIn("110", generate_answer([], "What is 25 * 4 + 10?"))
        self.assertIn("30", generate_answer([], "What is 20% of 150?"))
        self.assertIn("20", generate_answer([], "Find the average of 10, 20, 30"))
        self.assertIn("x = 3", generate_answer([], "Solve 2x + 4 = 10"))
        self.assertIn("6.2137 miles", generate_answer([], "Convert 10 km to miles"))

        # Misspelled question
        misspelled = generate_answer([], "wat is pythn?")
        self.assertIn("Python", misspelled)

        # Follow-up question using conversation history
        history = [
            ("user", "What is Artificial Intelligence?"),
            ("assistant", "AI is building smart systems."),
        ]
        follow_up = generate_answer(history, "Give an example")
        self.assertIn("voice assistants", follow_up)

        # Tamil and Hindi detection
        self.assertIn("வணக்கம்", generate_answer([], "வணக்கம்"))
        self.assertIn("नमस्ते", generate_answer([], "नमस्ते"))

        # Unknown question admits uncertainty
        unknown = generate_answer([], "zxqvbnm qwertyuiop unknown topic 12345")
        self.assertIn("not completely sure", unknown)

    def test_realtime_datetime_and_timezone_queries(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from chatbot.services.datetime_service import answer_datetime_question

        fixed_utc = datetime(2026, 12, 23, 12, 0, 0, tzinfo=ZoneInfo("UTC"))
        self.assertIn(
            "Wednesday, December 23, 2026",
            answer_datetime_question("What is today's date?", "Asia/Kolkata", now_utc=fixed_utc),
        )
        self.assertIn(
            "2026",
            answer_datetime_question("What is the current year?", "UTC", now_utc=fixed_utc),
        )
        self.assertIn(
            "December 24, 2026",
            answer_datetime_question("What is tomorrow's date?", "UTC", now_utc=fixed_utc),
        )
        self.assertIn(
            "December 22, 2026",
            answer_datetime_question("What was yesterday's date?", "UTC", now_utc=fixed_utc),
        )
        self.assertIn(
            "Friday",
            answer_datetime_question("What day will 2027-01-01 fall on?", "UTC", now_utc=fixed_utc),
        )
        self.assertIn(
            "2 day(s)",
            answer_datetime_question("How many days left until 2026-12-25?", "UTC", now_utc=fixed_utc),
        )
        self.assertIn(
            "Tokyo",
            answer_datetime_question("What is the current time in Tokyo?", "UTC", now_utc=fixed_utc),
        )
        self.assertIn(
            "IST",
            answer_datetime_question("Convert 3:30 PM EST to IST", "UTC", now_utc=fixed_utc),
        )

    def test_live_web_search_integration_when_triggered(self):
        from chatbot.services.gemini import generate_answer

        with patch(
            "chatbot.services.web_search.live_web_search",
            return_value="**Live Weather for Chennai:**\n- **Temperature:** 29°C",
        ) as search_mock:
            answer = generate_answer([], "What is the current weather in Chennai?")

        search_mock.assert_called_once()
        self.assertIn("29°C", answer)

    def test_local_nlp_analysis_returns_structured_fields(self):
        from chatbot.services.gemini import analyze_nlp

        result = analyze_nlp("Schedule a meeting with Alice about Atlas?")
        self.assertEqual(result["intent"], "schedule")
        self.assertIn("alice", result["keywords"])
        self.assertIn(result["sentiment"], {"positive", "neutral", "negative", "mixed"})


class FullStackFeatureTests(TestCase):
    def test_own_generated_api_key_lifecycle_and_auth(self):
        client = APIClient()
        gen_res = client.post(
            "/api/v2/auth/keys/",
            {"name": "My Key"},
            format="json",
        )
        self.assertEqual(gen_res.status_code, 201)
        api_key = gen_res.data["api_key"]
        key_id = gen_res.data["id"]
        self.assertTrue(api_key.startswith("atlas_"))

        # Login with own generated API key
        login_res = client.post(
            "/api/v2/auth/login/",
            {"api_key": api_key},
            format="json",
        )
        self.assertEqual(login_res.status_code, 200)

        # Authenticate via X-API-Key header
        client.credentials(HTTP_X_API_KEY=api_key)
        conv = client.post("/api/v2/conversations/", {"title": "Own Key Chat"}, format="json")
        self.assertEqual(conv.status_code, 201)

        listed = client.get("/api/v2/auth/keys/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data), 1)

        # Revoke key blocks further access
        revoked = client.delete(f"/api/v2/auth/keys/{key_id}/")
        self.assertEqual(revoked.status_code, 204)
        self.assertEqual(client.get("/api/v2/conversations/").status_code, 401)

    def test_streaming_edit_feedback_delete_and_export(self):
        client = APIClient()
        token = client.post("/api/v2/auth/guest/", {}, format="json").data["token"]
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        conv_id = client.post("/api/v2/conversations/", {"title": "Stream Test"}, format="json").data["id"]

        with patch(
            "chatbot.views.stream_answer",
            return_value=iter(["Hello ", "world!"]),
        ):
            stream_res = client.post(
                f"/api/v2/conversations/{conv_id}/messages/stream/",
                {"content": "Hi there", "language": "en"},
                format="json",
            )
            self.assertEqual(stream_res.status_code, 200)
            body = b"".join(stream_res.streaming_content).decode("utf-8")
        self.assertIn("Hello ", body)
        self.assertIn('"type": "done"', body)

        msgs = client.get(f"/api/v2/conversations/{conv_id}/messages/").data["results"]
        self.assertEqual(len(msgs), 2)
        user_msg_id = msgs[0]["id"]
        assistant_msg_id = msgs[1]["id"]

        edited = client.patch(
            f"/api/v2/conversations/{conv_id}/messages/{user_msg_id}/",
            {"content": "Edited prompt"},
            format="json",
        )
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.data["content"], "Edited prompt")

        fb = client.post(
            f"/api/v2/conversations/{conv_id}/messages/{assistant_msg_id}/feedback/",
            {"feedback": "like"},
            format="json",
        )
        self.assertEqual(fb.status_code, 200)
        self.assertEqual(fb.data["feedback"], "like")

        exported = client.get(f"/api/v2/conversations/{conv_id}/export/?export_format=markdown")
        self.assertEqual(exported.status_code, 200)
        self.assertIn("Edited prompt", exported.content.decode("utf-8"))

        deleted = client.delete(f"/api/v2/conversations/{conv_id}/messages/{assistant_msg_id}/")
        self.assertEqual(deleted.status_code, 204)

    def test_language_translation_endpoint(self):
        client = APIClient()
        token = client.post("/api/v2/auth/guest/", {}, format="json").data["token"]
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        with patch("chatbot.views.translate_text", return_value="வணக்கம்"):
            res = client.post(
                "/api/v2/languages/translate/",
                {"text": "Hello", "target_language": "ta"},
                format="json",
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["translated_text"], "வணக்கம்")
