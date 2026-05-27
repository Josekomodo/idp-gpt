"""Local IDP package for exam correction."""

from local_idp.config import ExamConfig, load_config
from local_idp.pipeline import run_correction

__all__ = ["ExamConfig", "load_config", "run_correction"]
