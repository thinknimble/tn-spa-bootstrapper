import json
import logging
import os
{% if cookiecutter.deployment_option.startswith("Terraform") -%}
import socket
import subprocess
{% endif %}
import dj_database_url
{% if cookiecutter.deployment_option.startswith("Terraform") -%}
import requests
{% endif -%}
from decouple import config

# Build paths inside the project like this: os.path.join(BASE_DIR, ...)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ENVIRONMENT = config("ENVIRONMENT", default="development")
IN_DEV = ENVIRONMENT == "development"
IN_STAGING = ENVIRONMENT == "staging"
IN_PROD = ENVIRONMENT == "production"
{% if cookiecutter.deployment_option == "Heroku" -%}
IS_REVIEW_APP = config(
    "HEROKU_PR_NUMBER", default=0
)  # 0 here will result in false PR numbers start 1+
{% else -%}
# For Terraform deployments, check if environment starts with "pr-"
IS_REVIEW_APP = ENVIRONMENT.startswith("pr-")
{% endif -%}
IN_REVIEW = ENVIRONMENT == "review" or IS_REVIEW_APP

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = config("SECRET_KEY")

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = config("DEBUG", default=False, cast=bool)

SERVER_EMAIL = config("DEFAULT_FROM_EMAIL", default="{{ cookiecutter.project_name }} <noreply@{{ cookiecutter.project_slug }}.com>")

DEFAULT_FROM_EMAIL = SERVER_EMAIL

# Email address of the staff who should receive certain emails
STAFF_EMAIL = config("STAFF_EMAIL", default="no-reply@thinknimble.com")

#
# Domain Configuration
#
{% if cookiecutter.deployment_option == "Heroku" -%}
HEROKU_APP_NAME = config("HEROKU_APP_NAME", default="{{ cookiecutter.project_slug }}-staging")
CURRENT_DOMAIN = config("CURRENT_DOMAIN", default=f"{HEROKU_APP_NAME}.herokuapp.com")
CURRENT_PORT = config("CURRENT_PORT", default="")
ALLOWED_HOSTS = []
ALLOWED_HOSTS += config("ALLOWED_HOSTS", cast=lambda v: [s.strip() for s in v.split(",")])
if CURRENT_DOMAIN not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(CURRENT_DOMAIN)
{% else -%}
# Terraform (AWS) deployment configuration
CURRENT_DOMAIN = config("CURRENT_DOMAIN", default="localhost")
CURRENT_PORT = config("CURRENT_PORT", default="8080")
ALLOWED_HOSTS = []
ALLOWED_HOSTS += config("ALLOWED_HOSTS", cast=lambda v: [s.strip() for s in v.split(",")])
if CURRENT_DOMAIN and CURRENT_DOMAIN not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(CURRENT_DOMAIN)
{% endif -%}

{% if cookiecutter.deployment_option.startswith("Terraform") -%}
# Container IP detection for AWS ECS
EC2_PRIVATE_IP = None
METADATA_URI_V4 = os.environ.get('ECS_CONTAINER_METADATA_URI_V4')
METADATA_URI = os.environ.get('ECS_CONTAINER_METADATA_URI')

# Only perform dynamic IP detection in AWS environments (ECS/Fargate)
# Skip this entirely for local Docker development
IS_AWS_ENVIRONMENT = bool(METADATA_URI_V4 or METADATA_URI)

