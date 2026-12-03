from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from kits.views import KitViewSet
from medicines.views import MedicineUsageView, MedicineViewSet, PackageViewSet
from operations.views import OperationListView

router = DefaultRouter()
router.register("kits", KitViewSet, basename="kit")
router.register(r"kits/(?P<kit_pk>\d+)/medicines", MedicineViewSet, basename="kit-medicine")
router.register(
    r"kits/(?P<kit_pk>\d+)/medicines/(?P<medicine_pk>\d+)/packages",
    PackageViewSet,
    basename="medicine-package",
)

urlpatterns = [
    path("api/kits/<int:kit_id>/operations/", OperationListView.as_view(), name="kit-operations"),
    path(
        "api/kits/<int:kit_pk>/medicines/<int:medicine_pk>/use/",
        MedicineUsageView.as_view(),
        name="medicine-use",
    ),
    path("api/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/", include(router.urls)),
]
