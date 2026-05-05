# VDR Backend — API Reference

**Base URL:** `http://localhost:8000/api/v1/`  
**Auth:** `Authorization: Bearer <access_token>`  
**Response Format:**
```json
{"success": true, "message": "", "data": {}, "errors": null}
```

---

## 1. Authentication (`/api/v1/auth/`)

### POST `/register/` — Register New User
**Auth:** None  
**Body:**
```json
{
  "email": "user@example.com",
  "first_name": "John",
  "last_name": "Doe",
  "phone": "+91-9999999999",
  "password": "Test@1234",
  "password_confirm": "Test@1234"
}
```
**Response (201):** `{email}` — OTP sent to email for verification.  
**Side Effects:** Creates user → Generates OTP → Celery sends email → Audit log `register`

### POST `/login/` — JWT Login
**Auth:** None  
**Body:**
```json
{"email": "user@example.com", "password": "Test@1234"}
```
**Response (200):** `{access, refresh, user}` — JWT tokens + user profile  
**If 2FA enabled:** Returns `{requires_2fa: true, email}` instead → must call `/verify-2fa/`  
**Validations:** Email must be verified, account must be active  
**Side Effects:** Updates `last_login_ip` → Audit log `login`

### POST `/logout/` — Blacklist Refresh Token
**Auth:** Required  
**Body:** `{"refresh": "<refresh_token>"}`  
**Response (200):** Token blacklisted. Audit log `logout`

### POST `/token/refresh/` — Refresh Access Token
**Auth:** None  
**Body:** `{"refresh": "<refresh_token>"}`  
**Response (200):** `{access, refresh}` — New rotated tokens, old refresh blacklisted

### POST `/verify-email/` — Verify Email with OTP
**Auth:** None  
**Body:** `{"email": "user@example.com", "otp": "123456", "purpose": "email_verify"}`  
**Response (200):** Sets `is_email_verified=true` → Sends welcome email via Celery

### POST `/resend-otp/` — Resend OTP
**Auth:** None  
**Body:** `{"email": "user@example.com", "purpose": "email_verify|login|password_reset"}`  
**Response (200):** Always returns success (does not reveal user existence)

### POST `/verify-2fa/` — Complete 2FA Login
**Auth:** None  
**Body:** `{"email": "user@example.com", "otp": "123456", "purpose": "login"}`  
**Response (200):** `{access, refresh, user}` — Full JWT tokens after 2FA

### POST `/toggle-2fa/` — Enable/Disable 2FA
**Auth:** Required  
**Response (200):** `{is_2fa_enabled: true|false}` — Toggles current state

### POST `/change-password/` — Change Password
**Auth:** Required  
**Body:**
```json
{
  "old_password": "OldPass@1234",
  "new_password": "NewPass@5678",
  "new_password_confirm": "NewPass@5678"
}
```
**Validations:** Min 8 chars, upper+lower+number+special. Audit log `password_changed`

### POST `/password-reset/` — Request Password Reset
**Auth:** None  
**Body:** `{"email": "user@example.com"}`  
**Response (200):** OTP sent via Celery. Does not reveal user existence.

### POST `/password-reset/confirm/` — Reset Password with OTP
**Auth:** None  
**Body:**
```json
{
  "email": "user@example.com",
  "otp": "123456",
  "new_password": "NewPass@1234",
  "new_password_confirm": "NewPass@1234"
}
```

### GET `/profile/` — Get Current User Profile
**Auth:** Required  
**Response (200):** Full user detail with organization info

### PATCH `/profile/` — Update Profile
**Auth:** Required  
**Body:** `{"first_name": "...", "last_name": "...", "phone": "...", "avatar": "..."}`

### GET `/users/` — List Org Users (Admin)
**Auth:** Required (Admin/SuperAdmin)  
**Query:** `?role=viewer&is_active=true&search=john&ordering=-created_at&organization=<uuid>`

### GET `/users/<uuid:pk>/` — User Detail (Admin)
**Auth:** Required (Admin)

### DELETE `/users/<uuid:pk>/` — Deactivate User (Admin)
**Auth:** Required (Admin)  
**Action:** Sets `is_active=false` (soft deactivation). Audit log `user_deactivated`

### POST `/users/invite/` — Invite User to Org
**Auth:** Required (Admin)  
**Body:**
```json
{
  "email": "new@example.com",
  "first_name": "Jane",
  "last_name": "Doe",
  "role": "viewer"
}
```
**Side Effects:** Creates user with temp password → Sends verification OTP → Audit log `user_invited`

### POST `/users/<uuid:pk>/role/` — Change User Role
**Auth:** Required (Admin)  
**Body:** `{"role": "admin|partner|viewer"}`  
**Side Effects:** Audit log `role_changed` with old/new role

---

## 2. Organizations (`/api/v1/organizations/`)

### GET `/` — List Organizations
**Auth:** Required  
**SuperAdmin:** sees all orgs | **Admin:** sees own org only

### POST `/` — Create Organization (SuperAdmin)
**Auth:** SuperAdmin  
**Body:**
```json
{
  "name": "Acme Corp",
  "slug": "acme-corp",
  "description": "...",
  "contact_email": "admin@acme.com",
  "storage_quota": 5368709120
}
```

