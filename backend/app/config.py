from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str

    # Supabase Storage
    SUPABASE_URL: str
    SUPABASE_SERVICE_KEY: str

    # JWT
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440

    # Encryption
    AES_SECRET_KEY: str

    # Ethereum (Sepolia by default; logging is skipped when these are empty)
    WEB3_PROVIDER_URL: str = ""
    ETHEREUM_PRIVATE_KEY: str = ""
    ETHEREUM_CONTRACT_ADDRESS: str = ""
    ETHEREUM_CHAIN_ID: int = 11155111
    ETHEREUM_NETWORK: str = "sepolia"
    ETHERSCAN_BASE_URL: str = "https://sepolia.etherscan.io"
    BLOCKCHAIN_MAX_ATTEMPTS: int = 3
    # Upper bound on the fee per gas we are willing to pay, in gwei.
    BLOCKCHAIN_MAX_FEE_GWEI: float = 50.0

    # Upload safety (PDF, photo and Word uploads; DICOM has its own limits below)
    UPLOAD_MAX_MEGAPIXELS: int = 100
    # Uploads allowed in any rolling 24 hours (also counts imaging uploads)
    DAILY_UPLOAD_LIMIT_PATIENT: int = 30
    DAILY_UPLOAD_LIMIT_CENTER: int = 200

    # Only write an upload to the blockchain once it looks like a medical record (see record_check).
    # A file that fails is kept, privately, until the patient confirms it. Turn off to record everything.
    RECORD_CHECK_ENABLED: bool = True
    # How many different medical terms a report's text must contain.
    RECORD_CHECK_MIN_TERMS: int = 3

    # Medical imaging (DICOM) uploads
    IMAGING_MAX_UPLOAD_MB: int = 300
    # Encrypted parts stay below Supabase's per-file limit (50 MB on the free plan).
    IMAGING_PART_MAX_MB: int = 45
    IMAGING_MAX_FILES: int = 5000
    # Cap on the total unpacked size of a .zip, to reject zip bombs.
    IMAGING_MAX_UNPACKED_MB: int = 2048
    # Uploads wait here (encrypted) until processed; relative to the backend folder.
    IMAGING_STAGING_DIR: str = "storage/imaging_staging"
    IMAGING_PREVIEW_MAX_PX: int = 512
    # Slice viewer images (every slice, rendered once during processing)
    IMAGING_SLICE_MAX_PX: int = 512
    IMAGING_SLICE_MAX_PX_XRAY: int = 1024
    IMAGING_SLICE_JPEG_QUALITY: int = 85
    IMAGING_MAX_PROCESSING_ATTEMPTS: int = 3

    # Periodic jobs: blockchain retries/confirmations and revoked-token cleanup
    BACKGROUND_JOBS_ENABLED: bool = True
    BACKGROUND_JOBS_INTERVAL_SECONDS: int = 60

    # Handwritten prescription reading (detector + TrOCR + Urdu dose classifier).
    # The folder holds detector.pt, reader/ (TrOCR), urdu.pt and drug_names.csv; relative to the backend folder.
    RX_ENABLED: bool = True
    RX_MODELS_DIR: str = "storage/models/rx"
    RX_DEVICE: str = ""            # "cuda", "cpu", or empty to use the GPU when there is one
    RX_MAX_PROCESSING_ATTEMPTS: int = 3
    # Also read boxes the detector labels "text" and keep those that read as an English dose, when the
    # reader is at least this sure (it labels about a quarter of English doses as text). -1 turns it off.
    # On the 181 test pages: English doses found 27% -> 45%, understood correctly 9 -> 44 of 232.
    RX_TEXT_BOX_MIN_CONF: float = 0.5

    # OCR (Windows only — empty on Linux)
    TESSERACT_CMD: str = "tesseract"
    POPPLER_PATH: str = ""

    # Admin registration secret
    ADMIN_SECRET: str = "change-me-in-production"

    # Email (optional until email verification phase)
    MAIL_USERNAME: str = ""
    MAIL_PASSWORD: str = ""
    MAIL_FROM: str = ""
    MAIL_SERVER: str = ""
    MAIL_PORT: int = 587

    # Email verification: new accounts must confirm their address before logging in.
    # Set to false in development to allow test accounts with fake addresses.
    EMAIL_VERIFICATION_REQUIRED: bool = True
    EMAIL_VERIFICATION_EXPIRE_HOURS: int = 24
    # Minimum wait between resend requests for the same address.
    EMAIL_VERIFICATION_RESEND_COOLDOWN_SECONDS: int = 60
    # Base URL of the web app, used to build the link in the confirmation email.
    FRONTEND_URL: str = "http://localhost:5173"

    # Web addresses allowed to call the API from a browser (CORS), comma-separated.
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"
    # Optional pattern for more addresses, e.g. a Vercel project's preview deployments:
    # https://medlock-[a-z0-9-]+\.vercel\.app
    CORS_ORIGIN_REGEX: str = ""

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]

    class Config:
        env_file = ".env"


settings = Settings()
