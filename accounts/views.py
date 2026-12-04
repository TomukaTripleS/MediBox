import logging

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.generics import CreateAPIView
from rest_framework.permissions import AllowAny

from .serializers import RegisterSerializer

logger = logging.getLogger(__name__)


@extend_schema(
    summary="Реєстрація користувача",
    auth=[],
    responses={201: RegisterSerializer, 400: OpenApiResponse(description="Ім’я зайняте або пароль занадто простий.")},
)
class RegisterView(CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    authentication_classes = []

    def perform_create(self, serializer):
        user = serializer.save()
        logger.info("User registered: user_id=%s", user.pk)
