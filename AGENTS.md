# AGENTS.md

## Project Overview

This is an AI image generation mobile app.

Project structure:

* `backend/`: FastAPI backend
* `mobile/`: Flutter mobile app
* `admin/`: React + TypeScript + Vite + Ant Design admin panel
* `worker`: Celery worker for image generation jobs
* `storage`: Cloudflare R2
* `auth`: FastAPI custom Auth
* `image model`: OpenAI-compatible image model, currently expected to use `gpt-image-2`

The project already uses FastAPI custom Auth. Do not replace it with a new Auth system.

## Required Python Environment

For all backend Python commands, Codex must use this Python executable:

```powershell
D:\conda\envs\image-agent-backend\python.exe
```

Do not use system Python.

Do not use bare commands like:

```powershell
python
pip
pytest
alembic
uvicorn
```

unless you first verify they resolve to:

```powershell
D:\conda\envs\image-agent-backend\python.exe
```

For backend commands, always prefer absolute Python path:

```powershell
cd backend
D:\conda\envs\image-agent-backend\python.exe -m pytest
D:\conda\envs\image-agent-backend\python.exe -m alembic upgrade head
D:\conda\envs\image-agent-backend\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Before running backend commands, verify the Python environment:

```powershell
D:\conda\envs\image-agent-backend\python.exe -c "import sys; print(sys.executable); print(sys.version)"
```

Expected output must contain:

```text
D:\conda\envs\image-agent-backend\python.exe
```

If backend dependencies are missing, ask the user before installing anything.

If dependency installation is approved, use:

```powershell
D:\conda\envs\image-agent-backend\python.exe -m pip install <package>
```

## Current Goal Scope

The previous development goals have been completed or are no longer the active Codex goal:

1. Email verification-code Auth, SMTP Admin config, and image model Admin config.
2. Brush-mask local image editing.
3. Zpay payment integration.

The current development goal is now:

## Prompt Builder for Text-to-Image and Image-to-Image

Implement optional prompt block writing support for text-to-image and image-to-image modules.

User flow:

1. User can manually write a complete prompt in the main prompt textarea.
2. User can optionally open the prompt helper section.
3. User can fill any subset of prompt block fields.
4. User can generate a complete prompt from non-empty blocks.
5. User can append generated block prompt to the current prompt.
6. User can clear helper fields without clearing the main prompt.
7. The final prompt string is submitted to the existing image generation APIs.

Do not restart previous Auth, SMTP, image model config, brush-mask image editing, or Zpay payment goals unless a regression blocks this prompt builder feature.



## Auth Target

Registration must support email verification code only.

Login must support:

* email + password
* email + verification code

Phone login must be deprecated or hidden.

Target user APIs:

```http
POST /v1/auth/send-email-code
POST /v1/auth/register-email-code
POST /v1/auth/login-email-password
POST /v1/auth/login-email-code
POST /v1/auth/refresh
POST /v1/auth/logout
GET  /v1/me
```

Optional:

```http
POST /v1/auth/reset-password-email-code
```

Email code requirements:

* `purpose` supports `register`, `login`, `reset_password`
* 6 digit code
* 5 minute expiry
* same email resend interval: 60 seconds
* same email max 5 sends per hour
* same IP max 20 sends per hour
* verification code must be hashed in DB
* never return code to frontend
* mock email provider may log code in development only

Registration requirements:

* `POST /v1/auth/register-email-code`
* requires email, code, password, optional nickname
* verify code with purpose `register`
* create user
* set `email_verified=true`
* set `status=active`
* hash password
* initialize wallet if existing project logic supports it
* return access token, refresh token, user

Password login requirements:

* `POST /v1/auth/login-email-password`
* email + password
* do not reveal whether email exists
* return `INVALID_CREDENTIALS` for wrong email/password
* update `last_login_at`
* write `login_logs`

Email code login requirements:

* `POST /v1/auth/login-email-code`
* email must already exist
* verify code with purpose `login`
* do not auto-register on login
* update `last_login_at`
* write `login_logs`

Phone login requirements:

* Deprecate `/v1/auth/send-phone-code`
* Deprecate `/v1/auth/login-phone`
* Either return `410 Gone` or `DEPRECATED_AUTH_METHOD`
* Do not delete historical phone data

## SMTP Admin Config Target

Use existing `app_configs`, but do not weaken the generic config editor.

Implement a dedicated secure config service.

Use:

```text
config_key = "smtp"
```

Store `config_value` like:

```json
{
  "enabled": true,
  "host": "smtp.example.com",
  "port": 465,
  "username": "noreply@example.com",
  "password_ciphertext": "...",
  "from_email": "noreply@example.com",
  "from_name": "AI Image App",
  "use_tls": false,
  "use_ssl": true,
  "timeout_seconds": 10,
  "code_subject": "你的验证码",
  "code_template": "你的验证码是：{{code}}，{{minutes}} 分钟内有效。"
}
```

Admin API should accept `password`, but database must store `password_ciphertext`.

Admin APIs:

```http
GET  /v1/admin/configs/smtp
PUT  /v1/admin/configs/smtp
POST /v1/admin/configs/smtp/test
```

Admin responses must never return `password_ciphertext`.

Responses should include:

```json
{
  "password_configured": true,
  "password_masked": "已配置"
}
```

If password is empty or omitted on update, keep the old encrypted password.

## Image Model Admin Config Target

Use existing `app_configs`, but do not weaken the generic config editor.

Use:

```text
config_key = "image_model"
```

Store `config_value` like:

```json
{
  "enabled": true,
  "provider": "openai_compatible",
  "base_url": "https://api.openai.com/v1",
  "api_key_ciphertext": "...",
  "model": "gpt-image-2",
  "timeout_seconds": 120
}
```

Admin API should accept `api_key`, but database must store `api_key_ciphertext`.

Admin APIs:

```http
GET  /v1/admin/configs/image-model
PUT  /v1/admin/configs/image-model
POST /v1/admin/configs/image-model/test
```

Admin responses must never return `api_key_ciphertext`.

Responses should include:

```json
{
  "api_key_configured": true,
  "api_key_masked": "sk-****abcd"
}
```

If api_key is empty or omitted on update, keep the old encrypted api_key.

## Sensitive Config Encryption

Sensitive fields:

* `smtp.password`
* `image_model.api_key`

Requirements:

1. Use backend env `CONFIG_ENCRYPTION_KEY`.
2. Encrypt sensitive values before saving to `app_configs`.
3. Decrypt only for backend runtime use.
4. Return only masked/configured values to Admin.
5. Never return sensitive plaintext to Admin.
6. Never return sensitive plaintext to Flutter.
7. Never log sensitive plaintext.
8. Never store sensitive plaintext in `admin_audit_logs`.
9. If `CONFIG_ENCRYPTION_KEY` is missing, saving sensitive config must fail with a clear error.

## Image Model Runtime Target

The worker and image model client must read runtime config from Admin config.

Do not rely only on `.env` for:

* OpenAI-compatible API key
* base_url
* image model name

Runtime config must include:

* enabled
* provider
* base_url
* api_key
* model
* timeout_seconds

If config is invalid, fail clearly with error codes such as:

* `IMAGE_MODEL_DISABLED`
* `IMAGE_MODEL_API_KEY_MISSING`
* `IMAGE_MODEL_BASE_URL_MISSING`
* `IMAGE_MODEL_MISSING`

Do not log api_key.

## Admin Frontend Target

Add structured pages for:

* SMTP config
* Image model config

Do not use the generic JSON config editor for sensitive config.

Sensitive input fields should be blank by default and show configured status.

Do not store SMTP password or image model API key in:

* localStorage
* sessionStorage
* persisted Zustand state
* logs

## Flutter Auth Target

Flutter Auth UI must support:

1. Email verification-code registration.
2. Email password login.
3. Email verification-code login.

Flutter should remove or hide:

* phone login
* phone verification-code login
* deprecated third-party login entries if not used

Flutter must not contain:

* SMTP password
* image_model.api_key
* CONFIG_ENCRYPTION_KEY
* OpenAI-compatible API key

Flutter should only use backend API base URL.

## Brush-mask Image Editing Target

### Flutter Target

Flutter must support local brush-mask editing.

Requirements:

1. Add or reuse a local image editing page.
2. User can open or select an image.
3. User can paint over the region to edit.
4. Use `Image` plus `CustomPaint` overlay.
5. Support brush size adjustment.
6. Support undo.
7. Support clear mask.
8. Export `mask.png`.
9. `mask.png` must have the same width and height as the original image.
10. `mask.png` must be RGBA PNG with alpha channel.
11. Mask alpha rule:

    * painted area: alpha = 0, editable
    * unpainted area: alpha = 255, preserved
12. Correctly handle `BoxFit.contain` coordinate mapping from screen coordinates to original image pixels.
13. Do not record brush strokes outside the displayed image area.
14. Upload original image and mask through the existing asset upload flow.
15. Submit an `edit_image` job after the user enters a prompt.
16. Flutter must not call OpenAI directly.
17. Flutter must not contain `image_model.api_key`, `CONFIG_ENCRYPTION_KEY`, or any OpenAI-compatible API key.

### Backend API Target

Add or complete this API:

```http
POST /v1/jobs/edit-image
```

Request body:

```json
{
  "image_asset_id": "uuid",
  "mask_asset_id": "uuid",
  "prompt": "把涂抹区域改成一只橘猫",
  "quality": "medium",
  "size": "auto"
}
```

Backend requirements:

1. Must require active user.
2. Verify `image_asset_id` belongs to the current user.
3. Verify `mask_asset_id` belongs to the current user.
4. Verify original image exists.
5. Verify mask exists.
6. Verify mask is PNG.
7. Verify mask has alpha channel.
8. Verify original image and mask dimensions match.
9. Verify file size is within model limits.
10. Create job with `type = edit_image`.
11. Store metadata:

    * `image_asset_id`
    * `mask_asset_id`
    * `prompt`
    * `quality`
    * `size`
    * `edit_mode = brush_mask`
12. Link `job_assets`:

    * `input_image`
    * `input_mask`
13. Use existing credit/subscription charging logic.
14. Queue Celery worker task.
15. Do not call the image model in the FastAPI request thread.

### Worker Target

Worker must process `edit_image` jobs.

Requirements:

1. Download original image and mask to temporary files.
2. Re-validate image and mask dimensions.
3. Re-validate mask PNG and alpha channel.
4. Read `image_model` runtime config from Admin `app_configs`.
5. Use configured:

   * `enabled`
   * `provider`
   * `base_url`
   * `api_key`
   * `model`
   * `timeout_seconds`
6. If `image_model.enabled=false`, fail with `IMAGE_MODEL_DISABLED`.
7. If API key is missing, fail with `IMAGE_MODEL_API_KEY_MISSING`.
8. If base URL is missing, fail with `IMAGE_MODEL_BASE_URL_MISSING`.
9. If model is missing, fail with `IMAGE_MODEL_MISSING`.
10. Call OpenAI-compatible image edit endpoint using original image, mask, and prompt.
11. Use the model from Admin config, usually `gpt-image-2`.
12. Automatically enhance the user prompt:

```text
Only edit the masked transparent area. Keep all unmasked areas unchanged, including composition, lighting, background, colors, camera angle, people, objects, and details. User instruction: {user_prompt}
```

13. Save output image to R2.
14. Create output asset.
15. Link output asset to `job_assets` as `output_image`.
16. Update job status to `succeeded`.
17. On failure, update job status to `failed` and save a clear `error_message`.
18. Clean temporary files.
19. Never log `image_model.api_key`.

### Admin Target

Admin must support inspecting `edit_image` jobs.

Requirements:

1. Job list supports `edit_image` type.
2. Job detail shows:

   * input image
   * input mask
   * output image
   * prompt
   * metadata
   * error message
3. Mask image can be previewed.
4. Admin does not need to edit mask, only inspect it.

### Testing Requirements

Add or run tests for:

1. Unauthorized user cannot create `edit_image` job.
2. User cannot use another user's image asset.
3. User cannot use another user's mask asset.
4. Non-PNG mask is rejected.
5. Mask without alpha channel is rejected.
6. Mismatched image/mask dimensions are rejected.
7. Valid image + mask creates queued `edit_image` job.
8. Worker handles missing `image_model` config.
9. Worker mock image edit creates output asset.
10. Admin can display `edit_image` job detail.
11. Flutter analyze or Dart analyze passes, or failures are clearly documented.

### Important Constraints

1. Do not rewrite the whole project.
2. Do not recreate backend, mobile, or admin.
3. Do not upgrade major dependencies unless necessary and explained.
4. Do not expose or log `image_model.api_key`.
5. Do not call OpenAI from Flutter.
6. Do not call the image model in the FastAPI request thread.
7. Use the existing assets/jobs/job_assets/worker/R2 flow as much as possible.
8. Keep the previous email Auth, SMTP, and image model Admin config functionality working.

## Zpay Payment Target

### Goal

Add Zpay 易支付 support to the app and Admin panel.

Zpay should be used as a configurable payment provider for credits and subscription purchases.

Do not replace Apple IAP or Google Play Billing.

### Admin Config Target

Use existing `app_configs` and secure config encryption.

Use:

```text
config_key = "zpay"
```

Store `config_value` like:

```json
{
  "enabled": true,
  "gateway_url": "https://zpayz.cn",
  "pid": "...",
  "key_ciphertext": "...",
  "sign_type": "MD5",
  "submit_path": "/submit.php",
  "mapi_path": "/mapi.php",
  "api_path": "/api.php",
  "supported_pay_types": ["alipay", "wxpay"],
  "notify_url": "https://your-domain.com/v1/billing/zpay/notify",
  "return_url": "https://your-domain.com/payment/result"
}
```

Admin API should accept `key`, but database must store only `key_ciphertext`.

Admin response must never return `key` or `key_ciphertext`.

Admin APIs:

```http
GET  /v1/admin/configs/zpay
PUT  /v1/admin/configs/zpay
POST /v1/admin/configs/zpay/test
```

If `key` is empty or omitted on update, keep the old encrypted key.

### User Billing APIs

Add or complete:

```http
POST /v1/billing/zpay/create-order
GET  /v1/billing/orders/{order_id}
```

Create order request:

```json
{
  "product_id": "credits_100",
  "pay_type": "alipay"
}
```

Create order response:

```json
{
  "order_id": "...",
  "out_trade_no": "...",
  "pay_url": "https://zpayz.cn/submit.php?..."
}
```

Requirements:

1. User must be logged in.
2. Create a local payment order before redirecting to Zpay.
3. `out_trade_no` must be unique.
4. `provider = "zpay"`.
5. Initial order status is `pending`.
6. Do not trust amount from Flutter.
7. Product price must come from backend product table or backend config.
8. User can only query their own orders.

### Zpay Callback APIs

Add:

```http
GET  /v1/billing/zpay/notify
POST /v1/billing/zpay/notify
GET  /v1/billing/zpay/return
```

Notify requirements:

1. Verify MD5 signature.
2. Verify `pid` matches Admin config.
3. Verify `trade_status == TRADE_SUCCESS`.
4. Verify `out_trade_no` exists.
5. Verify paid amount equals local order amount.
6. Verify order provider is `zpay`.
7. Save raw callback payload.
8. Must be idempotent.
9. Duplicate notify must not double-grant credits or subscription.
10. On success, mark order as paid, save provider trade number, save `paid_at`, and grant credits or subscription.
11. Return plain text `success` only after successful verification and processing.
12. If verification fails, do not grant anything.

### Zpay MD5 Signing

Signing requirements:

1. Exclude `sign`, `sign_type`, and empty values.
2. Sort parameters by ASCII key order.
3. Join as `key=value&key=value`.
4. Do not URL-encode values before signing.
5. Append merchant key.
6. MD5 lowercase.

### Flutter Target

Flutter should support Zpay checkout.

Requirements:

1. User can select a credits or subscription product.
2. User can select `alipay` or `wxpay`.
3. Flutter calls backend to create order.
4. Flutter opens returned `pay_url`.
5. Flutter polls order status.
6. When order status becomes `paid`, refresh user credits/subscription.
7. Flutter must not contain Zpay key.
8. Flutter must not implement signing logic.

### Admin Frontend Target

Admin should add a structured Zpay config page.

Requirements:

1. Key input is blank by default.
2. If key is configured, show configured/masked status.
3. Empty key update keeps old encrypted key.
4. Do not store key in localStorage, sessionStorage, or persisted frontend state.

### Security Requirements

1. Zpay merchant key must be encrypted at rest.
2. Zpay merchant key must be decrypted only in backend runtime.
3. Zpay merchant key must never be returned to Admin or Flutter.
4. Zpay merchant key must never be logged.
5. Callback must verify signature and amount.
6. Callback must be idempotent.
7. Credits/subscription must be granted exactly once.
8. Normal user token must not access Admin Zpay config APIs.
9. Admin token must not be accepted as user token for creating orders.


## Prompt Builder Target

### Core Principle

The main prompt textarea is always the primary input.

Prompt helper fields are optional helper inputs.

Do not make any helper field required.

Do not remove or weaken existing manual prompt input behavior.

Do not automatically overwrite the main prompt after the user manually edits it.

Only update the main prompt when the user explicitly taps:

1. Generate prompt
2. Append to prompt

### UI Target

Add a collapsible prompt helper section under the main prompt textarea.

The prompt helper should support these modes:

1. General image helper
2. Poster design helper
3. Image-to-image helper when applicable

Recommended UI structure:

```text
Main prompt textarea

