# VDR Backend - Virtual Data Room

A secure, scalable Virtual Data Room backend built with Django, PostgreSQL, Redis, MinIO, and Celery.

## 🚀 Tech Stack

| Technology | Version | Purpose |
|------------|---------|---------|
| Python | 3.11+ | Runtime |
| Django | 5.0+ | Web framework |
| PostgreSQL | 15+ | Primary database |
| Redis | 7+ | Cache & message broker |
| MinIO | Latest | S3-compatible file storage |
| Celery | 5.3+ | Async task processing |
| Docker | Latest | Containerization |

## 📁 Project Structure

```
vdr_backend/
├── apps/
│   ├── core/           # Shared utilities, base models, pagination
│   ├── organizations/  # Multi-tenant organization management
│   ├── accounts/       # User auth, JWT, OTP, 2FA
│   ├── filesystem/     # Folders, files, versioning, search
│   ├── permissions/    # Group-based RBAC
│   ├── audit/          # Audit logging
│   └── notifications/  # In-app & email notifications
├── vdr_backend/        # Django project settings
├── tests/              # Test suite
├── scripts/            # Database init scripts
├── docker-compose.yml  # Docker orchestration
├── Dockerfile          # App container
├── requirements.txt    # Python dependencies
└── postman_collection.json
```

## 🛠️ Quick Start

### 1. Clone & Setup Environment

```bash
cd vdr_backend
cp .env.example .env
# Edit .env with your actual values
```

### 2. Docker Setup (Recommended)

```bash
# Build and start all services
docker-compose up -d --build

# Run migrations
docker-compose exec django python manage.py migrate

# Create initial data (super admin + default org)
docker-compose exec django python manage.py setup_initial_data

# Access the API
# Django: http://localhost:8000
# Swagger: http://localhost:8000/api/docs/
# ReDoc: http://localhost:8000/api/redoc/
# MinIO Console: http://localhost:9001
```

### 3. Local Development (Without Docker)

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows

# Install dependencies
pip install -r requirements.txt

# Make sure PostgreSQL, Redis, and MinIO are running locally
# Update .env with local service addresses

# Run migrations
python manage.py migrate

# Create initial data
python manage.py setup_initial_data

# Run dev server
python manage.py runserver

# Run Celery worker (separate terminal)
celery -A vdr_backend worker -l info

# Run Celery beat (separate terminal)
celery -A vdr_backend beat -l info
```

## 🔑 API Endpoints

### Authentication (`/api/v1/auth/`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/register/` | User registration |
| POST | `/login/` | JWT login |
| POST | `/logout/` | Blacklist refresh token |
| POST | `/token/refresh/` | Refresh access token |
| POST | `/verify-email/` | Verify email with OTP |
| POST | `/resend-otp/` | Resend OTP |
| POST | `/verify-2fa/` | Verify 2FA OTP |
| POST | `/toggle-2fa/` | Enable/disable 2FA |
| GET/PATCH | `/profile/` | Get/update profile |
| POST | `/change-password/` | Change password |
| POST | `/password-reset/` | Request password reset |
| POST | `/password-reset/confirm/` | Confirm with OTP |
| GET | `/users/` | List users (admin) |
| POST | `/users/invite/` | Invite user |
| POST | `/users/<id>/role/` | Change user role |

### Organizations (`/api/v1/organizations/`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET/POST | `/` | List/create organizations |
| GET/PUT/DELETE | `/<id>/` | Manage organization |
| GET | `/<id>/storage/` | Storage usage info |

### File System (`/api/v1/filesystem/`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET/POST | `/folders/` | List/create folders |
| GET | `/folders/tree/` | Full folder tree |
| GET/PUT/DELETE | `/folders/<id>/` | Manage folder |
| GET | `/folders/<id>/contents/` | Folder contents |
| POST | `/files/upload/` | Upload file |
| GET | `/files/search/?q=` | Search files |
| GET | `/files/trash/` | View trash |
| GET/PUT/DELETE | `/files/<id>/` | Manage file |
| GET | `/files/<id>/download/` | Download file |
| GET | `/files/<id>/versions/` | File versions |
| POST | `/files/<id>/restore/` | Restore from trash |

### Permissions (`/api/v1/permissions/`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET/POST | `/groups/` | Permission groups |
| GET/PUT/DELETE | `/groups/<id>/` | Manage group |
| POST/DELETE | `/groups/<id>/members/` | Group members |
| GET/POST | `/folders/` | Folder permissions |
| GET/POST | `/files/` | File permissions |
| GET | `/check/folder/<id>/` | Check folder perms |
| GET | `/check/file/<id>/` | Check file perms |

### Audit (`/api/v1/audit/`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/logs/` | List audit logs |
| GET | `/logs/<id>/` | Log detail |
| GET | `/logs/user/<id>/` | User's audit logs |

### Notifications (`/api/v1/notifications/`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | List notifications |
| GET | `/unread-count/` | Unread count |
| POST | `/<id>/read/` | Mark as read |
| POST | `/read-all/` | Mark all read |

## 📋 Response Format

All API responses follow this standard format:
```json
{
  "success": true,
  "message": "",
  "data": {},
  "errors": null
}
```

## 🔐 Roles & Permissions

| Role | Description |
|------|-------------|
| **Super Admin** | Full system access across all organizations |
| **Admin** | Full access within their organization |
| **Partner** | Configurable access via permission groups |
| **Viewer** | Configurable access via permission groups |

## 🧪 Running Tests

```bash
# With Docker
docker-compose exec django pytest

# Local
pytest

# With coverage
pytest --cov=apps --cov-report=html
```

## 📊 API Documentation

- **Swagger UI**: `http://localhost:8000/api/docs/`
- **ReDoc**: `http://localhost:8000/api/redoc/`
- **Postman**: Import `postman_collection.json`

## ⚙️ Configuration

Key environment variables (see `.env.example` for full list):

| Variable | Default | Description |
|----------|---------|-------------|
| `SECRET_KEY` | - | Django secret key |
| `DEBUG` | True | Debug mode |
| `DB_NAME` | vdr_db | PostgreSQL database |
| `REDIS_URL` | redis://localhost:6379/0 | Redis URL |
| `MINIO_ENDPOINT` | localhost:9000 | MinIO endpoint |
| `EMAIL_HOST_USER` | - | SMTP email user |

## 🚀 Production Deployment

### Recommended VPS Specs
- **CPU**: 4 vCPU
- **RAM**: 8 GB
- **Storage**: 100 GB SSD

### Steps
1. Set `DEBUG=False` in `.env`
2. Set a strong `SECRET_KEY`
3. Configure real email (AWS SES / SendGrid)
4. Set `MINIO_USE_SSL=True` with proper certificates
5. Configure `ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS`
6. Run `docker-compose -f docker-compose.yml up -d`
7. Set up Nginx as reverse proxy
8. Configure SSL with Let's Encrypt

## 📝 License

Proprietary - All rights reserved.