if IS_AWS_ENVIRONMENT:
    print("=== CONTAINER IP DETECTION DEBUG ===")
    print(f"ECS_CONTAINER_METADATA_URI_V4: {METADATA_URI_V4}")
    print(f"ECS_CONTAINER_METADATA_URI: {METADATA_URI}")

    # Method 1: Try ECS Metadata API v4 (newer) - /task endpoint returns all containers
    if METADATA_URI_V4:
        try:
            resp = requests.get(f"{METADATA_URI_V4}/task", timeout=5)
            data = resp.json()

            # Get IP from any container in the task
            for container in data.get('Containers', []):
                networks = container.get('Networks', [])
                if networks and networks[0].get('IPv4Addresses'):
                    EC2_PRIVATE_IP = networks[0]['IPv4Addresses'][0]
                    print(f"✅ Found container IP via metadata v4: {EC2_PRIVATE_IP}")
                    break
        except (requests.RequestException, KeyError, IndexError, ValueError) as e:
            print(f"❌ Metadata v4 failed: {e}")

    # Method 2: Try ECS Metadata API v3 (fallback) - returns single container directly
    if not EC2_PRIVATE_IP and METADATA_URI:
        try:
            resp = requests.get(METADATA_URI, timeout=5)
            data = resp.json()

            EC2_PRIVATE_IP = data['Networks'][0]['IPv4Addresses'][0]
            print(f"✅ Found container IP via metadata v3: {EC2_PRIVATE_IP}")
        except (requests.RequestException, KeyError, IndexError, ValueError) as e:
            print(f"❌ Metadata v3 failed: {e}")

    # Method 3: Try hostname -i command
    if not EC2_PRIVATE_IP:
        try:
            result = subprocess.run(['hostname', '-i'], capture_output=True, text=True, timeout=5, check=False)
            if result.returncode == 0:
                EC2_PRIVATE_IP = result.stdout.strip().split()[0]
                print(f"✅ Found container IP via hostname: {EC2_PRIVATE_IP}")
        except (OSError, subprocess.SubprocessError) as e:
            print(f"❌ Hostname method failed: {e}")

    # Method 4: Try socket method
    if not EC2_PRIVATE_IP:
        try:
            hostname = socket.gethostname()
            EC2_PRIVATE_IP = socket.gethostbyname(hostname)
            print(f"✅ Found container IP via socket: {EC2_PRIVATE_IP}")
        except OSError as e:
            print(f"❌ Socket method failed: {e}")

    # Add detected IP to ALLOWED_HOSTS
    if EC2_PRIVATE_IP:
        if EC2_PRIVATE_IP not in ALLOWED_HOSTS:
            ALLOWED_HOSTS.append(EC2_PRIVATE_IP)
            print(f"✅ Added container IP to ALLOWED_HOSTS: {EC2_PRIVATE_IP}")
    else:
        print("❌ No container IP detected")

    # SECURE FALLBACK: Only add the specific VPC subnets for this deployment
    # Get VPC CIDR from environment variable (set by Terraform)
    vpc_cidrs = config('VPC_CIDRS', default='10.0.1.0/24,10.0.2.0/24', cast=lambda v: [s.strip() for s in v.split(',')])
    for cidr in vpc_cidrs:
        if cidr and cidr not in ALLOWED_HOSTS:
            ALLOWED_HOSTS.append(cidr)
            print(f"✅ Added VPC subnet for health checks: {cidr}")
            
    print(f"✅ Final ALLOWED_HOSTS: {ALLOWED_HOSTS}")
    print("=== END CONTAINER IP DEBUG ===")
    print("🐳 Detected AWS ECS/Fargate environment")
else:
    # Add localhost only for local development — never in deployed environments
    if "localhost" not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append("localhost")
    if "127.0.0.1" not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append("127.0.0.1")
    print("💻 Detected local development environment - skipping AWS IP detection")

# Used by the corsheaders app/middleware (django-cors-headers) to allow multiple domains to access the backend
# Filter out CIDR ranges and private IPs from CORS origins (they're only for ALLOWED_HOSTS/health checks)
def is_public_domain(host):
    """Check if host is a public domain (not CIDR, not private IP)"""
    if not host or '/' in host:  # Skip CIDR ranges
        return False
    if host.startswith(('10.', '172.', '192.168.')):  # Skip private IPs
        return False
    return not host.replace('.', '').isdigit()  # Skip any IP addresses

