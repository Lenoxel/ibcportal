# from django.shortcuts import render
import base64
import binascii
import hmac
import json
import os
from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.mail import EmailMessage
from django.utils import timezone

# from calendar import monthrange
from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Case, Count, F, OuterRef, Prefetch, Q, Subquery, Sum, When

from core.models import UserDetails

# from rest_framework.authtoken.models import Token
from django.http import JsonResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.exceptions import NotAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status, permissions
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.views import TokenObtainPairView

from core.auxiliar_functions import (
    get_end_of_ebd_date,
    get_now_datetime_utc,
    get_start_of_day,
    get_sunday_as_date,
    get_today_datetime_utc,
)

# from rest_framework.authtoken.views import ObtainAuthToken
from core.models import (
    Church,
    Event,
    Member,
    MembersUnion,
    NotificationDevice,
    Post,
    Schedule,
    Video,
)
from ebd.models import (
    EBDClass,
    EBDLabelOptions,
    EBDLesson,
    EBDLessonClassDetails,
    EBDPresenceRecord,
    EBDPresenceRecordLabels,
    EBDClassMemberJoinRequest,
)

# from ebd.models import EBDLessonPresenceRecord
from groups.models import Group

from .serializers import (
    BirthdayCelebrationSerializer,
    CongregationSerializer,
    CustomEBDTokenObtainPairSerializer,
    CustomTokenObtainPairSerializer,
    EBDClassSerializer,
    EBDLabelOptionsSerializer,
    EBDLessonSerializer,
    EBDPresenceRecordLabelsSerializer,
    EBDPresenceRecordSerializer,
    EventSerializer,
    GroupSerializer,
    MemberSerializer,
    NotificationDeviceSerializer,
    PersonSerializer,
    PostSerializer,
    ScheduleSerializer,
    UnionCelebrationSerializer,
    VideoSerializer,
    EBDClassMemberJoinRequestSerializer,
)

# from django.core.serializers import serialize


# Token validator and generator
# def token_request(request):
#     try:
#         new_token = Token.objects.get_or_create(user=request.user)
#         return JsonResponse({'token': new_token[0].key}, status=status.HTTP_200_OK)
#     except Exception as message:
# return JsonResponse({'mensagem': 'você não tem permissão.'},
# status=status.HTTP_401_UNAUTHORIZED)

# Generate token for all users
# def create_auth_token(request):
#     try:
#         for user in User.objects.all():
#             Token.objects.get_or_create(user=user)
#         return JsonResponse({'mensagem': 'Todos os usuário têm um token agora'}, status=status.HTTP_200_OK)
#     except Exception as message:
# return JsonResponse({'mensagem': 'você não tem permissão.'},
# status=status.HTTP_401_UNAUTHORIZED)


# Below, the ViewSets that define the view behavior - just to be called by
# api (app ibc).

# class CustomAuthToken(ObtainAuthToken):
#     def post(self, request, *args, **kwargs):
#         serializer = self.serializer_class(data=request.data, context={'request': request})
#         serializer.is_valid(raise_exception=True)
#         user = serializer.validated_data['user']

#         if request.query_params.get('reset_token'):
#             user_token_to_delete = Token.objects.get(user=user)
#             if (user_token_to_delete):
#                 user_token_to_delete.delete()

#         token, created = Token.objects.get_or_create(user=user)

#         return Response({
#             'token': token.key,
#             'user_id': user.pk,
#             'email': user.email,
#             'name': (user.first_name if user.first_name else '') + (' ' if user.first_name and user.last_name else '') + (user.last_name if user.last_name else '')
#         })


class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer


class CustomEBDTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomEBDTokenObtainPairSerializer


class PostViewSet(viewsets.ModelViewSet):
    # one_month_before_period = datetime.today() - timedelta(days=30)
    # two_weeks_before_period = datetime.today() - timedelta(days=14)

    # datetime_now = datetime.now(pytz.timezone('America/Recife')) + timedelta(minutes=8)
    datetime_now = get_now_datetime_utc() + timedelta(minutes=10)

    queryset = Post.objects.filter(
        Q(
            # Q(published_date__gte=two_weeks_before_period),
            Q(published_date__lte=datetime_now)
        )
    ).order_by("-published_date")

    # queryset = Post.objects.filter(
    #     Q (
    #         Q(published_date__gte=two_weeks_before_period),
    #         Q(published_date__lte=datetime_now)
    #     )
    #     |
    #     Q (
    #         Q(published_date__year=datetime_now.year),
    #         Q(published_date__month=datetime_now.month),
    #         Q(published_date__day=datetime_now.day),
    #         Q(published_date__hour__lte=datetime_now.hour)
    #     )
    # ).order_by('-published_date')

    serializer_class = PostSerializer


class MemberViewSet(viewsets.ModelViewSet):
    serializer_class = MemberSerializer

    def get_queryset(self):
        queryset = Member.objects.all()

        group_id = self.request.query_params.get("groupId", None)
        name = self.request.query_params.get("name", None)

        if group_id is not None:
            group = Group.objects.get(pk=group_id)
            queryset = group.members

        if name is not None:
            searched_members = Member.objects.filter(name__icontains=name)
            queryset = searched_members

        return queryset.prefetch_related(
            Prefetch(
                "student",
                queryset=EBDClass.objects.order_by("name"),
                to_attr="_student_classes",
            ),
            Prefetch(
                "teacher",
                queryset=EBDClass.objects.order_by("name"),
                to_attr="_teacher_classes",
            ),
            Prefetch(
                "secretary",
                queryset=EBDClass.objects.order_by("name"),
                to_attr="_secretary_classes",
            ),
        )


