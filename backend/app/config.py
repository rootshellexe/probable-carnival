import re
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
SEED_DIR = Path(__file__).resolve().parent / "seed"
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(ROOT_DIR / ".env",), extra="ignore")

    data_sources: str = "demo"
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_regions: str = "ap-southeast-2"
    github_token: str = ""
    github_repos: str = ""
    gemini_api_key: str = ""
    llm_model: str = "gemini-3.5-flash-lite"
    llm_rpm: int = 8
    min_age_hours: int = 24
    owner_confidence_threshold: float = 0.6
    rollout_phase: int = 2
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'cloudreaper.db').as_posix()}"

    @property
    def sources(self) -> list[str]:
        return [s.strip() for s in self.data_sources.split(",") if s.strip()]

    @property
    def regions(self) -> list[str]:
        return [r.strip() for r in self.aws_regions.split(",") if r.strip()]

    @property
    def repos(self) -> list[str]:
        """Accepts owner/repo or a full GitHub URL."""
        out = []
        for r in self.github_repos.split(","):
            r = r.strip().rstrip("/").removesuffix(".git")
            r = re.sub(r"^(https?://)?(www\.)?github\.com/", "", r, flags=re.I)
            if r.count("/") == 1:
                out.append(r)
        return out


@lru_cache
def get_settings() -> Settings:
    return Settings()
