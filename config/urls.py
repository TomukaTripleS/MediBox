from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from django.views.generic import TemplateView

from accounts.views import RegisterView
from assistant.views import AssistantView
from kits.views import InvitationViewSet, KitViewSet
from medicines.views import MedicineUsageView, MedicineViewSet, PackageViewSet
from notifications.views import NotificationViewSet
from operations.views import OperationListView

router = DefaultRouter()
router.register("notifications", NotificationViewSet, basename="notification")
router.register("kits", KitViewSet, basename="kit")
router.register("invitations", InvitationViewSet, basename="invitation")
router.register(r"kits/(?P<kit_pk>\d+)/medicines", MedicineViewSet, basename="kit-medicine")
router.register(
    r"kits/(?P<kit_pk>\d+)/medicines/(?P<medicine_pk>\d+)/packages",
    PackageViewSet,
    basename="medicine-package",
)

urlpatterns = [
    path("", TemplateView.as_view(template_name="frontend/index.html"), name="home"),
    path("api/auth/register/", RegisterView.as_view(), name="register"),
    path("api/kits/<int:kit_id>/operations/", OperationListView.as_view(), name="kit-operations"),
    path(
        "api/kits/<int:kit_pk>/medicines/<int:medicine_pk>/use/",
        MedicineUsageView.as_view(),
        name="medicine-use",
    ),
    path("api/kits/<int:kit_pk>/assistant/", AssistantView.as_view(), name="kit-assistant"),
    path("api/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/", include(router.urls)),
]
