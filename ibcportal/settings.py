import os
from django.templatetags.static import static
from datetime import timedelta

import cloudinary  # cloudinary

# import cloudinary.api  # cloudinary
# import cloudinary.uploader  # cloudinary
import environ

import dj_database_url

import sentry_sdk
from sentry_sdk.integrations.django import DjangoIntegration

env = environ.Env()
environ.Env.read_env()

# Build paths inside the project like this: os.path.join(BASE_DIR, ...)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/3.0/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.getenv("IBC_PORTAL_SECRET_KEY", "123")
# print(SECRET_KEY)

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.getenv("DEBUG") == "True"

ALLOWED_HOSTS = ["localhost", "127.0.0.1", ".herokuapp.com", ".ibcc2.com.br"]

# Application definition

INSTALLED_APPS = [
    "unfold",  # mandatory to be the first app in the list
    "unfold.contrib.filters",
    "unfold.contrib.forms",
    "unfold.contrib.import_export",  # to keep the django-import-export compatibility
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # libs and apis (third-party)
    "paypal.standard.ipn",
    "corsheaders",
    "rest_framework",
    # 'rest_framework.authtoken',
    "rest_framework_simplejwt",
    "django_rest_passwordreset",
    "cloudinary",
    "import_export",
    # project apps
    "core",
    "groups",
    "ebd",
]

DJANGO_REST_PASSWORDRESET_NO_INFORMATION_LEAKAGE = True
DJANGO_REST_PASSWORDRESET_TOKEN_CONFIG = {
    "CLASS": "django_rest_passwordreset.tokens.RandomNumberTokenGenerator",
    "OPTIONS": {
        "min_number": 100000,
        "max_number": 999999,
    },
}
# 3 minutes in hours
DJANGO_REST_MULTITOKENAUTH_RESET_TOKEN_EXPIRY_TIME = 3 / 60
DJANGO_REST_PASSWORDRESET_THROTTLE_CLASSES = []


cloudinary.config(
    cloud_name=env("CLOUDINARY_CLOUD_NAME"),
    api_key=env("CLOUDINARY_API_KEY"),
    api_secret=env("CLOUDINARY_API_SECRET"),
)

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # 'django.middleware.common.CommonMiddleware',
]

ROOT_URLCONF = "ibcportal.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # 'DIRS': [os.path.join(BASE_DIR, 'templates')],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.request",
            ],
        },
    },
]

WSGI_APPLICATION = "ibcportal.wsgi.application"


# Database
# https://docs.djangoproject.com/en/3.0/ref/settings/#databases

# Prod config: automatically read the DATABASE_URL env var from Heroku
DATABASES = {"default": dj_database_url.config(conn_max_age=600, ssl_require=True)}

# [OLD] Prod config
# DATABASES = {
#     "default": {
#         "ENGINE": "django.db.backends.postgresql",
#         "NAME": env("DATABASE_NAME") or "public",
#         "USER": env("DATABASE_USER") or "postgres",
#         "PASSWORD": env("DATABASE_PASSWORD") or "root",
#         "HOST": env("DATABASE_HOST") or "localhost",
#         "PORT": "5432",
#     }
# }

# Local config
# DATABASES = {
#     "default": {
#         "ENGINE": "django.db.backends.sqlite3",
#         "NAME": os.path.join(BASE_DIR, "db.sqlite3"),
#     }
# }

# Password validation
# https://docs.djangoproject.com/en/3.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/3.0/topics/i18n/

LANGUAGE_CODE = "pt-br"

TIME_ZONE = "America/Recife"

USE_I18N = True

USE_L10N = True

USE_TZ = True

LANGUAGES = [
    ("pt-br", "Português"),
]

LOCALE_PATHS = [os.path.join(BASE_DIR, "locale")]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOW_ALL_ORIGINS = False

CORS_ALLOWED_ORIGINS = [
    "http://localhost:4200",
    "http://localhost:8000",
    "https://ebd.ibcc2.com.br",
]

CSRF_TRUSTED_ORIGINS = [
    "https://ibcc2.com.br",
    "https://*.ibcc2.com.br",
    "https://*.herokuapp.com",
]

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# CORS_ORIGIN_WHITELIST = (
#   'http://localhost:8000',
# )