Prompt helper section
  - General image helper
  - Poster design helper
  - Image-to-image helper when applicable

Buttons:
  - Generate prompt
  - Append to prompt
  - Clear helper fields
```

### General Image Helper Fields

For text-to-image, support these optional fields:

1. Subject
2. Action / state
3. Scene
4. Style
5. Lighting
6. Camera / composition
7. Color mood
8. Details
9. Quality
10. Negative / avoid content

All fields are optional.

Generated prompt should only include non-empty fields.

### Image-to-Image Helper Fields

For image-to-image, support these optional fields:

1. Edit goal
2. Keep unchanged
3. Change target
4. Reference style
5. Scene change
6. Lighting change
7. Details
8. Similarity requirement
9. Negative / avoid content

All fields are optional.

Generated prompt should emphasize what to keep and what to change.

### Poster Design Helper Fields

Add a separate poster-specific helper section.

Fields:

1. Poster purpose
2. Theme / key message
3. Target audience
4. Main visual
5. Poster style
6. Color scheme
7. Layout
8. Aspect ratio / usage
9. Headline
10. Subheadline
11. CTA text
12. Reserve text area
13. Background only / no actual text
14. Negative / avoid content

All fields are optional.

### Poster Prompt Behavior

Poster prompt generation must use a poster-specific template.

The generated prompt should describe:

1. Poster purpose
2. Target audience
3. Core theme or selling point
4. Main visual
5. Visual style
6. Color scheme
7. Layout hierarchy
8. Reserved text areas
9. Aspect ratio or usage
10. Negative constraints

If `background only / no actual text` is enabled, instruct the image model to generate a no-text poster background with clear reserved areas for headline, subheadline, and CTA.

If `reserve text area` is enabled, instruct the image model to leave clean and readable empty regions for text.

Important:

1. Do not rely on the image model to generate accurate Chinese text.
2. Prefer no-text poster background for production-quality poster workflows.
3. The app may later render real headline, subheadline, and CTA text on top of the generated poster background.

### Prompt Composition Rules

Use natural readable sentences.

Only include fields that are not empty.

Do not generate awkward placeholder text for empty fields.

Do not duplicate content already in the main prompt unless the user explicitly taps Append.

If the main prompt has content and the user taps Append, append the generated helper prompt after the existing prompt.

If the user taps Generate, replace the main prompt with the generated helper prompt.

### Data Target

Submit the final prompt string to existing generation APIs.

Do not require backend API changes unless metadata already supports prompt blocks.

If job metadata supports it, save helper fields under:

```json
{
  "prompt_blocks": {
    "general": {},
    "image_to_image": {},
    "poster": {}
  }
}
```

Do not make prompt blocks required in backend validation.

Do not break existing:

1. Text-to-image flow
2. Image-to-image flow
3. Brush-mask local edit flow
4. Zpay payment flow
5. Auth flow

### Suggested Prompt Templates

General text-to-image template:

```text
Generate an image of {subject}. {action_state}. The scene is {scene}. The style is {style}. Lighting: {lighting}. Composition: {camera_composition}. Color mood: {color_mood}. Details: {details}. Quality: {quality}. Avoid: {negative}.
```

Image-to-image template:

```text
Based on the input image, {edit_goal}. Keep unchanged: {keep_unchanged}. Change: {change_target}. Style: {reference_style}. Scene change: {scene_change}. Lighting change: {lighting_change}. Details: {details}. Similarity requirement: {similarity_requirement}. Avoid: {negative}.
```

Poster design template:

```text
Create a {poster_purpose} poster for {target_audience}. The core theme is {theme}. The main visual is {main_visual}. Use a {poster_style} style with {color_scheme} colors. Layout: {layout}. Aspect ratio / usage: {aspect_ratio_usage}. Reserve clear areas for headline, subheadline, and CTA if requested. If background-only mode is enabled, do not generate any actual readable text, only create a clean poster background and visual layout. Avoid: {negative}.
```

### Testing Requirements

Add or run tests where practical:

1. Existing manual prompt input still works.
2. Empty helper fields do not block generation.
3. Generate prompt uses only non-empty fields.
4. Append prompt keeps existing prompt content.
5. Clear helper fields does not clear the main prompt.
6. Poster background-only mode adds no-text instructions.
7. Poster reserve-text mode adds text-area instructions.
8. Text-to-image flow still submits final prompt.
9. Image-to-image flow still submits final prompt.
10. Flutter analyze or Dart analyze passes, or failures are clearly documented.

### Important Constraints

1. Do not rewrite the whole project.
2. Do not recreate backend, mobile, or admin.
3. Do not upgrade major dependencies unless necessary and explained.
4. Do not change image generation APIs unless necessary.
5. Do not remove existing prompt input behavior.
6. Do not make helper fields required.
7. Do not store secrets in frontend code.
8. Keep previous features working.
