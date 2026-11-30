"""
image_manager.py
게임 내 스프라이트 및 배경 이미지 리소스 중앙 관리 모듈.
pico2d 렌더러 미초기화 상태(헤드리스 단위 테스트 등)에서도 예외 없이 안전하게 None을 반환하여
기존 도형 폴백(Fallback) 렌더링이 동작하도록 보장합니다.
"""

import os
from typing import Any
import pico2d

_IMAGES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'images')

_image_cache: dict[str, Any] = {}
_initialized: bool = False


def init() -> None:
    """assets/images 폴더의 모든 PNG 이미지를 메모리에 로드합니다."""
    global _initialized
    _image_cache.clear()

    if not os.path.isdir(_IMAGES_DIR):
        _initialized = False
        return

    for filename in os.listdir(_IMAGES_DIR):
        if not filename.lower().endswith(('.png', '.jpg')):
            continue
        key = os.path.splitext(filename)[0]
        path = os.path.join(_IMAGES_DIR, filename)
        try:
            _image_cache[key] = pico2d.load_image(path)
        except Exception:
            # open_canvas() 이전(헤드리스 테스트)이면 조용히 중단
            _initialized = False
            return

    _initialized = True


def get_image(name: str) -> Any:
    """등록된 이미지를 반환합니다. 미로드이거나 파일이 없으면 None을 반환합니다."""
    return _image_cache.get(name)


def clear() -> None:
    """캐시된 이미지 리소스를 정리합니다."""
    global _initialized
    _image_cache.clear()
    _initialized = False
