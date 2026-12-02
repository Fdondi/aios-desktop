"""Prompt masking for linked third-party AI models (AIOS-Prompt-Masking-Feature).

Only conversations and video prompts for a linked resource (Claude, ChatGPT, Gemini, Hunyuan via
fal.ai, ...) are masked; the company server and the local model are sent what they always were.
See ``detect`` (what is found), ``masker`` (placeholders and restoring) and ``rules`` (settings).
"""

from aios_backend.privacy.detect import CATEGORIES
from aios_backend.privacy.masker import INSTRUCTION, Masked, Restorer, mask
from aios_backend.privacy.rules import (
    HEALTH_CHECK_MODES,
    LOCKED,
    SWITCHABLE,
    Policy,
    health_check_applies,
    policy,
)

__all__ = [
    "CATEGORIES",
    "HEALTH_CHECK_MODES",
    "INSTRUCTION",
    "LOCKED",
    "SWITCHABLE",
    "Masked",
    "Policy",
    "Restorer",
    "health_check_applies",
    "mask",
    "policy",
]