cors_allowed_hosts = [host for host in ALLOWED_HOSTS if is_public_domain(host)]
CORS_ALLOWED_ORIGINS = [f"https://{host}" for host in cors_allowed_hosts]
CSRF_TRUSTED_ORIGINS = [f"http://{host}" for host in cors_allowed_hosts] + [f"https://{host}" for host in cors_allowed_hosts]

print(f"✅ CORS allowed hosts: {cors_allowed_hosts}")
{% else -%}
# Used by the corsheaders app/middleware (django-cors-headers) to allow multiple domains to access the backend
CORS_ALLOWED_ORIGINS = [f"https://{host}" for host in ALLOWED_HOSTS]

CSRF_TRUSTED_ORIGINS = [f"http://{host}" for host in ALLOWED_HOSTS] + [
    f"https://{host}" for host in ALLOWED_HOSTS
]
{% endif -%}

# Application definition

INSTALLED_APPS = [
    "daphne",
    # Local
    "{{ cookiecutter.project_slug }}.common",
    "{{ cookiecutter.project_slug }}.core",
    "{{ cookiecutter.project_slug }}.chat",
    # Django
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    {% if cookiecutter.client_app == "React" -%}
    "whitenoise.runserver_nostatic",
    {% endif -%}
    "django.contrib.staticfiles",
    # Third Party
    "corsheaders",
    "drf_spectacular",
    "rest_framework",
    "rest_framework.authtoken",
    "dj_rest_auth",
    "django_filters",
    "django_extensions",
    "background_task",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django_currentuser.middleware.ThreadLocalUserMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Keep last in this list. The Rollbar middleware is appended below, and
    # Django calls process_exception from the bottom upwards, so Rollbar reports
    # an exception before this middleware turns it into a JSON response.
    "{{ cookiecutter.project_slug }}.common.api_errors.ApiJsonErrorMiddleware",
]

# dj-rest-auth 7 reads its configuration from this dict. A bare
# OLD_PASSWORD_FIELD_ENABLED is a version 2 setting that version 7 ignores,
# and the default is False, so the password-change endpoint would accept a new
# password without asking for the current one.
REST_AUTH = {
    "OLD_PASSWORD_FIELD_ENABLED": True,
}
LOGIN_URL = "rest_framework:login"
LOGOUT_URL = "rest_framework:logout"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

ROOT_URLCONF = "{{ cookiecutter.project_slug }}.urls"

# Static files (CSS, JavaScript, Images)
# Static files will be collected into 'static' when `manage.py collectstatic` is run
STATIC_ROOT = os.path.join(BASE_DIR, "..", "static")
MEDIA_ROOT = os.path.join(BASE_DIR, "..", "media-files")


TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            STATIC_ROOT,
            # Swagger template override. Keep this comment on its own line: a
            # trailing comment holds the call open across lines, and ruff format
            # then joins or splits it by the length of the project name, so the
            # generated project would fail its own format check at a short name.
            os.path.join(BASE_DIR, "{{ cookiecutter.project_slug }}", "client", "templates"),
        ],
        "APP_DIRS": True,  # this setting must come after "DIRS"!
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

ASGI_APPLICATION = "{{ cookiecutter.project_slug }}.asgi.application"

REDIS_HOST = config("REDIS_HOST", default="localhost")
REDIS_PORT = config("REDIS_PORT", default=6379)
hosts = [(REDIS_HOST, REDIS_PORT)]

# Use REDIS_URL on Heroku
REDIS_URL = config("REDIS_URL", default=None)
if REDIS_URL:
    hosts = [
        {
            "address": REDIS_URL,
            "ssl_cert_reqs": None,
        }
    ]

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {
            "hosts": hosts,
        },
    },
}

