from app.main import app, create_app

# Import all models so SQLAlchemy relationship string resolution works.
# Order matters: dependent models must be imported BEFORE any class that
# references them via a string relationship name.
from app.modules.billing.models import CreditWallet, CreditTransaction, Subscription
from app.modules.payments.models import Payment
from app.modules.redeem_codes.models import RedeemCode
from app.modules.assets.models import Asset           # Asset before JobAsset (JobAsset→Asset)
from app.modules.users.models import LoginLog, RefreshToken, User, VerificationCode  # User before Job (Job→User)
from app.modules.jobs.models import Job, JobAsset      # last

__all__ = ["app", "create_app"]
