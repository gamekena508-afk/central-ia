"""OmniVoice codebook fusion, aligned with laboratory runner (no XTTS)."""
from __future__ import annotations
import hashlib
from pathlib import Path

# Only known, local reference identities are accepted; no user-provided file paths.
PAIRS = {
    "celia-blondie": ("celia-oficial-v2.wav", "voice_preview_blondie - intense woman.wav"),
    "julian-lucas": ("julian-pessoal.wav", "voice_preview_lucas - engaging, captivating and kind_converted.wav"),
}
ALLOWED_ALPHA = (0.75, 0.875)


def resolve_pair(root: Path, pair: str):
    if pair not in PAIRS:
        raise ValueError("fusion_pair_not_authorized")
    folder = Path(root) / "data" / "referencias-voz" / "oficiais-xtts-migradas"
    paths = tuple(folder / filename for filename in PAIRS[pair])
    if any(not f.is_file() for f in paths):
        raise FileNotFoundError("fusion_references_not_migrated")
    return paths


def compose_prompt(model, prompt_a, prompt_b, alpha: float):
    """Replace discrete acoustic codebooks from B into the A prompt.

    A's transcript and RMS stay authoritative, exactly as the lab algorithm.
    """
    if float(alpha) not in ALLOWED_ALPHA:
        raise ValueError("fusion_alpha_not_approved")
    import torch
    from omnivoice.models.omnivoice import VoiceClonePrompt
    ids = prompt_a.ref_audio_tokens.clone()
    replacement = prompt_b.ref_audio_tokens.to(ids.device)
    indices = torch.linspace(0, replacement.shape[-1] - 1, ids.shape[-1],
                             device=ids.device).round().long()
    aligned = replacement.index_select(-1, indices)
    cutoff = round(alpha * ids.shape[0])
    ids[cutoff:] = aligned[cutoff:]
    return VoiceClonePrompt(ids, prompt_a.ref_text, prompt_a.ref_rms)


def fingerprint(ref_a: Path, ref_b: Path, alpha: float) -> str:
    values = [str(alpha)]
    for ref in (ref_a, ref_b):
        values.append(hashlib.sha256(ref.read_bytes()).hexdigest())
    return hashlib.sha256("|".join(values).encode()).hexdigest()[:24]
