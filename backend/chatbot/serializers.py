from rest_framework import serializers


class ConversationCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=160, required=False, allow_blank=False)


class ConversationUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=160, allow_blank=False, trim_whitespace=True)


class MessageCreateSerializer(serializers.Serializer):
    content = serializers.CharField(max_length=20000, trim_whitespace=True)
    document_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True, max_length=10
    )
