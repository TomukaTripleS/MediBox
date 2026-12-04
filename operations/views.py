from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated

from kits.models import Kit

from .models import Operation
from .serializers import OperationSerializer


class OperationPagination(PageNumberPagination):
    page_size = 20


class OperationListView(ListAPIView):
    serializer_class = OperationSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = OperationPagination

    @extend_schema(
        summary="Історія операцій аптечки",
        parameters=[OpenApiParameter("kit_id", int, OpenApiParameter.PATH)],
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Operation.objects.none()
        user = self.request.user
        kits = Kit.objects.filter(Q(owner=user) | Q(members=user)).distinct()
        kit = get_object_or_404(kits, pk=self.kwargs["kit_id"])
        return Operation.objects.filter(kit=kit)