CORS_ALLOW_METHODS = [
    "GET",
    "POST",
    "PUT",
    "PATCH",
    "DELETE",
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        # 'rest_framework.authentication.TokenAuthentication',
    ),
    "DEFAULT_RENDERER_CLASSES": (
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ),
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "django-rest-passwordreset-request-token": "100/hour",
        "django-rest-passwordreset-validate-token": "20/hour",
        "django-rest-passwordreset-confirm": "100/hour",
    },
}


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/3.0/howto/static-files/

STATIC_URL = "/static/"
STATIC_ROOT = os.path.join(BASE_DIR, "staticfiles")

# STATIC_ROOT = os.path.join(BASE_DIR, 'static')
# STATIC_ROOT = os.path.join(PROJECT_ROOT, 'staticfiles')

# Production database configuration
# db_from_env = dj_database_url.config(conn_max_age=500)
# DATABASES['default'].update(db_from_env)

STORAGES = {
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}


X_FRAME_OPTIONS = "ALLOW-FROM self"

# ALLOWED_HOSTS = ['*']
# ALLOWED_HOSTS = ['127.0.0.1', '.herokuapp.com']
# ALLOWED_HOSTS = ['ibcportal.herokuapp.com']

MEDIA_URL = "/media/"
MEDIA_ROOT = os.path.join(BASE_DIR, "media")

# PagSeguro Configuration
PAGSEGURO_TOKEN = os.getenv("IBC_PORTAL_PAGSEGURO_TOKEN", "123")
# print(PAGSEGURO_TOKEN)
PAGSEGURO_EMAIL = "glenonsilva@gmail.com"
PAGSEGURO_SANDBOX = True

# Paypal Configuration
PAYPAL_TEST = True
PAYPAL_EMAIL = "glenonsilva@gmail.com"

# Youtube API V3 Configuration
YOUTUBE_KEY = os.getenv("IBC_PORTAL_YOUTUBE_KEY", "123")
# print(YOUTUBE_KEY)
YOUTUBE_URL = "https://www.googleapis.com/youtube/v3/videos"

# Firebase API Key (Chave do Servidor)
FIREBASE_KEY = os.getenv("FIREBASE_KEY", "123")

# JWT Config
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=60),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "AUTH_HEADER_NAME": "HTTP_AUTHORIZATION",
}

# AWS Keys
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")

# Email Configuration
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.getenv("EMAIL_HOST")
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD")
GOOGLE_FORM_WEBHOOK_SECRET = os.getenv("IBC_GOOGLE_FORM_WEBHOOK_SECRET")

ADMIN_EMAILS = (
    os.getenv("ADMIN_EMAILS", "").split(";") if os.getenv("ADMIN_EMAILS") else []
)

# Configure Unfold
UNFOLD = {
    "SITE_TITLE": "Portal IBC",
    "SITE_HEADER": "Administração",
    "STYLES": [
        lambda request: "https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap",
        lambda request: static("css/admin_custom.css"),
    ],
    "COLORS": {
        "primary": {
            "50": "#f0f5fe",
            "100": "#e4ecfd",
            "200": "#cddcfb",
            "300": "#abc3f7",
            "400": "#859ff1",
            "500": "#637ce9",
            "600": "#354ea1",  # O seu --ion-color-primary-tint
            "700": "#1e3a8a",  # A sua cor primária base!
            "800": "#1a337a",  # O seu --ion-color-primary-shade
            "900": "#182a62",
        },
    },
    "SHOW_BACK_BUTTON": True,
}

# Configure Sentry
SENTRY_DSN = os.getenv("SENTRY_DSN")
if SENTRY_DSN:
    sentry_kwargs = {
        "dsn": SENTRY_DSN,
        "integrations": [DjangoIntegration()],
        "send_default_pii": True,
    }

    try:
        sentry_sdk.init(
            **sentry_kwargs,
            enable_tracing=True,
            traces_sample_rate=0.1,
        )
    except TypeError:
        # Older sentry-sdk versions do not support tracing options.
        sentry_sdk.init(**sentry_kwargs)