### GET `/<uuid:pk>/` — Org Detail
### PATCH `/<uuid:pk>/` — Update Org (Admin)
### DELETE `/<uuid:pk>/` — Deactivate Org (SuperAdmin) — sets `is_active=false`

### GET `/<uuid:pk>/storage/` — Storage Usage
**Response:** `{organization, storage_quota, storage_used, storage_remaining, storage_percentage}`

---

## 3. File System (`/api/v1/filesystem/`)

### GET `/folders/` — List Root Folders
**Auth:** Required (OrgMember)  
**Query:** `?parent=<uuid>&search=docs&ordering=name`

### POST `/folders/` — Create Folder
**Body:** `{"name": "Documents", "description": "...", "parent": "<uuid or null>"}`  
**Validations:** Unique name within same parent+org. Audit log `folder_created`

### GET `/folders/<uuid:pk>/` — Folder Detail
### PATCH `/folders/<uuid:pk>/` — Update Folder
### DELETE `/folders/<uuid:pk>/` — Soft Delete Folder
**Action:** Cascades soft-delete to all children folders and files. Audit log `folder_deleted`

### GET `/folders/tree/` — Full Folder Tree
**Response:** Recursive nested JSON of all folders with `files_count`

### GET `/folders/<uuid:pk>/contents/` — Folder Contents
**Response:** `{folder, subfolders[], files[], breadcrumbs[]}`

### POST `/files/upload/` — Upload File
**Auth:** Required (OrgMember)  
**Content-Type:** `multipart/form-data`  
**Body:** `file` (binary), `folder_id` (uuid), `description` (optional)  
**Validations:** Max 100MB, org storage quota check  
**Versioning:** If same filename exists in folder → auto-increments version, keeps last 10  
**Side Effects:** Upload to MinIO → Create DB record → Update org storage → FileActivity → Audit log

### GET `/files/<uuid:pk>/` — File Detail
**Side Effects:** Increments `view_count`, creates FileActivity `view`

### PATCH `/files/<uuid:pk>/` — Update File Metadata
### DELETE `/files/<uuid:pk>/` — Soft Delete File (moves to trash)

### GET `/files/<uuid:pk>/download/` — Download File
**Response:** `{download_url (presigned, 1hr), file_name}`  
**Side Effects:** Increments `download_count`, creates FileActivity `download`, Audit log

### GET `/files/<uuid:pk>/versions/` — List File Versions
**Response:** All versions ordered by version number descending

### GET `/files/search/?q=<query>` — Search Files
**Searches:** name, original_name, description (case-insensitive)

### GET `/files/trash/` — List Deleted Files
**Response:** Soft-deleted files ordered by `deleted_at` desc

### POST `/files/<uuid:pk>/restore/` — Restore from Trash

### GET `/files/<uuid:pk>/activity/` — File Activity Log
**Response:** List of view/download/upload/delete events with user and IP

---

## 4. Permissions (`/api/v1/permissions/`)

### GET `/groups/` — List Permission Groups (Admin)
### POST `/groups/` — Create Permission Group
**Body:**
```json
{
  "name": "Editors",
  "description": "Can edit and upload",
  "can_view": true,
  "can_upload": true,
  "can_download": true,
  "can_edit": true,
  "can_delete": false
}
```

### GET/PUT/DELETE `/groups/<uuid:pk>/` — Manage Group

### POST `/groups/<uuid:pk>/members/` — Add Members
**Body:** `{"user_ids": ["<uuid>", "<uuid>"]}`  
**Side Effect:** Invalidates Redis permission cache

### DELETE `/groups/<uuid:pk>/members/` — Remove Members
**Body:** `{"user_ids": ["<uuid>"]}`

### GET/POST `/folders/` — List/Assign Folder Permissions
**Body (POST):** `{"folder": "<uuid>", "permission_group": "<uuid>", "inherit": true}`  
**`inherit=true`:** Permissions cascade to all child folders/files

### DELETE `/folders/<uuid:pk>/` — Remove Folder Permission

### GET/POST `/files/` — List/Assign File Permissions
**Body (POST):** `{"file": "<uuid>", "permission_group": "<uuid>"}`

### DELETE `/files/<uuid:pk>/` — Remove File Permission

### GET `/check/folder/<uuid:folder_id>/` — Check My Folder Permissions
**Response:** `{can_view, can_upload, can_download, can_edit, can_delete}`

### GET `/check/file/<uuid:file_id>/` — Check My File Permissions
**Response:** Same as above. Checks file-level first, falls back to folder inheritance.

---

## 5. Audit Logs (`/api/v1/audit/`)

### GET `/logs/` — List Audit Logs (Admin)
**Query:** `?action=login&resource_type=user&user=<uuid>&ordering=-timestamp`  
**Retention:** 90 days (auto-cleaned by Celery)

### GET `/logs/<uuid:pk>/` — Audit Log Detail
### GET `/logs/user/<uuid:user_id>/` — Logs for Specific User

---

## 6. Notifications (`/api/v1/notifications/`)

### GET `/` — List My Notifications
**Query:** `?type=file_upload&is_read=false&priority=high`

### GET `/unread-count/` — Unread Count
**Response:** `{unread_count: 5}`

### POST `/<uuid:pk>/read/` — Mark as Read
### POST `/read-all/` — Mark All as Read