# Database
"""There are two ways to specifiy the database connection

1. Heroku - we use dj_database_url to interpret Heroku's DATABASE_URL env variable.
2. Specify DB_NAME, DB_USER, DB_PASS, and DB_HOST Directly in the env file.
"""
# Update database configuration with dj_database_url
heroku_default_db = dj_database_url.config()
if bool(heroku_default_db):
    DATABASES = {"default": heroku_default_db}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql_psycopg2",
            "NAME": config("DB_NAME"),
            "USER": config("DB_USER"),
            "PASSWORD": config("DB_PASS", default=""),
            "HOST": config("DB_HOST"),
            # 0, not a persistent connection, because this project serves
            # ASGI (daphne, with channels). Django closes old connections on
            # the request_started and request_finished signals, and neither
            # fires for a WebSocket. A long-lived socket therefore has no
            # request boundary to release a connection on. Channels compensates
            # by calling close_old_connections() inside database_sync_to_async,
            # but that helper only closes once CONN_MAX_AGE has elapsed -- so a
            # large value disables the one cleanup hook the socket path has
            # left.
            "CONN_MAX_AGE": 0,
        },
    }
#
# User Configuration and Password Validation
#
AUTH_USER_MODEL = "core.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

#
# Internationalization & Localization Settings
#
LANGUAGE_CODE = "en-us"

TIME_ZONE = "UTC"

USE_I18N = True

USE_TZ = True

#
# Django Rest Framework Configuration
#
REST_FRAMEWORK = {
    "COERCE_DECIMAL_TO_STRING": False,
    "DEFAULT_VERSIONING_CLASS": "rest_framework.versioning.AcceptHeaderVersioning",
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "{{ cookiecutter.project_slug }}.core.pagination.PageNumberPagination",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
    ],
    "ALLOWED_VERSIONS": [
        "1.0",
    ],
    "DEFAULT_VERSION": "1.0",
    "DEFAULT_THROTTLE_RATES": {
        "password_reset": "5/hour",
    },
    "EXCEPTION_HANDLER": "rest_framework.views.exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}
#
# Static files (CSS, JavaScript, Images)
#
# Django will create directories for STATIC_ROOT and MEDIA_ROOT.
# Static files are things like JS, CSS, and images. Media files are
# user-uploaded files. By default, media files are stored on the local
# file system when uploaded. This is fine for development, but but when
# on Heroku, you must use an external system like AWS S3, because the
# Heroku file system is destroyed during each deployment.
#

# Static and media files will be served from under these paths.
STATIC_URL = "/static/"
MEDIA_URL = "/media/"

{%- if cookiecutter.client_app != 'None' %}
{% if cookiecutter.client_app == 'React' %}
# Django will look for client-side build files in this directory
STATICFILES_DIRS = [
    os.path.join(BASE_DIR, "..", "client", "dist"),
]
{% endif -%}
{% endif -%}


STATICFILES_FINDERS = [
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
]

# Anymail
# ------------------------------------------------------------------------------
# https://anymail.readthedocs.io/en/stable/installation/#installing-anymail
ENABLE_EMAILS = config("ENABLE_EMAILS", cast=bool, default=False)

INSTALLED_APPS += ["anymail"]
if ENABLE_EMAILS:
    {%- if cookiecutter.mail_service == 'Mailgun' %}
    # https://anymail.readthedocs.io/en/stable/esps/mailgun/

    EMAIL_BACKEND = "anymail.backends.mailgun.EmailBackend"
    ANYMAIL = {
        "MAILGUN_API_KEY": config("MAILGUN_API_KEY"),
        "MAILGUN_SENDER_DOMAIN": config("MAILGUN_DOMAIN"),
        "MAILGUN_API_URL": config("MAILGUN_API_URL", default="https://api.mailgun.net/v3"),
    }
    {%- elif cookiecutter.mail_service == 'Amazon SES' %}
    # https://anymail.readthedocs.io/en/stable/esps/amazon_ses/
    EMAIL_BACKEND = "anymail.backends.amazon_ses.EmailBackend"
    ANYMAIL = {}
    {%- elif cookiecutter.mail_service == 'Custom SMTP' %}

    #
    # Custom SMTP settings
    #
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    ANYMAIL = {}
    EMAIL_HOST = config("SMTP_HOST")
    EMAIL_PORT = config("SMTP_PORT", default=587, cast=int)
    EMAIL_HOST_USER = config("SMTP_USER")
    EMAIL_HOST_PASSWORD = config("SMTP_PASSWORD")
    EMAIL_ALLOWED_DOMAINS = config("SMTP_VALID_TESTING_DOMAINS")
    EMAIL_USE_TLS = True
    {% endif %}
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