class GoogleFormMemberWebhookView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    max_photo_count = 5
    max_photo_size = 10 * 1024 * 1024
    max_total_photo_size = 15 * 1024 * 1024
    allowed_photo_content_types = {
        "image/jpeg",
        "image/png",
        "image/gif",
        "image/webp",
    }

    def post(self, request):
        webhook_secret = settings.GOOGLE_FORM_WEBHOOK_SECRET

        if not webhook_secret:
            return Response(
                {"detail": "Webhook não configurado."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        received_secret = request.headers.get("X-Webhook-Secret", "")
        if not hmac.compare_digest(
            received_secret.encode("utf-8"), webhook_secret.encode("utf-8")
        ):
            return Response(
                {"detail": "Você não tem permissão para acessar este recurso."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not isinstance(request.data, dict):
            return Response(
                {"detail": "O corpo da requisição deve ser um objeto JSON."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        member_data = request.data.get("data")
        if not isinstance(member_data, dict) or not member_data:
            return Response(
                {"detail": 'O campo "data" deve ser um objeto não vazio.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        photos = request.data.get("photos", [])
        if not isinstance(photos, list) or len(photos) > self.max_photo_count:
            return Response(
                {"detail": "O campo 'photos' deve ser uma lista com até 5 imagens."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        attachments = []
        total_photo_size = 0
        for photo in photos:
            if not isinstance(photo, dict):
                return Response(
                    {"detail": "Cada foto deve ser um objeto."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            filename = photo.get("filename")
            content_type = photo.get("contentType")
            encoded_content = photo.get("base64")
            if (
                not isinstance(filename, str)
                or not filename.strip()
                or content_type not in self.allowed_photo_content_types
                or not isinstance(encoded_content, str)
            ):
                return Response(
                    {"detail": "Dados de foto inválidos."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                photo_content = base64.b64decode(encoded_content, validate=True)
            except (binascii.Error, ValueError):
                return Response(
                    {"detail": "A foto contém Base64 inválido."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not photo_content or len(photo_content) > self.max_photo_size:
                return Response(
                    {
                        "detail": "Cada foto deve ter no máximo 10 MB e não pode ser vazia."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            total_photo_size += len(photo_content)
            if total_photo_size > self.max_total_photo_size:
                return Response(
                    {"detail": "O tamanho total das fotos não pode exceder 15 MB."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            safe_filename = os.path.basename(filename.replace("\\", "/"))
            safe_filename = "".join(
                character for character in safe_filename if character.isprintable()
            ).strip()
            if not safe_filename:
                return Response(
                    {"detail": "O nome da foto é inválido."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            attachments.append((safe_filename, photo_content, content_type))

        message = EmailMessage(
            subject="Novo cadastro de membro via formulário Google",
            body=json.dumps(member_data, ensure_ascii=False, indent=2),
            from_email=settings.EMAIL_HOST_USER,
            to=[settings.EMAIL_HOST_USER, *settings.ADMIN_EMAILS],
        )
        for attachment in attachments:
            message.attach(*attachment)

        email_sent = message.send(fail_silently=False)

        if email_sent != 1:
            return Response(
                {"detail": "Não foi possível enviar o email."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response(
            {"detail": "Cadastro enviado por email."},
            status=status.HTTP_200_OK,
        )


class PeopleViewSet(viewsets.ModelViewSet):
    serializer_class = PersonSerializer
    http_method_names = ["get"]

    def get_queryset(self):
        user = self.request.user

        if user.is_anonymous or user.pk is None:
            raise NotAuthenticated({"message": "Usuário não identificado."})

        if (
            user.is_superuser
            or user.groups.filter(name="Secretaria da Igreja").exists()
            or user.groups.filter(name="Superintendência").exists()
            or user.groups.filter(name="Admin").exists()
        ):
            class_id = self.request.query_params.get("classId", None)

            if class_id:
                students_ids = EBDClass.objects.filter(pk=class_id).values_list(
                    "students", flat=True
                )
                teachers_ids = EBDClass.objects.filter(pk=class_id).values_list(
                    "teachers", flat=True
                )
                secretaries_ids = EBDClass.objects.filter(pk=class_id).values_list(
                    "secretaries", flat=True
                )

                return Member.objects.filter(
                    Q(id__in=students_ids)
                    | Q(id__in=teachers_ids)
                    | Q(id__in=secretaries_ids)
                ).order_by("name")

            return Member.objects.filter(
                Q(church_relation="membro") | Q(ebd_relation="aluno")
            ).order_by("name")

        member_id = Member.objects.get(user__pk=user.pk).id

        ebd_class = EBDClass.objects.filter(
            Q(teachers__id__in=[member_id]) | Q(secretaries__id__in=[member_id])
        ).first()

        if not ebd_class:
            return []

        students_ids = EBDClass.objects.filter(pk=ebd_class.pk).values_list(
            "students", flat=True
        )
        teachers_ids = EBDClass.objects.filter(pk=ebd_class.pk).values_list(
            "teachers", flat=True
        )
        secretaries_ids = EBDClass.objects.filter(pk=ebd_class.pk).values_list(
            "secretaries", flat=True
        )

        return Member.objects.filter(
            Q(id__in=students_ids) | Q(id__in=teachers_ids) | Q(id__in=secretaries_ids)
        ).order_by("name")

    # Cria a rota api/ebd/people/{pk}/history
    @action(detail=True, url_path="history", url_name="student_ebd_history")
    def get_student_ebd_history(self, request, pk=None):
        start_date = request.query_params.get(
            "startDate",
            get_start_of_day(get_today_datetime_utc() - timedelta(days=360)),
        )
        end_date = request.query_params.get(
            "endDate", get_end_of_ebd_date(get_now_datetime_utc())
        )

        student_presences_history = (
            EBDPresenceRecord.objects.filter(
                Q(person__pk=pk)
                & Q(Q(lesson__date__gte=start_date), Q(lesson__date__lte=end_date))
            )
            .values(
                "attended",
                "justification",
                "register_on",
                "register_by",
                student_name=F("person__name"),
                class_name=F("ebd_class__name"),
                lesson_title=F("lesson__title"),
                lesson_date=F("lesson__date"),
            )
            .order_by("-lesson__date")
            .distinct("lesson__date")
        )

        return Response(student_presences_history)


class BirthdayCelebrationViewSet(viewsets.ModelViewSet):
    serializer_class = BirthdayCelebrationSerializer

    def get_queryset(self):
        month_birthdays = Member.objects.filter(
            Q(date_of_birth__month=get_now_datetime_utc().month)
        )

        return month_birthdays


class UnionCelebrationViewSet(viewsets.ModelViewSet):
    queryset = MembersUnion.objects.filter(
        Q(union_date__month=get_now_datetime_utc().month)
    )

    serializer_class = UnionCelebrationSerializer


class VideoViewSet(viewsets.ModelViewSet):
    queryset = Video.objects.order_by("-registering_date")[0:10]
    serializer_class = VideoSerializer


class ScheduleViewSet(viewsets.ModelViewSet):
    one_week_after_period = get_today_datetime_utc() + timedelta(days=7)
    one_week_before_period = get_today_datetime_utc() - timedelta(days=7)
    queryset = Schedule.objects.filter(
        Q(start_date__gte=one_week_before_period),
        Q(start_date__lte=one_week_after_period),
    ).order_by("-start_date")
    serializer_class = ScheduleSerializer


class GroupViewSet(viewsets.ModelViewSet):
    queryset = Group.objects.all().order_by("general_category", "name")
    serializer_class = GroupSerializer


class CongregationViewSet(viewsets.ModelViewSet):
    queryset = Church.objects.filter(is_congregation=True).order_by("name")
    serializer_class = CongregationSerializer


class EventViewSet(viewsets.ModelViewSet):
    three_months_period = get_today_datetime_utc() + timedelta(days=90)
    datetime_now = get_now_datetime_utc()
    queryset = Event.objects.filter(
        Q(
            Q(start_date__day=datetime_now.day),
            Q(start_date__month=datetime_now.month),
            Q(start_date__year=datetime_now.year),
        )
        | Q(Q(start_date__lte=datetime_now), Q(end_date__gte=datetime_now))
        | Q(Q(start_date__gte=datetime_now), Q(start_date__lte=three_months_period))
    ).order_by("start_date")
    serializer_class = EventSerializer


@api_view(["GET", "POST"])
def device(request, format=None):
    if request.method == "GET":
        devices = NotificationDevice.objects.all()
        serializer = NotificationDeviceSerializer(devices, many=True)
        return Response(serializer.data)

    if request.method == "POST":
        new_device_id = request.data.get("device_id")
        possible_registered_device = (
            NotificationDevice.objects.filter(device_id=new_device_id)
            .values_list("device_id", flat=True)
            .distinct()
        )
        possible_registered_device = list(possible_registered_device)

        if len(possible_registered_device) == 0:
            serializer = NotificationDeviceSerializer(data=request.data)
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        else:
            return Response(status=status.HTTP_409_CONFLICT)


# class EBDClassPresencesView(generics.ListAPIView):
#     def get_queryset(self):
#         class_id = str(self.kwargs['class_id']) if self.kwargs['class_id'] is not None else None;
#         lesson_date = self.request.query_params.get('lessonDate', None)

#         if not class_id:
#             raise ValidationError('id da classe não informado.', code=400)
#         elif lesson_date:
#             if self.request.user.is_superuser or self.request.user.groups.filter(name='Secretaria da Igreja').exists() or self.request.user.groups.filter(name='Superintendência').exists() or user.groups.filter(name='Superintendência').exists() or self.request.user.groups.filter(name='Secretários de classes de EBD').exists():
#                 data = EBDLessonPresenceRecord.class_id_index.query(class_id, EBDLessonPresenceRecord.lesson_date == lesson_date)
#             else:
#                 raise ValidationError({'message': 'você não tem permissão para acessar esse recurso.'}, code=403)
#         else:
#             if self.request.user.is_superuser or self.request.user.groups.filter(name='Secretaria da Igreja').exists() or self.request.user.groups.filter(name='Superintendência').exists():
#                 data = EBDLessonPresenceRecord.class_id_index.query(class_id)
#             else:
#                 raise ValidationError({'message': 'você não tem permissão para acessar esse recurso.'}, code=403)

#         return data

#     def get_serializer_class(self):
#         serializer = EBDLessonPresenceRecordSerializer
#         return serializer

# class EBDUserPresencesView(generics.ListAPIView):
#     def get_queryset(self):
#         user_id = str(self.kwargs['user_id']) if self.kwargs['user_id'] is not None else None;
#         lesson_date = self.request.query_params.get('lessonDate', None)

#         if not user_id:
#             raise ValidationError('id do usuário não informado.', code=400)
#         elif lesson_date:
#             if self.request.user.is_superuser or self.request.user.groups.filter(name='Secretaria da Igreja').exists() or self.request.user.groups.filter(name='Superintendência').exists() or user.groups.filter(name='Superintendência').exists() or self.request.user.groups.filter(name='Secretários de classes de EBD').exists():
#                 data = EBDLessonPresenceRecord.query(lesson_date, EBDLessonPresenceRecord.user_id == user_id, scan_index_forward = True)
#             else:
#                 raise ValidationError({'message': 'você não tem permissão para acessar esse recurso.'}, code=403)
#         else:
#             if self.request.user.is_superuser or self.request.user.groups.filter(name='Secretaria da Igreja').exists() or self.request.user.groups.filter(name='Superintendência').exists():
#                 data = EBDLessonPresenceRecord.user_id_index.query(user_id, scan_index_forward = True)
#             else:
#                 raise ValidationError({'message': 'você não tem permissão para acessar esse recurso.'}, code=403)

#         return data

#     def get_serializer_class(self):
#         serializer = EBDLessonPresenceRecordSerializer
#         return serializer

# class EBDPresencesAnalyticsView(generics.ListAPIView):
#     def get_queryset(self):
#         sundays_before_quantity = self.request.query_params.get('sundaysBeforeQuantity', None)
#         lesson_date = self.request.query_params.get('lessonDate', None)

#         if lesson_date:
#             if self.request.user.is_superuser or self.request.user.groups.filter(name='Secretaria da Igreja').exists() or self.request.user.groups.filter(name='Superintendência').exists():
#                 data = EBDLessonPresenceRecord.query(lesson_date, scan_index_forward = True)
#             else:
#                 raise ValidationError({'message': 'você não tem permissão para acessar esse recurso.'}, code=403)
#         elif sundays_before_quantity:
#             if self.request.user.is_superuser or self.request.user.groups.filter(name='Secretaria da Igreja').exists() or self.request.user.groups.filter(name='Superintendência').exists():
#                 data = []
#                 for sundays_before in range(int(sundays_before_quantity)):
#                     sunday_before_date =  get_sunday(sundays_before)

#                     for item in EBDLessonPresenceRecord.church_lesson_date_index.query('ibcc2', EBDLessonPresenceRecord.lesson_date == get_sunday(sundays_before), scan_index_forward = True):
#                         data.append(item)
#             else:
#                 raise ValidationError({'message': 'você não tem permissão para acessar esse recurso.'}, code=403)
#         else:
#             data = []

#         return data

#     def get_serializer_class(self):
#         serializer = EBDLessonPresenceRecordSerializer
#         return serializer


class UpdateUserDetailsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request, user_id):
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response(
                {"error": "Usuário não encontrado"}, status=status.HTTP_404_NOT_FOUND
            )

        if request.user != user:
            raise PermissionDenied("Você não tem permissão para alterar este usuário")

        data = request.data
        user_updated_fields = []
        member_updated_fields = []

        member = Member.objects.filter(user=user).first()

        if "email" in data:
            user.email = data["email"]
            user_updated_fields.append("email")

            if member:
                member.email = data["email"]
                member_updated_fields.append("email")

        if "whatsapp" in data:
            if member:
                member.whatsapp = data["whatsapp"]
                member_updated_fields.append("whatsapp")

        if "password" in data:
            user.set_password(data["password"])
            user_updated_fields.append("password")

            password_changed_at = timezone.now()

            try:
                user.details.password_changed_at = password_changed_at
                user.details.save()
            except UserDetails.DoesNotExist:
                UserDetails.objects.create(
                    user=user, password_changed_at=password_changed_at
                )

        if len(user_updated_fields) > 0:
            user.save(update_fields=user_updated_fields)

        if member and len(member_updated_fields) > 0:
            member.save(update_fields=member_updated_fields)

        return Response(
            {"message": "Usuário atualizado com sucesso!"}, status=status.HTTP_200_OK
        )


class EBDClassViewSet(viewsets.ModelViewSet):
    http_method_names = ["get", "delete", "patch", "post"]
    queryset = EBDClass.objects.all().order_by("name")
    serializer_class = EBDClassSerializer

    # Cria a rota api/ebd/classes/{pk}/members/request-to-join para solicitar a entrada de um membro na classe
    @action(
        detail=True,
        methods=["post"],
        url_path=r"members/request-to-join",
        url_name="request_member_to_join_class",
    )
    def request_member_to_join_class(self, request, pk=None):
        ebd_class = self.get_object()

        permission_denied_message = (
            "Você não tem permissão para solicitar a entrada de membros nesta classe."
        )

        if not request.user.is_authenticated:
            raise PermissionDenied(permission_denied_message)

        if not request.user.is_superuser:
            request_user_member = Member.objects.filter(user=request.user).first()

            if request_user_member is None or not (
                ebd_class.secretaries.filter(pk=request_user_member.pk).exists()
                or ebd_class.teachers.filter(pk=request_user_member.pk).exists()
            ):
                raise PermissionDenied(permission_denied_message)

        member_id = request.data.get("member_id")

        if not member_id:
            return Response(
                {"message": "O campo 'member_id' é obrigatório."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        member = Member.objects.filter(pk=member_id).first()

        if member is None:
            return Response(
                {"message": "Membro não encontrado."},
                status=status.HTTP_404_NOT_FOUND,
            )

        ebd_class_member_type = request.data.get("ebd_class_member_type")
        valid_types = ["student", "teacher", "secretary"]

        if ebd_class_member_type not in valid_types:
            return Response(
                {"message": "O tipo de membro da classe EBD não é válido."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if (
            ebd_class_member_type == "student"
            and ebd_class.students.filter(pk=member.pk).exists()
        ):
            return Response(
                {"message": "Membro já é aluno desta classe."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if (
            ebd_class_member_type == "teacher"
            and ebd_class.teachers.filter(pk=member.pk).exists()
        ):
            return Response(
                {"message": "Membro já é professor desta classe."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if (
            ebd_class_member_type == "secretary"
            and ebd_class.secretaries.filter(pk=member.pk).exists()
        ):
            return Response(
                {"message": "Membro já é secretário desta classe."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        existing_member_join_request = EBDClassMemberJoinRequest.objects.filter(
            member=member,
            status="pending",
        ).first()

        if existing_member_join_request:
            member_type_map = {
                "student": "aluno",
                "teacher": "professor",
                "secretary": "secretário",
            }

            return Response(
                {
                    "message": f"Já existe uma solicitação pendente para {member.name} como {member_type_map[existing_member_join_request.ebd_class_member_type]} na classe {existing_member_join_request.ebd_class.name}."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        EBDClassMemberJoinRequest.objects.create(
            ebd_class=ebd_class,
            member=member,
            ebd_class_member_type=ebd_class_member_type,
            requested_by=request.user,
        )

        ebd_class_member_is_already_in = EBDClass.objects.filter(
            Q(students__id=member.pk)
            | Q(teachers__id=member.pk)
            | Q(secretaries__id=member.pk)
        ).first()

        return Response(
            {
                "message": "Solicitação de entrada na classe enviada com sucesso!",
                "detail": {
                    "class_id": ebd_class.pk,
                    "ebd_class_member_is_already_in": (
                        {
                            "id": ebd_class_member_is_already_in.pk,
                            "name": ebd_class_member_is_already_in.name,
                        }
                        if ebd_class_member_is_already_in
                        else None
                    ),
                },
            },
            status=status.HTTP_201_CREATED,
        )

    # Cria a rota api/ebd/classes/{pk}/members/requests para listar as solicitações de entrada na classe
    @action(
        detail=True,
        methods=["get"],
        url_path=r"members/requests",
    )
    def list_member_join_requests(self, request, pk=None):
        ebd_class = self.get_object()

        permission_denied_message = "Você não tem permissão para visualizar as solicitações de entrada nesta classe."

        if not request.user.is_authenticated:
            raise PermissionDenied(permission_denied_message)

        if not request.user.is_superuser:
            request_user_member = Member.objects.filter(user=request.user).first()

            if request_user_member is None or not (
                ebd_class.secretaries.filter(pk=request_user_member.pk).exists()
                or ebd_class.teachers.filter(pk=request_user_member.pk).exists()
            ):
                raise PermissionDenied(permission_denied_message)

        join_requests = EBDClassMemberJoinRequest.objects.filter(
            ebd_class=ebd_class,
        ).order_by(
            Case(
                When(status="pending", then=0),
                default=1,
            ),
            "-request_date",
        )

        serializer = EBDClassMemberJoinRequestSerializer(join_requests, many=True)

        return Response(serializer.data)

    # Cria a rota api/ebd/classes/{pk}/members/{member_id} para remover um membro da classe
    @action(
        detail=True,
        methods=["delete"],
        url_path=r"members/(?P<member_id>\d+)",
        url_name="remove_member_from_class",
    )
    def remove_member_from_class(self, request, pk=None, member_id=None):
        ebd_class = self.get_object()

        permission_denied_message = (
            "Você não tem permissão para remover membros desta classe."
        )

        if not request.user.is_authenticated:
            raise PermissionDenied(permission_denied_message)

        if not request.user.is_superuser:
            request_user_member = Member.objects.filter(user=request.user).first()

            if request_user_member is None or not (
                ebd_class.secretaries.filter(pk=request_user_member.pk).exists()
                or ebd_class.teachers.filter(pk=request_user_member.pk).exists()
            ):
                raise PermissionDenied(permission_denied_message)

        is_student = False
        is_teacher = False
        is_secretary = False

        member = ebd_class.students.filter(pk=member_id).first()

        if member is not None:
            ebd_class.students.remove(member)
            is_student = True

        member = ebd_class.teachers.filter(pk=member_id).first()

        if member is not None:
            ebd_class.teachers.remove(member)
            is_teacher = True

        member = ebd_class.secretaries.filter(pk=member_id).first()

        if member is not None:
            ebd_class.secretaries.remove(member)
            is_secretary = True

        if not is_student and not is_teacher and not is_secretary:
            return Response(
                {"message": "Membro não encontrado nesta classe."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(status=status.HTTP_204_NO_CONTENT)

    # Cria a rota api/ebd/classes/{pk}/members/{member_id}/ebd-relation para alterar a relação do membro com a EBD
    @action(
        detail=True,
        methods=["patch"],
        url_path=r"members/(?P<member_id>\d+)/ebd-relation",
        url_name="change_member_ebd_relation",
    )
    def change_member_ebd_relation(self, request, pk=None, member_id=None):
        ebd_class = self.get_object()

        permission_denied_message = (
            "Você não tem permissão para alterar a relação dessa pessoa com a EBD."
        )

        if not request.user.is_authenticated:
            raise PermissionDenied(permission_denied_message)

        if not request.user.is_superuser:
            request_user_member = Member.objects.filter(user=request.user).first()

            if request_user_member is None or not (
                ebd_class.secretaries.filter(pk=request_user_member.pk).exists()
                or ebd_class.teachers.filter(pk=request_user_member.pk).exists()
            ):
                raise PermissionDenied(permission_denied_message)

        target_member = ebd_class.students.filter(pk=member_id).first()

        if target_member is None:
            target_member = ebd_class.secretaries.filter(pk=member_id).first()

            if target_member is None:
                return Response(
                    {
                        "message": "Membro (aluno ou secretário) não encontrado nesta classe."
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

        new_relation = request.data.get("ebd_relation")

        if new_relation not in [None, "aluno", "visitante"]:
            return Response(
                {
                    "message": "A relação do membro com a EBD deve ser 'aluno' ou 'visitante'."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if new_relation is None:
            if target_member.ebd_relation == "aluno":
                new_relation = "visitante"
            else:
                new_relation = "aluno"

        target_member.ebd_relation = new_relation

        target_member.save(update_fields=["ebd_relation"])

        return Response(
            {
                "id": target_member.pk,
                "ebd_relation": target_member.ebd_relation,
                "message": f"Relação do membro com a EBD atualizada para {new_relation} com sucesso!",
            },
            status=status.HTTP_200_OK,
        )


class EBDLessonViewSet(viewsets.ModelViewSet):
    queryset = EBDLesson.objects.all().order_by("-date")
    serializer_class = EBDLessonSerializer

    # Cria a rota api/ebd/lessons/{pk}/classes
    @action(detail=True, url_path="classes", url_name="classes_by_lesson")
    def get_classes_by_lesson(self, request, pk=None):
        # ebd_lesson = self.get_object()
        ebd_classes = (
            EBDPresenceRecord.objects.filter(lesson__pk=pk)
            .values(
                class_id=F("ebd_class__id"),
                class_name=F("ebd_class__name"),
                lesson_title=F("lesson__title"),
            )
            .order_by("class_name")
            .distinct("class_name")
        )

        for ebd_class in ebd_classes:
            try:
                ebd_class["details"] = EBDLessonClassDetails.objects.filter(
                    lesson__pk=pk, ebd_class__pk=ebd_class["class_id"]
                ).values("visitors_quantity", "money_raised")[0]
            except Exception:
                print(
                    'Erro em "for ebd_class in ebd_classes" de "get_classes_by_lesson"'
                )

        return Response(ebd_classes)

    # Cria a rota api/ebd/lessons/{pk}/classes/{class_id}/details [GET, PUT]
    @action(
        detail=True,
        url_path=r"classes/(?P<class_id>\d+)/details",
        url_name="class_lesson_details",
        methods=["get", "put"],
    )
    def class_lesson_details(self, request, pk=None, class_id=None):
        if request.method == "GET":
            try:
                class_lesson_details = EBDLessonClassDetails.objects.filter(
                    lesson=pk, ebd_class=class_id
                ).values("visitors_quantity", "money_raised")[0]
                return Response(class_lesson_details)
            except ObjectDoesNotExist:
                return Response(
                    {"message": "Não existe detalhes dessa lição nessa classe"},
                    status=status.HTTP_404_NOT_FOUND,
                )

        if request.method == "PUT":
            try:
                class_lesson_details = EBDLessonClassDetails.objects.get(
                    lesson=pk, ebd_class=class_id
                )
                class_lesson_details.save_details(request.data)
                return Response(
                    {
                        "message": "Detalhes da classe, na lição, atualizadas com sucesso!"
                    }
                )
            except ObjectDoesNotExist:
                return Response(
                    {"message": "Não existe detalhes dessa lição nessa classe"},
                    status=status.HTTP_404_NOT_FOUND,
                )

        return Response(
            {"message": "Método http não implementado"},
            status=status.HTTP_501_NOT_IMPLEMENTED,
        )

    # Cria a rota api/ebd/lessons/{pk}/classes/{class_id}/presences
    @action(
        detail=True,
        url_path=r"classes/(?P<class_id>\d+)/presences",
        url_name="presences_by_class_and_lesson",
    )
    def get_presences_by_class_and_lesson(self, request, pk=None, class_id=None):
        student_presences = (
            EBDPresenceRecord.objects.filter(lesson__pk=pk, ebd_class__pk=class_id)
            .values(
                "id",
                "attended",
                "justification",
                "register_on",
                "person_id",
                person_name=F("person__name"),
                person_nickname=F("person__nickname"),
                person_ebd_relation=F("person__ebd_relation"),
                person_picture=F("person__picture"),
                lesson_title=F("lesson__title"),
            )
            .order_by("person__name")
        )

        for student_presence in student_presences:
            is_teacher = (
                len(
                    list(
                        EBDClass.objects.filter(
                            pk=class_id,
                            teachers__id__in=[student_presence.get("person_id")],
                        ).values("id")
                    )
                )
                > 0
            )
            is_secretary = (
                len(
                    list(
                        EBDClass.objects.filter(
                            pk=class_id,
                            secretaries__id__in=[student_presence.get("person_id")],
                        ).values("id")
                    )
                )
                > 0
            )
            student_presence["is_teacher"] = is_teacher
            student_presence["is_secretary"] = is_secretary
            student_presence["person_picture"] = (
                "{}/{}".format(
                    os.getenv("CLOUDINARY_BASE_URL"), student_presence["person_picture"]
                )
                if student_presence["person_picture"]
                else None
            )

            labels = EBDPresenceRecordLabels.objects.filter(
                ebd_presence_record__id=student_presence.get("id")
            ).values(
                label_id=F("ebd_label_option__id"),
                label_title=F("ebd_label_option__title"),
                label_type=F("ebd_label_option__type"),
            )
            student_presence["labels"] = labels
            student_presence["labelIds"] = map(
                lambda label: label.get("label_id"), labels
            )
            student_presence["labels_to_remove"] = []

        return Response(student_presences)

    # Cria a rota api/ebd/lessons/{pk}/classes/{class_id}/presences/{presence_id}
    @action(
        detail=True,
        url_path=r"classes/(?P<class_id>\d+)/presences/(?P<presence_id>\d+)",
        url_name="update_presence_record",
        methods=["put"],
    )
    def update_presence_record(self, request, pk=None, class_id=None, presence_id=None):
        try:
            ebd_presence_record = EBDPresenceRecord.objects.get(pk=presence_id)
        except ObjectDoesNotExist:
            return Response(
                {"message": "Não existe uma preseça registrada com esse id"},
                status=status.HTTP_404_NOT_FOUND,
            )

        ebd_presence_record.save_presence_record(request.data, request.user)

        for label in request.data.get("labels"):
            ebd_label_option = EBDLabelOptions.objects.get(pk=label.get("id"))

            try:
                presence_record_label = EBDPresenceRecordLabels.objects.get(
                    ebd_presence_record__id=presence_id,
                    ebd_label_option__id=label.get("id"),
                )
            except ObjectDoesNotExist:
                presence_record_label = EBDPresenceRecordLabels.objects.create(
                    ebd_presence_record=ebd_presence_record,
                    ebd_label_option=ebd_label_option,
                )

            presence_record_label.save_presence_record_label(
                {
                    "ebd_presence_record": ebd_presence_record,
                    "ebd_label_option": ebd_label_option,
                }
            )

        for label_to_remove in request.data.get("labels_to_remove"):
            try:
                presence_record_label = EBDPresenceRecordLabels.objects.get(
                    ebd_presence_record__id=presence_id,
                    ebd_label_option__id=label_to_remove.get("id"),
                )
                presence_record_label.delete_presence_record_label()
            except ObjectDoesNotExist:
                pass

        return Response({"message": "Registro de presença atualizado com sucesso!"})


class EBDPresenceViewSet(viewsets.ModelViewSet):
    serializer_class = EBDPresenceRecordSerializer

    def get_queryset(self):
        # return EBDPresenceRecord.objects.all()

        return EBDPresenceRecord.objects.raw(
            """
            SELECT * from ebd_EBDPresenceRecord
        """
        )

        # lesson_date = self.request.query_params.get('lessonDate', None)
        # classId = self.request.query_params.get('classId', None)def get_queryset
        # ).order_by('-creation_date', 'ebd_class', 'student')

        # return queryset


class EBDLabelOptionsViewSet(viewsets.ModelViewSet):
    queryset = EBDLabelOptions.objects.all().order_by("-type")
    serializer_class = EBDLabelOptionsSerializer


class EBDPresenceRecordLabelsViewSet(viewsets.ModelViewSet):
    queryset = EBDPresenceRecordLabels.objects.all().order_by(
        "-ebd_presence_record__lesson__date", "ebd_presence_record__person__name"
    )
    serializer_class = EBDPresenceRecordLabelsSerializer


# Equivalente a todo o card de "Números Gerais" no app


class EBDAnalyticsPresenceCountsViewSet(viewsets.ViewSet):
    def list(self, request):
        current_year = date.today().year

        lessons_count = EBDLesson.objects.filter(date__year=current_year).count()
        students_count = EBDPresenceRecord.objects.filter(
            register_on__year=current_year, attended=True
        ).count()
        visitors_count = EBDLessonClassDetails.objects.filter(
            lesson__date__year=current_year
        ).aggregate(total_visitors=Sum("visitors_quantity"))["total_visitors"]

        return Response(
            {
                "lessons_count": lessons_count or 0,
                "students_count": students_count or 0,
                "visitors_count": visitors_count or 0,
            }
        )


# Equivalente a todo o card de "Acompanhamento de Presença por Domingo" no app
class EBDAnalyticsPresenceHistoryViewSet(viewsets.ViewSet):
    def list(self, request):
        date_to_compare = get_sunday_as_date(6)

        presences = Count("attended", filter=Q(attended=True))
        absences = Count("attended", filter=Q(attended=False))

        presence_history = (
            EBDPresenceRecord.objects.values(
                lesson_date=F("lesson__date"), lesson_title=F("lesson__title")
            )
            .annotate(presences=presences)
            .annotate(absences=absences)
            .filter(
                lesson__date__gte=date_to_compare,
                lesson__date__lte=datetime.today().date(),
            )
            .order_by("lesson_date")
        )

        return Response(presence_history)


# Equivalente ao grupo de cards agrupados por classe, mostrando a
# quantidade de matriculados, presentes, ausentes e visitantes, em um
# determinado Domingo selecionado ou a média considerando todos os
# domingos dentro de um período de datas


class EBDAnalyticsPresenceClassesViewSet(viewsets.ViewSet):
    def list(self, request):
        start_date: str = self.request.query_params.get("startDate", None)
        end_date: str = self.request.query_params.get("endDate", None)
        month: str = self.request.query_params.get("month", None)
        day: str = self.request.query_params.get("day", None)

        filter_by_period = False

        if start_date and end_date:
            filter_by_period = True

            now = get_now_datetime_utc().date()

            start_year, start_month, start_day = start_date.split("-")
            filtered_start_date = now.replace(
                year=int(start_year), month=int(start_month), day=int(start_day)
            )

            end_year, end_month, end_day = end_date.split("-")
            filtered_end_date = now.replace(
                year=int(end_year), month=int(end_month), day=int(end_day)
            )
        elif day and month:
            now = get_now_datetime_utc().date()
            filtered_lesson_date = now.replace(month=int(month), day=int(day))
        else:
            filtered_lesson_date = get_sunday_as_date(0)

        # magazines = Subquery(
        #     EBDPresenceRecordLabels.objects.filter(
        #         ebd_presence_record__ebd_class__name=OuterRef('class_name'),
        #         ebd_presence_record__lesson__title=OuterRef('lesson_name'),
        #         ebd_label_option__title__icontains='trouxe revista'
        #     ).values()
        # )

        if filter_by_period:
            lessons_quantity = 0
            date_to_increment = filtered_start_date
            while date_to_increment <= filtered_end_date:
                lessons_quantity = (
                    lessons_quantity + 1
                    if date_to_increment.weekday() == 6
                    else lessons_quantity
                )
                date_to_increment = date_to_increment + timedelta(days=1)

            presences = Count(Case(When(attended=True, then=1)))
            absences = Count(Case(When(attended=False, then=1)))

            presence_classes = (
                EBDPresenceRecord.objects.values(
                    class_id=F("ebd_class__id"),
                    class_name=F("ebd_class__name"),
                    is_active=F("ebd_class__is_active"),
                )
                .annotate(
                    presences=presences,
                    absences=absences,
                    registered=absences + presences,
                )
                .filter(
                    Q(
                        Q(lesson__date__range=(filtered_start_date, filtered_end_date)),
                        Q(is_active=True),
                    )
                )
                .order_by("class_name")
            )

            (
                best_frequency,
                best_frequency_class,
                worst_frequency,
                worst_frequency_class,
            ) = (0, None, 100, None)

            for presence_class in presence_classes:
                presence_class["presences"] = round(
                    presence_class["presences"] / lessons_quantity, 2
                )
                presence_class["absences"] = round(
                    presence_class["absences"] / lessons_quantity, 2
                )
                presence_class["registered"] = round(
                    presence_class["registered"] / lessons_quantity, 2
                )

                presence_class["frequency"] = round(
                    (presence_class["presences"] * 100)
                    / (presence_class["presences"] + presence_class["absences"]),
                    2,
                )
                if presence_class["frequency"] > best_frequency:
                    best_frequency = presence_class["frequency"]
                    best_frequency_class = presence_class["class_id"]
                if presence_class["frequency"] < worst_frequency:
                    worst_frequency = presence_class["frequency"]
                    worst_frequency_class = presence_class["class_id"]
        else:
            presences = Count("attended", filter=Q(attended=True))
            absences = Count("attended", filter=Q(attended=False))
            visitors = Subquery(
                EBDLessonClassDetails.objects.filter(
                    ebd_class__name=OuterRef("class_name"),
                    lesson__pk=OuterRef("lesson_identifier"),
                ).values("visitors_quantity")
            )

            presence_classes = (
                EBDPresenceRecord.objects.values(
                    class_name=F("ebd_class__name"),
                    class_id=F("ebd_class__id"),
                    lesson_name=F("lesson__title"),
                    lesson_identifier=F("lesson__pk"),
                    lesson_date=F("lesson__date"),
                )
                .annotate(registered=absences + presences)
                .annotate(presences=presences)
                .annotate(absences=absences)
                .filter(
                    Q(
                        Q(lesson__date=filtered_lesson_date),
                        Q(ebd_class__is_active=True),
                    )
                )
                .annotate(visitors=visitors)
                .order_by("class_name")
            )

            (
                best_frequency,
                best_frequency_class,
                worst_frequency,
                worst_frequency_class,
            ) = (0, None, 100, None)

            for presence_class in presence_classes:
                presence_class["frequency"] = round(
                    (presence_class["presences"] * 100)
                    / (presence_class["presences"] + presence_class["absences"]),
                    2,
                )
                if presence_class["frequency"] > best_frequency:
                    best_frequency = presence_class["frequency"]
                    best_frequency_class = presence_class["class_id"]
                if presence_class["frequency"] < worst_frequency:
                    worst_frequency = presence_class["frequency"]
                    worst_frequency_class = presence_class["class_id"]

                    presence_class["magazines"] = (
                        EBDPresenceRecordLabels.objects.filter(
                            ebd_presence_record__ebd_class__name=presence_class[
                                "class_name"
                            ],
                            ebd_presence_record__lesson__title=presence_class[
                                "lesson_name"
                            ],
                            ebd_label_option__title__icontains="trouxe revista",
                        ).count()
                    )

        return Response(
            {
                "best_frequency_class": best_frequency_class,
                "worst_frequency_class": worst_frequency_class,
                "classes": presence_classes,
            }
        )


class EBDAnalyticsPresenceUsersViewSet(viewsets.ViewSet):
    def list(self, request):
        year_param = request.query_params.get("year", None)
        try:
            year = int(year_param) if year_param is not None else date.today().year
        except Exception:
            year = date.today().year

        start_date = get_start_of_day(date(year, 1, 1))
        end_date = get_end_of_ebd_date(date(year, 12, 31))

        exemplary_count = request.query_params.get("exemplaryCount", 15)
        worrying_count = request.query_params.get("worryingCount", 15)

        exemplary_students = []

        for exemplary_student_by_frequence in Member.objects.raw(
            """SELECT members.id id, members.id person_id, members.name person_name, ebd_class.name class_name, members.picture person_picture, COUNT(CASE WHEN attended = True THEN 1 END) count
            FROM ebd_ebdpresencerecord ebd_presence_record
            INNER JOIN core_member members
            ON members.id = ebd_presence_record.Person_id
            INNER JOIN ebd_ebdclass ebd_class
            ON ebd_class.id = ebd_presence_record.ebd_class_id
            WHERE ebd_presence_record.register_on BETWEEN %s AND %s
            group by ebd_class.name, members.id
            order BY count desc limit %s""",
            params=[start_date, end_date, exemplary_count],
        ):
            exemplary_students.append(
                {
                    "person_id": exemplary_student_by_frequence.person_id,
                    "person_name": exemplary_student_by_frequence.person_name,
                    "person_picture": (
                        "{}/{}".format(
                            os.getenv("CLOUDINARY_BASE_URL"),
                            exemplary_student_by_frequence.person_picture,
                        )
                        if exemplary_student_by_frequence.person_picture
                        else None
                    ),
                    "class_name": exemplary_student_by_frequence.class_name,
                    "infos": [
                        {
                            "title": "Presenças",
                            "type": "positive",
                            "count": exemplary_student_by_frequence.count,
                        }
                    ],
                }
            )

        exemplary_student_ids = [student["person_id"] for student in exemplary_students]

        for exemplary_student_label in Member.objects.raw(
            """select person.id id, person.id person_id, person.name person_name, label_option.title label, label_option.type label_type, COUNT(label_option) count
            from ebd_ebdpresencerecordlabels presence_record_label
            inner join ebd_ebdlabeloptions label_option
            on label_option.id = presence_record_label.ebd_label_option_id
            inner join ebd_ebdpresencerecord presence_record
            on presence_record.id = presence_record_label.ebd_presence_record_id
            inner join core_member person
            on person.id = presence_record.person_id
            WHERE presence_record_label.creation_date BETWEEN %s AND %s
            AND person.id = ANY(%s)
            group by person.id, label_option.id
            order by person_name ASC, label_type DESC""",
            params=[start_date, end_date, exemplary_student_ids],
        ):
            temp_exemplary_student = next(
                (
                    student
                    for student in exemplary_students
                    if student["person_id"] == exemplary_student_label.person_id
                ),
                None,
            )
            if temp_exemplary_student:
                temp_exemplary_student["infos"].append(
                    {
                        "title": exemplary_student_label.label,
                        "type": exemplary_student_label.label_type,
                        "count": exemplary_student_label.count,
                    }
                )

        worrying_students = []

        for worrying_student_by_frequence in Member.objects.raw(
            """SELECT members.id id, members.id person_id, members.name person_name, ebd_class.name class_name, members.picture person_picture, COUNT(CASE WHEN attended = False THEN 1 END) count
            FROM ebd_ebdpresencerecord ebd_presence_record
            INNER JOIN core_member members
            ON members.id = ebd_presence_record.Person_id
            AND members.ebd_relation = 'aluno'
            INNER JOIN ebd_ebdclass ebd_class
            ON ebd_class.id = ebd_presence_record.ebd_class_id
            WHERE (ebd_presence_record.register_on BETWEEN %s AND %s)
            OR (ebd_presence_record.register_on IS NULL AND ebd_presence_record.creation_date BETWEEN %s AND %s)
            group by ebd_class.name, members.id
            order BY count desc limit %s""",
            params=[start_date, end_date, start_date, end_date, worrying_count],
        ):
            worrying_students.append(
                {
                    "person_id": worrying_student_by_frequence.person_id,
                    "person_name": worrying_student_by_frequence.person_name,
                    "person_picture": (
                        "{}/{}".format(
                            os.getenv("CLOUDINARY_BASE_URL"),
                            worrying_student_by_frequence.person_picture,
                        )
                        if worrying_student_by_frequence.person_picture
                        else None
                    ),
                    "class_name": worrying_student_by_frequence.class_name,
                    "infos": [
                        {
                            "title": "Faltas",
                            "type": "negative",
                            "count": worrying_student_by_frequence.count,
                        }
                    ],
                }
            )

        worrying_student_ids = [student["person_id"] for student in worrying_students]

        for worrying_student_label in Member.objects.raw(
            """select person.id id, person.id person_id, person.name person_name, label_option.title label, label_option.type label_type, COUNT(label_option) count
            from ebd_ebdpresencerecordlabels presence_record_label
            inner join ebd_ebdlabeloptions label_option
            on label_option.id = presence_record_label.ebd_label_option_id
            inner join ebd_ebdpresencerecord presence_record
            on presence_record.id = presence_record_label.ebd_presence_record_id
            inner join core_member person
            on person.id = presence_record.person_id
            WHERE presence_record_label.creation_date BETWEEN %s AND %s
            AND person.id = ANY(%s)
            group by person.id, label_option.id
            order by person_name ASC, label_type DESC""",
            params=[start_date, end_date, worrying_student_ids],
        ):
            temp_worrying_student = next(
                (
                    student
                    for student in worrying_students
                    if student["person_id"] == worrying_student_label.person_id
                ),
                None,
            )
            if temp_worrying_student:
                temp_worrying_student["infos"].append(
                    {
                        "title": worrying_student_label.label,
                        "type": worrying_student_label.label_type,
                        "count": worrying_student_label.count,
                    }
                )

        return JsonResponse(
            {
                "exemplary_students": exemplary_students,
                "worrying_students": worrying_students,
            }
        )


class EBDAnalyticsUsersPunctualityViewSet(viewsets.ViewSet):
    def list(self, request):
        year_param = request.query_params.get("year", None)
        try:
            year = int(year_param) if year_param is not None else date.today().year
        except Exception:
            year = date.today().year

        start_date = get_start_of_day(date(year, 1, 1))
        end_date = get_end_of_ebd_date(date(year, 12, 31))

        try:
            punctual_limit = int(request.query_params.get("punctualCount", 10))
        except ValueError:
            punctual_limit = 10

        punctual_students = []

        for punctual_student in Member.objects.raw(
            """SELECT person.id id, person.name name, person.picture picture, percentile_disc(0.5) within group (order by (presence_record.register_on AT TIME ZONE 'America/Recife')::time) time_frequency, COUNT(CASE WHEN label.title = 'Pontual' THEN 1 END) punctual_count
            FROM ebd_ebdpresencerecord presence_record
            INNER JOIN core_member person
            ON person.id = presence_record.person_id
            INNER JOIN ebd_ebdpresencerecordlabels presence_labels
            ON presence_record.ID = presence_labels.ebd_presence_record_id
            INNER JOIN ebd_ebdlabeloptions label
            ON label.id = presence_labels.ebd_label_option_id AND label.title IN ('Pontual', 'Atrasado')
            WHERE presence_record.register_on BETWEEN %s AND %s
            GROUP BY person.id, person.name, person.picture
            HAVING COUNT(CASE WHEN label.title = 'Pontual' THEN 1 END) > 0
            ORDER BY punctual_count DESC, time_frequency ASC LIMIT %s""",
            params=[start_date, end_date, punctual_limit],
        ):
            picture_url = (
                f"{os.getenv('CLOUDINARY_BASE_URL')}/{punctual_student.picture}"
                if punctual_student.picture
                else None
            )

            time_freq_str = (
                punctual_student.time_frequency.strftime("%H:%M")
                if punctual_student.time_frequency
                else None
            )

            punctual_students.append(
                {
                    "person_id": punctual_student.id,
                    "person_name": punctual_student.name,
                    "person_picture": picture_url,
                    "time_frequency": time_freq_str,
                    "punctual_count": punctual_student.punctual_count,
                }
            )

        return JsonResponse(
            {
                "punctual_students": punctual_students,
            }
        )


class EBDAnalyticsUsersInteractivityViewSet(viewsets.ViewSet):
    def list(self, request):
        year_param = request.query_params.get("year", None)
        try:
            year = int(year_param) if year_param is not None else date.today().year
        except Exception:
            year = date.today().year

        start_date = get_start_of_day(date(year, 1, 1))
        end_date = get_end_of_ebd_date(date(year, 12, 31))

        interactive_count = request.query_params.get("interactiveCount", 10)

        interactive_students = []

        for interactive_student in Member.objects.raw(
            """SELECT person.id id, person.name name, person.picture picture, SUM(CASE WHEN label.title = 'Participativo' OR label.title = 'Colaborativo' THEN 1 ELSE 0 END) AS interactive_count, SUM(CASE WHEN label.title = 'Participativo' THEN 1 ELSE 0 END) AS participative_count, SUM(CASE WHEN label.title = 'Colaborativo' THEN 1 ELSE 0 END) AS collaborative_count
            FROM ebd_ebdpresencerecordlabels presence_labels
            INNER JOIN ebd_ebdpresencerecord presence_record
            ON presence_record.ID = presence_labels.ebd_presence_record_id
            INNER JOIN ebd_ebdlabeloptions label
            ON label.id = presence_labels.ebd_label_option_id AND (label.title = 'Participativo' OR label.title = 'Colaborativo')
            INNER JOIN core_member person
            ON person.id = presence_record.person_id
            WHERE presence_record.register_on BETWEEN %s AND %s
            GROUP BY person.id, person.name, person.picture
            ORDER BY interactive_count DESC LIMIT %s""",
            params=[start_date, end_date, interactive_count],
        ):
            interactive_students.append(
                {
                    "person_id": interactive_student.id,
                    "person_name": interactive_student.name,
                    "person_picture": (
                        "{}/{}".format(
                            os.getenv("CLOUDINARY_BASE_URL"),
                            interactive_student.picture,
                        )
                        if interactive_student.picture
                        else None
                    ),
                    "interactive_count": interactive_student.interactive_count,
                    "participative_count": interactive_student.participative_count,
                    "collaborative_count": interactive_student.collaborative_count,
                }
            )

        return JsonResponse(
            {
                "interactive_students": interactive_students,
            }
        )
