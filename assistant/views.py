import logging

from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from kits.models import Kit

from .serializers import AdviceSerializer, AssistantRequestSerializer
from .services import AssistantUnavailable, ask

DISCLAIMER = "Це підказка, а не призначення лікаря. Перед прийомом прочитайте інструкцію."

logger = logging.getLogger(__name__)


class AssistantView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "assistant"

    @extend_schema(request=AssistantRequestSerializer, responses={200: AdviceSerializer})
    def post(self, request, kit_pk):
        user = request.user
        kit = get_object_or_404(Kit.objects.filter(Q(owner=user) | Q(members=user)).distinct(), pk=kit_pk)
        serializer = AssistantRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            advice = ask(kit, **serializer.validated_data)
        except AssistantUnavailable as error:
            return Response({"detail": str(error)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        logger.info("assistant kit=%s user=%s matches=%s", kit.pk, user.pk, len(advice["matches"]))
        return Response({**advice, "disclaimer": DISCLAIMER})