USE_EMAIL_ALLOWLIST = config("USE_EMAIL_ALLOWLIST", cast=bool, default=False)
EMAIL_ALLOWLIST = json.loads(config("EMAIL_ALLOWLIST", default="[]"))

# Email Verification
REQUIRE_EMAIL_VERIFICATION = config("REQUIRE_EMAIL_VERIFICATION", cast=bool, default=False)


# STORAGES
# ----------------------------------------------------------------------------

PRIVATE_MEDIAFILES_LOCATION = ""
# Django Storages configuration
if config("USE_AWS_STORAGE", cast=bool, default=False):
    AWS_ACCESS_KEY_ID = config("AWS_ACCESS_KEY_ID")
    AWS_STORAGE_BUCKET_NAME = config("AWS_STORAGE_BUCKET_NAME")
    AWS_SECRET_ACCESS_KEY = config("AWS_SECRET_ACCESS_KEY")
    AWS_S3_CUSTOM_DOMAIN = f"{AWS_STORAGE_BUCKET_NAME}.s3.amazonaws.com"
    AWS_LOCATION = config("AWS_LOCATION")  # production, staging, etc
    AWS_S3_REGION_NAME = config("AWS_S3_REGION_NAME")
    AWS_QUERYSTRING_EXPIRE = 10 * 365 * 24 * 60 * 60  # 10 years

    # Default file storage is private
    PRIVATE_MEDIAFILES_LOCATION = f"{AWS_LOCATION}/media"
    MEDIA_URL = f"https://{AWS_S3_CUSTOM_DOMAIN}/media/"

    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3boto3.S3Boto3Storage",
            "OPTIONS": {
                "access_key": AWS_ACCESS_KEY_ID,
                "secret_key": AWS_SECRET_ACCESS_KEY,
                "bucket_name": AWS_STORAGE_BUCKET_NAME,
                "region_name": AWS_S3_REGION_NAME,
                "location": PRIVATE_MEDIAFILES_LOCATION,
                "default_acl": None,
                "file_overwrite": False,
                "custom_domain": False,
                "querystring_expire": AWS_QUERYSTRING_EXPIRE,
            },
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
        },
    }
else:
    STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
        },
    }

# Maximum size, in bytes, of a request before it will be streamed to the
# file system instead of into memory.
FILE_UPLOAD_MAX_MEMORY_SIZE = 2621440  # i.e. 2.5 MB

# Maximum size in bytes of request data (excluding file uploads) that will be
# read before a SuspiciousOperation (RequestDataTooBig) is raised.
DATA_UPLOAD_MAX_MEMORY_SIZE = 104857600  # i.e. 100 MB

# ADMIN
# ------------------------------------------------------------------------------
# Django Admin URL.
ADMIN_URL = "staff/"
# https://docs.djangoproject.com/en/dev/ref/settings/#admins
ADMINS = [("ThinkNimble", "support@thinknimble.com")]
# https://docs.djangoproject.com/en/dev/ref/settings/#managers
MANAGERS = ADMINS
#
# HTTPS Everywhere outside the dev environment
#
if not IN_DEV:
    SECURE_SSL_REDIRECT = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 31536000
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

#
# Custom logging configuration
#


class MyFilter(logging.Filter):
    def filter(self, record):
        record.msg = str(record.msg).replace("'", '"')
        return True


