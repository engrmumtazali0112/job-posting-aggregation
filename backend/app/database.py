from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from .config import settings


def _fail(reason: str) -> None:
    raise RuntimeError(
        f"Invalid DATABASE_URL in backend/.env: {reason}\n"
        "  Railway (from your PC): copy DATABASE_PUBLIC_URL from Railway -> Postgres -> Variables, e.g.\n"
        "    DATABASE_URL=postgresql://postgres:<url-encoded-password>@xxxx.proxy.rlwy.net:12345/railway?sslmode=require\n"
        "  Offline: DATABASE_URL=sqlite:///./jobs.db\n"
        "  Note: postgres.railway.internal only resolves inside Railway's own network."
    ) from None


def _normalise_url(raw: str) -> str:
    url = (raw or "").strip().strip("\"'").strip()      # stray quotes/spaces pasted around the value
    if not url:
        _fail("it is empty.")
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    if url.startswith("sqlite"):
        return url
    if any(p in url for p in ("YOUR-PROXY-HOST", "YOUR_PORT", "YOUR_HOST", "PASSWORD@")):
        _fail("it still contains a placeholder (YOUR-PROXY-HOST / YOUR_PORT). Paste the real host and port.")
    try:
        parsed = make_url(url)
        _ = parsed.port                                   # forces the port to be parsed as a number
    except (ValueError, ArgumentError) as exc:
        _fail(f"it could not be parsed ({exc}). The port must be a number and special characters in the "
              "password must be URL-encoded (@ -> %40, # -> %23, , -> %2C).")
    if not parsed.host:
        _fail("no host name was found.")
    if parsed.host.endswith(".railway.internal") and settings.environment != "production":
        print("[database] WARNING: postgres.railway.internal only works inside Railway. "
              "Use the public proxy host (xxxx.proxy.rlwy.net) when running on your PC.")
    return url


url = _normalise_url(settings.database_url)

if url.startswith("sqlite"):
    args = {"check_same_thread": False}
else:
    # connect_timeout = seconds libpq waits for the server to answer. Neon's free tier suspends after inactivity and can take
    # several seconds to wake up; without this the first connection can hang or die with "Socket is not connected".
    args = {"prepare_threshold": None, "connect_timeout": 30}

engine = create_engine(
    url,
    connect_args=args,
    pool_pre_ping=True,     # test a pooled connection before using it; replaces it if Neon closed it while idle
    pool_recycle=300,       # never reuse a connection older than 5 minutes (Neon drops idle ones)
    pool_timeout=30,        # max seconds to wait for a free connection from the pool
)
SessionLocal = sessionmaker(bind=engine, autoflush=False)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
