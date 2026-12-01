"""
sound_manager.py
효과음(SFX) 및 배경음(BGM) 중앙 관리 모듈.
pico2d 오디오 장치 미초기화 상태(헤드리스 단위 테스트 등)에서도 예외 없이 안전하게 동작합니다.
"""

import os
from typing import Any
import pico2d

_SOUNDS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'sounds')

# 효과음별 기본 볼륨 (0 ~ 128)
_DEFAULT_VOLUMES: dict[str, int] = {
    'sfx_throw': 72,
    'sfx_ricochet': 82,
    'sfx_return': 68,
    'sfx_dash': 90,
    'sfx_execute': 105,
    'sfx_hit': 78,
    'sfx_bullet_enter': 96,
    'sfx_bullet_tick': 48,
    'sfx_roll': 64,
    'sfx_sniper_fire': 95,
    'sfx_player_hit': 100,
    'sfx_door_open': 92,
    'sfx_ui_click': 66,
}

_sfx_cache: dict[str, Any] = {}
_initialized: bool = False
_load_attempted: bool = False
_master_sfx_volume: float = 1.0


def get_sfx_volume() -> float:
    """현재 마스터 효과음 볼륨 배율(0.0 ~ 1.0)을 반환합니다."""
    return _master_sfx_volume


def set_sfx_volume(volume: float) -> None:
    """마스터 효과음 볼륨 배율(0.0 ~ 1.0)을 설정합니다."""
    global _master_sfx_volume
    _master_sfx_volume = max(0.0, min(1.0, float(volume)))


def init() -> None:
    """assets/sounds 폴더의 모든 WAV 효과음을 메모리에 로드합니다."""
    global _initialized, _load_attempted
    _sfx_cache.clear()
    _load_attempted = True

    if not os.path.isdir(_SOUNDS_DIR):
        _initialized = False
        return

    for filename in os.listdir(_SOUNDS_DIR):
        if not filename.lower().endswith('.wav'):
            continue
        key = os.path.splitext(filename)[0]
        path = os.path.join(_SOUNDS_DIR, filename)
        try:
            wav = pico2d.load_wav(path)
            wav.set_volume(_DEFAULT_VOLUMES.get(key, 80))
            _sfx_cache[key] = wav
        except Exception:
            # 오디오 장치가 없거나 open_canvas() 전(헤드리스 테스트)이면 조용히 중단
            _initialized = False
            return

    _initialized = True


def play_sfx(name: str, volume: int | None = None) -> None:
    """등록된 효과음을 재생합니다. 미로드 상태면 1회 자동 로드를 시도하고 안전하게 무시합니다."""
    if not _initialized:
        if not _load_attempted:
            init()
        if not _initialized:
            return

    wav = _sfx_cache.get(name)
    if wav is None:
        return

    base_vol = _DEFAULT_VOLUMES.get(name, 80) if volume is None else max(0, min(128, int(volume)))
    final_vol = max(0, min(128, int(round(base_vol * _master_sfx_volume))))
    wav.set_volume(final_vol)
    if final_vol > 0:
        wav.play()


def clear() -> None:
    """캐시된 사운드 리소스를 정리합니다."""
    global _initialized, _load_attempted
    _sfx_cache.clear()
    _initialized = False
    _load_attempted = False