LOGGING = {
    "version": 1,
    "disable_existing_loggers": True,
    "filters": {
        "require_debug_false": {"()": "django.utils.log.RequireDebugFalse"},
        "require_debug_true": {"()": "django.utils.log.RequireDebugTrue"},
        "fix_strings": {"()": MyFilter},
    },
    "formatters": {
        "verbose": {
            "format": "%(asctime)s %(levelname)s %(name)s:%(funcName)s:%(lineno)s %(message)s",
            "datefmt": "%d/%b/%Y %H:%M:%S",
        },
        "simple": {
            "format": "[%(asctime)s] %(levelname)s %(message)s",
            "datefmt": "%d/%b/%Y %H:%M:%S",
        },
    },
    "handlers": {
        "console": {
            "level": "INFO",
            "class": "logging.StreamHandler",
            "filters": ["fix_strings"],
            "formatter": "verbose",
        },
    },
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": "ERROR",
        },
        # The logger name matters -- it MUST match the name of the app
        "{{ cookiecutter.project_slug }}": {
            "handlers": ["console"],
            "level": "DEBUG",
            "propagate": False,
        },
        "{{ cookiecutter.project_slug }}.request": {"handlers": [], "level": "INFO", "propagate": True},
        "{{ cookiecutter.project_slug }}.tasks": {"handlers": [], "level": "INFO", "propagate": True},
    },
}

#
# Rollbar logging config
#
ROLLBAR_ACCESS_TOKEN = config("ROLLBAR_ACCESS_TOKEN", default="")

if IN_PROD or ROLLBAR_ACCESS_TOKEN:
    # Two Rollbar channels, no overlap:
    #   - `RollbarNotifierMiddleware` reports unhandled REQUEST exceptions.
    #   - The `RollbarHandler` on the `{{ cookiecutter.project_slug }}` logger reports
    #     APP-CODE errors -- e.g. swallowed background-task `logger.*` calls, which no
    #     middleware ever sees.
    # The handler is deliberately NOT attached to the `django` logger: an unhandled
    # 500 is logged to `django.request` AND caught by the middleware, so attaching it
    # there reported every request exception twice.
    MIDDLEWARE += ["rollbar.contrib.django.middleware.RollbarNotifierMiddleware"]
    ROLLBAR = {
        "access_token": ROLLBAR_ACCESS_TOKEN,
        "environment": ENVIRONMENT,
        "root": BASE_DIR,
    }
    LOGGING["handlers"].update(
        {
            "rollbar": {
                "level": "WARNING",
                "filters": ["require_debug_false"],
                "access_token": ROLLBAR_ACCESS_TOKEN,
                "environment": ENVIRONMENT,
                "class": "rollbar.logger.RollbarHandler",
            }
        }
    )
    LOGGING["loggers"]["{{ cookiecutter.project_slug }}"]["handlers"].append("rollbar")

SWAGGER_SETTINGS = {
    "LOGIN_URL": "/login",
    "USE_SESSION_AUTH": False,
    "PERSIST_AUTH": True,
    "SECURITY_DEFINITIONS": {
        "Token": {"type": "apiKey", "name": "Authorization", "in": "header"},
    },
    "JSON_EDITOR": True,
    "SHOW_REQUEST_HEADERS": True,
    "OPERATIONS_SORTER": "alpha",
}

SPECTACULAR_SETTINGS = {
    "COMPONENT_SPLIT_REQUEST": True,  # Needed for file upload to work
}

#
# OpenAI Configuration
#
OPENAI_API_KEY = config("OPENAI_API_KEY", default="")
OPENAI_MODEL = config("OPENAI_MODEL", default="gpt-4.1-mini")

# Validate email verification configuration
if REQUIRE_EMAIL_VERIFICATION and not ENABLE_EMAILS:
    logger = logging.getLogger(__name__)
    logger.warning(
        "REQUIRE_EMAIL_VERIFICATION is True but ENABLE_EMAILS is False. "
        "Email verification requires emails to be enabled. "
        "Setting REQUIRE_EMAIL_VERIFICATION to False."
    )
    REQUIRE_EMAIL_VERIFICATION = False
