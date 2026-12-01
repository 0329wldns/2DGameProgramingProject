"""
title_scene.py
MARK STRIKE 타이틀 화면 씬.
게임 로고, 조작법 요약, 시작(SPACE / ENTER / 좌클릭) 및 종료(ESC) 입력을 처리합니다.
"""

import math
import os
from typing import Any
import pico2d
from sdl2 import (
    SDL_QUIT,
    SDL_KEYDOWN,
    SDL_MOUSEBUTTONDOWN,
    SDL_BUTTON_LEFT,
    SDLK_ESCAPE,
    SDLK_F11,
    SDLK_RETURN,
    SDLK_SPACE,
)
import config
import game_framework
import image_manager
from scenes import play_scene

_elapsed: float = 0.0
_font_title: Any = None
_font_sub: Any = None
_font_body: Any = None
_font_prompt: Any = None
_fonts_loaded: bool = False


def _ensure_fonts() -> None:
    """타이틀 화면 폰트를 지연 로드합니다."""
    global _font_title, _font_sub, _font_body, _font_prompt, _fonts_loaded
    if _fonts_loaded:
        return
    _fonts_loaded = True
    font_path = 'C:/Windows/Fonts/malgunbd.ttf'
    if not os.path.isfile(font_path):
        return
    try:
        _font_title = pico2d.load_font(font_path, 92)
        _font_sub = pico2d.load_font(font_path, 28)
        _font_body = pico2d.load_font(font_path, 22)
        _font_prompt = pico2d.load_font(font_path, 30)
    except Exception:
        _font_title = _font_sub = _font_body = _font_prompt = None


def init() -> None:
    """타이틀 씬 초기화"""
    global _elapsed
    _elapsed = 0.0
    image_manager.init()
    _ensure_fonts()
    pico2d.show_cursor()


def finish() -> None:
    """타이틀 씬 종료 정리"""
    pass


def pause() -> None:
    pass


def resume() -> None:
    pass


def _start_game() -> None:
    """1스테이지부터 전투 씬으로 진입합니다."""
    play_scene.current_stage_index = 0
    game_framework.change_scene(play_scene)


def handle_events() -> None:
    """타이틀 입력 처리 (SPACE/ENTER/좌클릭 시작, F11 전체화면, ESC 종료)"""
    events = pico2d.get_events()
    for event in events:
        if event.type == SDL_QUIT:
            game_framework.quit()
            return
        if event.type == SDL_KEYDOWN:
            if event.key == SDLK_ESCAPE:
                game_framework.quit()
                return
            if event.key == SDLK_F11:
                game_framework.toggle_fullscreen()
                continue
            if event.key in (SDLK_SPACE, SDLK_RETURN):
                _start_game()
                return
        elif event.type == SDL_MOUSEBUTTONDOWN and event.button == SDL_BUTTON_LEFT:
            _start_game()
            return


def update(scaled_dt: float, unscaled_dt: float) -> None:
    """타이틀 애니메이션 타이머 갱신"""
    global _elapsed
    _elapsed += unscaled_dt


def draw() -> None:
    """타이틀 화면 렌더링"""
    cx = config.CANVAS_WIDTH // 2
    cy = config.CANVAS_HEIGHT // 2

    # 1. 신사 석조 배경 + 상하 시네마틱 프레임
    bg = image_manager.get_image('bg_floor')
    if bg is not None:
        bg.draw(cx, cy, config.CANVAS_WIDTH, config.CANVAS_HEIGHT)

    pico2d.draw_rectangle(0, 0, config.CANVAS_WIDTH, 130, r=10, g=12, b=20, filled=True)
    pico2d.draw_rectangle(0, config.CANVAS_HEIGHT - 130, config.CANVAS_WIDTH, config.CANVAS_HEIGHT, r=10, g=12, b=20, filled=True)
    pico2d.draw_line(0, 130, config.CANVAS_WIDTH, 130, r=0, g=220, b=245)
    pico2d.draw_line(0, config.CANVAS_HEIGHT - 130, config.CANVAS_WIDTH, config.CANVAS_HEIGHT - 130, r=0, g=220, b=245)

    # 2. 중앙 타이틀 패널 & 영혼 쿠나이 장식
    pico2d.draw_rectangle(cx - 460, cy + 50, cx + 460, cy + 280, r=12, g=16, b=26, filled=True)
    pico2d.draw_rectangle(cx - 460, cy + 50, cx + 460, cy + 280, r=0, g=235, b=255, filled=False)

    kunai = image_manager.get_image('kunai')
    if kunai is not None:
        bob = math.sin(_elapsed * 3.0) * 6.0
        kunai.composite_draw(0.0, '', cx - 375, int(cy + 195 + bob), kunai.w * 2, kunai.h * 2)
        kunai.composite_draw(0.0, 'h', cx + 375, int(cy + 195 - bob), kunai.w * 2, kunai.h * 2)

    if _font_title is not None:
        _font_title.draw(cx - 285, cy + 195, 'MARK STRIKE', (225, 250, 255))
    if _font_sub is not None:
        _font_sub.draw(cx - 210, cy + 105, '영혼 쿠나이 도탄 & 일섬 액션', (0, 235, 255))

    # 3. 조작법 안내 카드
    pico2d.draw_rectangle(cx - 460, cy - 170, cx + 460, cy + 10, r=14, g=18, b=28, filled=True)
    pico2d.draw_rectangle(cx - 460, cy - 170, cx + 460, cy + 10, r=60, g=130, b=160, filled=False)
    if _font_body is not None:
        _font_body.draw(cx - 400, cy - 35, 'WASD : 이동    |    SPACE : 구르기 (무적 없음)    |    1피격 즉사', (230, 240, 248))
        _font_body.draw(cx - 400, cy - 80, '좌클릭 : 영혼 쿠나이 투척 (최대 3회 벽·기둥 도탄, 배후 적중 시 처형 표식)', (205, 235, 245))
        _font_body.draw(cx - 400, cy - 125, '우클릭 : 표식 적 일섬 돌진  ->  처치 시 불릿타임 & 연쇄 돌진   |   F1 : 리셋', (140, 245, 255))

    # 4. 시작 안내 문구 (맥동 효과)
    pulse = 0.55 + 0.45 * math.sin(_elapsed * 4.0)
    pr = int(120 + 135 * pulse)
    pg = int(220 + 35 * pulse)
    pb = 255
    if _font_prompt is not None:
        _font_prompt.draw(cx - 235, cy - 260, 'SPACE / ENTER / 클릭하여 시작', (pr, pg, pb))
    if _font_body is not None:
        _font_body.draw(cx - 145, 65, 'F11 : 전체화면   |   ESC : 종료', (175, 190, 205))

    pico2d.update_canvas()
