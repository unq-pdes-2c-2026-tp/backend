import logging

from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.status import (
    HTTP_404_NOT_FOUND,
    HTTP_204_NO_CONTENT,
    HTTP_405_METHOD_NOT_ALLOWED,
)
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet

from users.managers import UserManager
from users.observability.definitions import (
    user_login_count,
    user_failed_login_count,
    user_creation_count,
)
from users.serializers import (
    UserSerializer,
    LoginSerializer,
    UserLoginSerializer,
    ProfilePictureSerializer,
)

User = get_user_model()
logger = logging.getLogger(__name__)


class UserViewSet(ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [AllowAny]

    def perform_create(self, serializer):
        manager: UserManager = User.objects
        user = manager.create_user(**serializer.validated_data)
        user_type_display = user.get_user_type_display()
        user_creation_count.add(1, {"user_type": user_type_display})

    @action(
        detail=False,
        methods=["post", "delete"],
        url_path="profile-picture",
        permission_classes=[IsAuthenticated],
        parser_classes=[MultiPartParser],
    )
    def profile_picture(self, request):
        if request.method == "POST":
            serializer = ProfilePictureSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)

            user = request.user
            profile_picture = serializer.validated_data["profile_picture"]
            user.profile_picture = profile_picture

            user.save(update_fields=["profile_picture"])

            profile_picture_url = (
                request.build_absolute_uri(user.profile_picture.url)
                if user.profile_picture
                else None
            )

            return Response({"profile_picture": profile_picture_url})

        if request.method == "DELETE":
            user = request.user
            if user.profile_picture:
                user.profile_picture.delete(save=False)
                user.profile_picture = None
                user.save(update_fields=["profile_picture"])
                return Response(status=HTTP_204_NO_CONTENT)
            else:
                return Response(status=HTTP_404_NOT_FOUND)

        return Response(status=HTTP_405_METHOD_NOT_ALLOWED)


class LoginView(ObtainAuthToken):
    serializer_class = LoginSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(
            data=request.data, context={"request": request}
        )
        try:
            serializer.is_valid(raise_exception=True)
        except ValidationError as e:
            user_failed_login_count.add(1)
            logger.info(f"Login error: {e}")
            raise e
        user = serializer.validated_data["user"]
        token, created = Token.objects.get_or_create(user=user)
        user_type_display = user.get_user_type_display()
        user_login_count.add(1, {"user_type": user_type_display})
        logger.info(f"Login for user {user.email} of type {user_type_display}")
        return Response(
            UserLoginSerializer(user, context={"request": request}).data,
            headers={"Authorization": token.key},
        )


class LogoutView(APIView):
    def post(self, request, *args, **kwargs):
        request.auth.delete()
        return Response({"logout": True})
