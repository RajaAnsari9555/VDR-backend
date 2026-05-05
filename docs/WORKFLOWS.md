# VDR Backend — System Workflows & Architecture

## Data Model Relationships

```
Organization (1) ──┬── (*) User
                   ├── (*) Folder
                   ├── (*) File
                   ├── (*) PermissionGroup
                   ├── (*) AuditLog
                   └── (*) Notification

User ──┬── (*) EmailOTP
       ├── (*) FileActivity
       ├── (*) AuditLog
       └── (*) Notification

Folder ──┬── (*) Folder (children, self-referencing)
         ├── (*) File
         └── (*) FolderPermission

File ──┬── (*) File (versions, self-referencing)
       ├── (*) FileActivity
       └── (*) FilePermission

PermissionGroup ──┬── (*↔*) User (members M2M)
                  ├── (*) FolderPermission
                  └── (*) FilePermission
```

---

## Workflow 1: User Registration & Email Verification

```
Client                    Django                   Celery              Email
  │                         │                        │                   │
  ├─POST /auth/register/──→ │                        │                   │
  │                         ├─ Validate password     │                   │
  │                         ├─ Create User (unverified)                  │
  │                         ├─ Generate OTP ─────────┤                   │
  │                         ├─ AuditLog: register    │                   │
  │  ←── 201 {email} ──────┤                        │                   │
  │                         │    send_otp_email ────→├──→ OTP Email ───→│
  │                         │                        │                   │
  ├─POST /auth/verify-email/→                        │                   │
  │     {email, otp}        ├─ verify_otp()          │                   │
  │                         ├─ Set is_email_verified  │                   │
  │                         ├─ AuditLog: email_verified                  │
  │  ←── 200 Success ──────┤  send_welcome_email ──→├──→ Welcome ─────→│
```

---

## Workflow 2: Login (Standard & 2FA)

### Standard Login (2FA disabled)
```
Client                    Django                   
  ├─POST /auth/login/────→ │
  │   {email, password}    ├─ Validate credentials
  │                        ├─ Check email_verified=true
  │                        ├─ Check is_active=true
  │                        ├─ Generate JWT (access 15min + refresh 7d)
  │                        ├─ JWT contains: email, role, org_id, is_super_admin
  │                        ├─ Update last_login_ip
  │                        ├─ AuditLog: login
  │  ←── 200 {access, refresh, user} ──┤
```

### 2FA Login
```
Client                    Django                   Celery
  ├─POST /auth/login/────→ │                        │
  │                        ├─ Credentials valid      │
  │                        ├─ 2FA enabled → Generate OTP
  │  ←── 200 {requires_2fa: true} ─────┤           │
  │                        │    send_otp_email ────→ │
  │                        │                        │
  ├─POST /auth/verify-2fa/→│                        │
  │   {email, otp}         ├─ verify_otp()          │
  │                        ├─ Generate JWT tokens    │
  │                        ├─ AuditLog: login_2fa    │
  │  ←── 200 {access, refresh, user} ──┤           │
```

---

## Workflow 3: Password Reset

```
Client                    Django                   Celery
  ├─POST /auth/password-reset/──→ │                 │
  │   {email}              ├─ Find user (silent fail)│
  │                        ├─ Generate OTP ─────────→│──→ Reset Email
  │  ←── 200 "OTP sent if account exists" ──────────┤
  │                        │                        │
  ├─POST /auth/password-reset/confirm/ ───→ │       │
  │   {email, otp, new_password, confirm}   │       │
  │                        ├─ verify_otp()          │
  │                        ├─ Validate password complexity
  │                        ├─ Set new password       │
  │                        ├─ AuditLog: password_reset│
  │  ←── 200 Success ─────┤                        │
```

---

## Workflow 4: File Upload (with Versioning)

```
Client                    Django                   MinIO
  ├─POST /files/upload/──→ │                        │
  │  (multipart: file,     ├─ Validate file ≤ 100MB │
  │   folder_id, desc)     ├─ Validate folder exists │
  │                        ├─ Check org storage quota│
  │                        ├─ Calculate SHA-256 hash │
  │                        ├─ Generate S3 key: {org_id}/{uuid}{ext}
  │                        ├─ Upload to MinIO ──────→│
  │                        │                        │
  │                        ├─ Check same filename exists?
  │                        │   YES → version = old + 1
  │                        │         Mark old as is_latest=false
  │                        │         Prune versions > 10
  │                        │   NO  → version = 1
  │                        │
  │                        ├─ Create File record
  │                        ├─ Update org.storage_used (atomic)
  │                        ├─ Create FileActivity: upload
  │                        ├─ AuditLog: file_uploaded
  │  ←── 201 {file data} ─┤
```

