from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.views import MeView, UserViewSet
from organizations.views import OrganizationViewSet
from patients.views import (
    AllergyViewSet,
    ConsentViewSet,
    DocumentViewSet,
    ImmunizationViewSet,
    ObservationViewSet,
    PatientViewSet,
    card_image,
    resolve_card,
    resolve_card_emergency,
)
from encounters.views import ConditionViewSet, EncounterViewSet, MedicationRequestViewSet
from audit.views import AuditLogViewSet


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    return Response({"status": "ok"})


router = DefaultRouter()
router.register("users", UserViewSet)
router.register("organizations", OrganizationViewSet)
router.register("patients", PatientViewSet)
router.register("allergies", AllergyViewSet)
router.register("observations", ObservationViewSet)
router.register("immunizations", ImmunizationViewSet)
router.register("documents", DocumentViewSet)
router.register("consents", ConsentViewSet)
router.register("encounters", EncounterViewSet)
router.register("conditions", ConditionViewSet)
router.register("prescriptions", MedicationRequestViewSet)
router.register("audit-logs", AuditLogViewSet)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health", health, name="health"),
    path("api/auth/login", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/auth/refresh", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/me", MeView.as_view(), name="me"),
    path("api/resolve/<uuid:card_uuid>/emergency", resolve_card_emergency, name="resolve_card_emergency"),
    path("api/resolve/<uuid:card_uuid>", resolve_card, name="resolve_card"),
    path("api/cards/<uuid:card_uuid>/image", card_image, name="card_image"),
    path("api/fhir/", include("fhir_api.urls")),
    path("api/", include(router.urls)),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
