"""
Métriques de qualité (MSE, MAE, PSNR, SSIM)
Utilise numpy + Pillow quand possible pour les vraies images.
"""

import math
from typing import Optional, Tuple
import numpy as np

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


def mse_bytes(original: bytes, reconstructed: bytes) -> float:
    """MSE sur données binaires."""
    a = np.frombuffer(original, dtype=np.uint8)
    b = np.frombuffer(reconstructed, dtype=np.uint8)
    min_len = min(len(a), len(b))
    if min_len == 0:
        return 0.0
    a = a[:min_len].astype(np.float64)
    b = b[:min_len].astype(np.float64)
    return float(np.mean((a - b) ** 2))


def mae_bytes(original: bytes, reconstructed: bytes) -> float:
    """MAE sur données binaires."""
    a = np.frombuffer(original, dtype=np.uint8)
    b = np.frombuffer(reconstructed, dtype=np.uint8)
    min_len = min(len(a), len(b))
    if min_len == 0:
        return 0.0
    a = a[:min_len].astype(np.float64)
    b = b[:min_len].astype(np.float64)
    return float(np.mean(np.abs(a - b)))


def psnr_from_mse(mse_val: float, max_val: float = 255.0) -> float:
    if mse_val == 0:
        return float("inf")
    return 20 * math.log10(max_val) - 10 * math.log10(mse_val)


def _load_image_array(data: bytes) -> Optional[np.ndarray]:
    """Charge une image depuis des bytes en tableau numpy (H, W, C)."""
    if not HAS_PIL:
        return None
    try:
        from io import BytesIO
        img = Image.open(BytesIO(data)).convert("RGB")
        return np.array(img, dtype=np.float64)
    except Exception:
        return None


def ssim_image(img1: np.ndarray, img2: np.ndarray) -> float:
    """
    SSIM simplifié mais correct sur images RGB.
    Moyenne sur les canaux.
    """
    C1 = (0.01 * 255) ** 2
    C2 = (0.03 * 255) ** 2

    if img1.shape != img2.shape:
        # Redimensionner la plus petite
        min_h = min(img1.shape[0], img2.shape[0])
        min_w = min(img1.shape[1], img2.shape[1])
        img1 = img1[:min_h, :min_w]
        img2 = img2[:min_h, :min_w]

    ssim_vals = []
    for c in range(img1.shape[2]):
        x = img1[:, :, c]
        y = img2[:, :, c]
        mu_x = x.mean()
        mu_y = y.mean()
        sigma_x = x.var()
        sigma_y = y.var()
        sigma_xy = ((x - mu_x) * (y - mu_y)).mean()

        num = (2 * mu_x * mu_y + C1) * (2 * sigma_xy + C2)
        den = (mu_x**2 + mu_y**2 + C1) * (sigma_x + sigma_y + C2)
        ssim_vals.append(num / den if den != 0 else 1.0)

    return float(np.mean(ssim_vals))


def compute_all_metrics(
    original: bytes,
    reconstructed: bytes,
    is_image: bool = False
) -> dict:
    """
    Calcule MSE, MAE, PSNR, et SSIM (si image).
    Pour les images, essaie d'utiliser les vrais pixels via Pillow.
    """
    result = {
        "mse": mse_bytes(original, reconstructed),
        "mae": mae_bytes(original, reconstructed),
    }
    result["psnr"] = psnr_from_mse(result["mse"])

    if is_image and HAS_PIL:
        arr1 = _load_image_array(original)
        arr2 = _load_image_array(reconstructed)
        if arr1 is not None and arr2 is not None:
            # Métriques sur les vrais pixels
            diff = arr1 - arr2
            result["mse"] = float(np.mean(diff ** 2))
            result["mae"] = float(np.mean(np.abs(diff)))
            result["psnr"] = psnr_from_mse(result["mse"])
            result["ssim"] = ssim_image(arr1, arr2)
            result["pixel_based"] = True
        else:
            result["ssim"] = None
            result["pixel_based"] = False
    else:
        result["ssim"] = None
        result["pixel_based"] = False

    return result
