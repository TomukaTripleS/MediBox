from rest_framework import serializers


class AssistantRequestSerializer(serializers.Serializer):
    symptoms = serializers.CharField(max_length=500)
    for_child = serializers.BooleanField(default=False)


class MatchSerializer(serializers.Serializer):
    medicine_id = serializers.IntegerField()
    name = serializers.CharField()
    reason = serializers.CharField()
    cautions = serializers.CharField()


class AdviceSerializer(serializers.Serializer):
    matches = MatchSerializer(many=True)
    ask_pharmacist = serializers.ListField(child=serializers.CharField())
    see_doctor = serializers.BooleanField()
    urgent = serializers.BooleanField()
    red_flags = serializers.ListField(child=serializers.CharField())
    summary = serializers.CharField()
    disclaimer = serializers.CharField()
