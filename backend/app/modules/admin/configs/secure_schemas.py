from pydantic import BaseModel, ConfigDict, EmailStr, Field

_secure_config = ConfigDict(extra="forbid")


class SmtpSecureConfigUpdateRequest(BaseModel):
    model_config = _secure_config

    enabled: bool = False
    host: str = Field(default="", max_length=512)
    port: int = Field(default=465, ge=1, le=65535)
    username: str = Field(default="", max_length=320)
    password: str | None = Field(default=None, max_length=2048)
    from_email: str = Field(default="", max_length=320)
    from_name: str = Field(default="AI Image App", max_length=120)
    use_tls: bool = False
    use_ssl: bool = True
    timeout_seconds: int = Field(default=10, ge=1, le=120)
    code_subject: str = Field(default="你的验证码", max_length=200)
    code_template: str = Field(default="你的验证码是：{{code}}，{{minutes}} 分钟内有效。", max_length=2000)


class SmtpSecureConfigResponse(BaseModel):
    model_config = _secure_config

    enabled: bool
    host: str
    port: int
    username: str
    password_configured: bool
    password_masked: str
    from_email: str
    from_name: str
    use_tls: bool
    use_ssl: bool
    timeout_seconds: int
    code_subject: str
    code_template: str


class SmtpInternalConfig(BaseModel):
    model_config = _secure_config

    enabled: bool
    host: str
    port: int
    username: str
    password: str
    from_email: str
    from_name: str
    use_tls: bool
    use_ssl: bool
    timeout_seconds: int
    code_subject: str
    code_template: str


class SmtpTestRequest(BaseModel):
    model_config = _secure_config

    to_email: EmailStr


class SecureConfigTestResponse(BaseModel):
    model_config = _secure_config

    ok: bool = True


class ImageModelSecureConfigUpdateRequest(BaseModel):
    model_config = _secure_config

    enabled: bool = False
    provider: str = Field(default="openai_compatible", max_length=80)
    base_url: str = Field(default="", max_length=1024)
    api_key: str | None = Field(default=None, max_length=2048)
    model: str = Field(default="gpt-image-2", max_length=120)
    timeout_seconds: int = Field(default=240, ge=1, le=300)
    backup_image_model_enabled: bool = False
    backup_image_model_base_url: str = Field(default="https://grsaiapi.com", max_length=1024)
    backup_image_model_api_key: str | None = Field(default=None, max_length=2048)
    backup_image_model_clear_api_key: bool = False
    backup_image_model_name: str = Field(default="gpt-image-2", max_length=120)
    backup_image_model_reply_type: str = Field(default="json", max_length=32)


class ImageModelSecureConfigResponse(BaseModel):
    model_config = _secure_config

    enabled: bool
    provider: str
    base_url: str
    api_key_configured: bool
    api_key_masked: str
    model: str
    timeout_seconds: int
    backup_image_model_enabled: bool
    backup_image_model_base_url: str
    backup_image_model_api_key_configured: bool
    backup_image_model_api_key_masked: str
    backup_image_model_name: str
    backup_image_model_reply_type: str


class ImageModelInternalConfig(BaseModel):
    model_config = _secure_config

    enabled: bool
    provider: str
    base_url: str
    api_key: str
    model: str
    timeout_seconds: int
    backup_image_model_enabled: bool
    backup_image_model_base_url: str
    backup_image_model_api_key: str
    backup_image_model_name: str
    backup_image_model_reply_type: str


class ZpaySecureConfigUpdateRequest(BaseModel):
    model_config = _secure_config

    enabled: bool = False
    gateway_url: str = Field(default="https://zpayz.cn", max_length=1024)
    site_name: str = Field(default="SuiXin Image", max_length=120)
    pid: str = Field(default="", max_length=128)
    cid: str = Field(default="", max_length=512)
    alipay_cid: str = Field(default="", max_length=512)
    wxpay_cid: str = Field(default="", max_length=512)
    key: str | None = Field(default=None, max_length=2048)
    sign_type: str = Field(default="MD5", max_length=16)
    submit_path: str = Field(default="/submit.php", max_length=256)
    mapi_path: str = Field(default="/mapi.php", max_length=256)
    api_path: str = Field(default="/api.php", max_length=256)
    supported_pay_types: list[str] = Field(default_factory=lambda: ["alipay", "wxpay"])
    notify_url: str = Field(default="", max_length=1024)
    return_url: str = Field(default="", max_length=1024)


class ZpaySecureConfigResponse(BaseModel):
    model_config = _secure_config

    enabled: bool
    gateway_url: str
    site_name: str
    pid: str
    cid: str
    alipay_cid: str
    wxpay_cid: str
    key_configured: bool
    key_masked: str
    sign_type: str
    submit_path: str
    mapi_path: str
    api_path: str
    supported_pay_types: list[str]
    notify_url: str
    return_url: str


class ZpayInternalConfig(BaseModel):
    model_config = _secure_config

    enabled: bool
    gateway_url: str
    site_name: str = "SuiXin Image"
    pid: str
    cid: str = ""
    alipay_cid: str = ""
    wxpay_cid: str = ""
    key: str
    sign_type: str
    submit_path: str
    mapi_path: str
    api_path: str
    supported_pay_types: list[str]
    notify_url: str
    return_url: str