---

## Workflow 5: File Download

```
Client                    Django                   MinIO
  ├─GET /files/{id}/download/→│                     │
  │                        ├─ Verify org membership  │
  │                        ├─ Generate presigned URL (1hr) ──→│
  │                        ├─ Increment download_count (atomic)
  │                        ├─ Create FileActivity: download
  │                        ├─ AuditLog: file_downloaded
  │  ←── 200 {download_url, file_name} ────────────┤
  │                        │                        │
  ├─GET download_url ──────────────────────────────→│
  │  ←── File binary ──────────────────────────────┤
```

---

## Workflow 6: Permission Resolution

```
Check user permissions for a FILE:
  1. Is user super_admin or org admin? → ALL permissions granted
  2. Check FilePermission (file-level override)?
     → If exists: use those permissions
  3. Fall back to FolderPermission on parent folder?
     → Check direct folder permissions
     → If inherit=true, walk up parent folders until match found
  4. Cache result in Redis (5 min TTL)

Permission flags: can_view, can_upload, can_download, can_edit, can_delete
Default: NO access until explicitly granted via PermissionGroup
```

---

## Workflow 7: Folder Deletion (Cascade)

```
DELETE /folders/{id}/
  ├─ Soft-delete folder (is_deleted=true, deleted_at=now)
  ├─ For each child folder (recursive):
  │   └─ Soft-delete child folder
  ├─ For each file in folder:
  │   └─ Soft-delete file
  ├─ AuditLog: folder_deleted
  │
  After 30 days → Celery cleanup_deleted_files task:
  ├─ Delete from MinIO storage
  ├─ Subtract size from org.storage_used
  └─ Hard delete DB record
```

---

## Workflow 8: User Invitation

```
Admin                     Django                   Celery
  ├─POST /users/invite/──→ │                        │
  │  {email, name, role}   ├─ Check email not taken  │
  │                        ├─ Create user (temp password, unverified)
  │                        ├─ Assign to admin's org  │
  │                        ├─ Generate OTP           │
  │                        ├─ AuditLog: user_invited │
  │  ←── 201 {user} ──────┤  send_otp_email ──────→│──→ Verify Email
```

---

## Cross-Module Connections

| Action | Modules Triggered |
|--------|------------------|
| Register | Accounts → Audit → Celery (email) |
| Login | Accounts → Audit |
| Login (2FA) | Accounts → Audit → Celery (OTP email) |
| File Upload | Filesystem → MinIO → Organizations (storage) → Audit |
| File Download | Filesystem → MinIO (presigned URL) → Audit |
| File Delete | Filesystem → Audit → Celery (30d cleanup → MinIO delete) |
| Create Permission | Permissions → Audit → Redis (cache invalidate) |
| Change Role | Accounts → Audit |
| Invite User | Accounts → Organizations → Audit → Celery (email) |
| Password Reset | Accounts → Audit → Celery (email) |

---

## Celery Scheduled Tasks

| Task | Schedule | Purpose |
|------|----------|---------|
| `cleanup_deleted_files` | Daily | Permanently delete files past 30-day retention |
| `cleanup_deleted_folders` | Daily | Permanently delete folders past 30-day retention |
| `cleanup_old_audit_logs` | Daily | Delete audit logs older than 90 days |

---

## Role Access Matrix

| Endpoint Category | SuperAdmin | Admin | Partner | Viewer |
|-------------------|:----------:|:-----:|:-------:|:------:|
| Create Organization | ✅ | ❌ | ❌ | ❌ |
| Manage Organization | ✅ | ✅ (own) | ❌ | ❌ |
| Invite Users | ✅ | ✅ | ❌ | ❌ |
| Change Roles | ✅ | ✅ | ❌ | ❌ |
| List Users | ✅ (all) | ✅ (own org) | ❌ | ❌ |
| Create Folders | ✅ | ✅ | ✅ | ✅ |
| Upload Files | ✅ | ✅ | via perm group | via perm group |
| Download Files | ✅ | ✅ | via perm group | via perm group |
| Manage Permissions | ✅ | ✅ | ❌ | ❌ |
| View Audit Logs | ✅ (all) | ✅ (own org) | ❌ | ❌ |
| View Notifications | ✅ | ✅ | ✅ | ✅ |
