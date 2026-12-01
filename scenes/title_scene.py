"""
title_scene.py
MARK STRIKE 상용 스타일 타이틀 화면 씬.
애니메이션 캐릭터 쇼케이스, 영혼 불씨 파티클, 인터랙티브 메뉴(게임 시작/조작법/종료),
키캡 조작법 모달 및 페이드 전환을 제공합니다.
"""

import math
import os
from typing import Any
import pico2d
from sdl2 import (
    SDL_QUIT,
    SDL_KEYDOWN,
    SDL_MOUSEMOTION,
    SDL_MOUSEBUTTONDOWN,
    SDL_BUTTON_LEFT,
    SDLK_ESCAPE,
    SDLK_F11,
    SDLK_RETURN,
    SDLK_SPACE,
    SDLK_UP,
    SDLK_DOWN,
    SDLK_w,
    SDLK_s,
)
import config
import game_framework
import image_manager
import sound_manager
from ui import settings_overlay
from scenes import play_scene

_MENU_ITEMS: list[str] = ['게임 시작', '조작법', '설정', '종료']

_elapsed: float = 0.0
_selected_idx: int = 0
_show_controls: bool = False
_show_settings: bool = False
_fade_in_timer: float = 0.35
_starting_timer: float = -1.0
_mouse_x: float = 960.0
_mouse_y: float = 540.0

_font_title: Any = None
_font_sub: Any = None
_font_menu: Any = None
_font_body: Any = None
_font_small: Any = None
_fonts_loaded: bool = False


def _ensure_fonts() -> None:
    """타이틀 화면 폰트를 지연 로드합니다."""
    global _font_title, _font_sub, _font_menu, _font_body, _font_small, _fonts_loaded
    if _fonts_loaded:
        return
    _fonts_loaded = True
    font_path = 'C:/Windows/Fonts/malgunbd.ttf'
    if not os.path.isfile(font_path):
        return
    try:
        _font_title = pico2d.load_font(font_path, 96)
        _font_sub = pico2d.load_font(font_path, 26)
        _font_menu = pico2d.load_font(font_path, 28)
        _font_body = pico2d.load_font(font_path, 22)
        _font_small = pico2d.load_font(font_path, 18)
    except Exception:
        _font_title = _font_sub = _font_menu = _font_body = _font_small = None


def init() -> None:
    """타이틀 씬 초기화"""
    global _elapsed, _selected_idx, _show_controls, _show_settings, _fade_in_timer, _starting_timer
    _elapsed = 0.0
    _selected_idx = 0
    _show_controls = False
    _show_settings = False
    settings_overlay.reset_state()
    _fade_in_timer = 0.35
    _starting_timer = -1.0
    sound_manager.init()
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


def _menu_rect(idx: int) -> tuple[int, int, int, int]:
    """메뉴 버튼 인덱스별 (left, bottom, right, top) 화면 좌표를 반환합니다."""
    cx = config.CANVAS_WIDTH // 2 + 180
    top_y = config.CANVAS_HEIGHT // 2 - 15
    btn_w = 340
    btn_h = 56
    gap = 18
    cy = top_y - idx * (btn_h + gap)
    return (cx - btn_w // 2, cy - btn_h // 2, cx + btn_w // 2, cy + btn_h // 2)


def _start_game() -> None:
    """페이드 아웃 후 1스테이지로 진입합니다."""
    global _starting_timer
    if _starting_timer < 0.0:
        _starting_timer = 0.25


def _activate_selected() -> None:
    """현재 선택된 메뉴 항목을 실행합니다."""
    global _show_controls, _show_settings
    sound_manager.play_sfx('sfx_ui_click')
    if _selected_idx == 0:
        _start_game()
    elif _selected_idx == 1:
        _show_controls = True
    elif _selected_idx == 2:
        settings_overlay.reset_state()
        _show_settings = True
    elif _selected_idx == 3:
        game_framework.quit()


def handle_events() -> None:
    """타이틀 입력 처리 (키보드/마우스 메뉴 선택, 조작법·설정 모달, 전체화면, 종료)"""
    global _selected_idx, _show_controls, _show_settings, _mouse_x, _mouse_y
    events = pico2d.get_events()
    for event in events:
        if event.type == SDL_QUIT:
            game_framework.quit()
            return

        if _starting_timer >= 0.0:
            continue

        if _show_settings:
            if event.type == SDL_KEYDOWN and event.key == SDLK_F11:
                game_framework.toggle_fullscreen()
                continue
            _show_settings = settings_overlay.handle_event(event)
            continue

        if event.type == SDL_MOUSEMOTION:
            _mouse_x = float(event.x)
            _mouse_y = float(config.CANVAS_HEIGHT - 1 - event.y)
            if not _show_controls:
                for idx in range(len(_MENU_ITEMS)):
                    l, b, r, t = _menu_rect(idx)
                    if l <= _mouse_x <= r and b <= _mouse_y <= t:
                        _selected_idx = idx
                        break
            continue

        if event.type == SDL_KEYDOWN:
            if event.key == SDLK_F11:
                game_framework.toggle_fullscreen()
                continue
            if _show_controls:
                if event.key in (SDLK_ESCAPE, SDLK_SPACE, SDLK_RETURN):
                    _show_controls = False
                continue

            if event.key == SDLK_ESCAPE:
                game_framework.quit()
                return
            if event.key in (SDLK_UP, SDLK_w):
                _selected_idx = (_selected_idx - 1) % len(_MENU_ITEMS)
            elif event.key in (SDLK_DOWN, SDLK_s):
                _selected_idx = (_selected_idx + 1) % len(_MENU_ITEMS)
            elif event.key in (SDLK_SPACE, SDLK_RETURN):
                _activate_selected()
                return

        elif event.type == SDL_MOUSEBUTTONDOWN and event.button == SDL_BUTTON_LEFT:
            _mouse_x = float(event.x)
            _mouse_y = float(config.CANVAS_HEIGHT - 1 - event.y)
            if _show_controls:
                _show_controls = False
                continue
            for idx in range(len(_MENU_ITEMS)):
                l, b, r, t = _menu_rect(idx)
                if l <= _mouse_x <= r and b <= _mouse_y <= t:
                    _selected_idx = idx
                    _activate_selected()
                    return


def update(scaled_dt: float, unscaled_dt: float) -> None:
    """타이틀 애니메이션 및 페이드 전환 갱신"""
    global _elapsed, _fade_in_timer, _starting_timer
    _elapsed += unscaled_dt

    if _fade_in_timer > 0.0:
        _fade_in_timer = max(0.0, _fade_in_timer - unscaled_dt)

    if _starting_timer >= 0.0:
        _starting_timer -= unscaled_dt
        if _starting_timer <= 0.0:
            play_scene.current_stage_index = 0
            game_framework.change_scene(play_scene)


def _draw_keycap(x: int, y: int, label: str, desc: str) -> None:
    """키캡 배지 + 짧은 조작 설명 행을 렌더링합니다."""
    badge_w = max(84, len(label) * 18 + 26)
    pico2d.draw_rectangle(x, y - 18, x + badge_w, y + 18, r=20, g=30, b=46, filled=True)
    pico2d.draw_rectangle(x, y - 18, x + badge_w, y + 18, r=0, g=225, b=250, filled=False)
    if _font_small is not None:
        _font_small.draw(x + 14, y, label, (150, 248, 255))
    if _font_body is not None:
        _font_body.draw(x + badge_w + 22, y, desc, (228, 238, 246))


def _draw_controls_modal(cx: int, cy: int) -> None:
    """조작법 안내 모달 오버레이를 렌더링합니다."""
    bar = image_manager.get_image('cinema_bar')
    if bar is not None:
        bar.opacify(0.75)
        bar.draw(cx, cy, config.CANVAS_WIDTH, config.CANVAS_HEIGHT)
        bar.opacify(1.0)

    pico2d.draw_rectangle(cx - 420, cy - 230, cx + 420, cy + 230, r=12, g=16, b=26, filled=True)
    pico2d.draw_rectangle(cx - 420, cy - 230, cx + 420, cy + 230, r=0, g=235, b=255, filled=False)
    if _font_menu is not None:
        _font_menu.draw(cx - 80, cy + 175, '조작법 안내', (140, 248, 255))

    rows = [
        ('WASD', '8방향 이동 (1피격 즉사 — 기둥 엄폐 필수)'),
        ('SPACE', '구르기 회피 (무적 없음, 순간 가속)'),
        ('좌클릭', '영혼 쿠나이 투척 (최대 3회 도탄, 배후 적중 시 처형 표식)'),
        ('우클릭', '표식 적 일섬 돌진 -> 처치 시 불릿타임 & 연쇄 돌진'),
        ('F1 / F11', '현재 스테이지 즉시 재시작 / 전체화면 전환'),
    ]
    for i, (key_label, desc) in enumerate(rows):
        _draw_keycap(cx - 365, cy + 100 - i * 56, key_label, desc)

    if _font_small is not None:
        _font_small.draw(cx - 145, cy - 190, '클릭 또는 ESC / SPACE로 닫기', (175, 200, 215))


def draw() -> None:
    """타이틀 화면 렌더링"""
    cx = config.CANVAS_WIDTH // 2
    cy = config.CANVAS_HEIGHT // 2

    # 1. 배경 + 심연 비네트 + 부유 영혼 불씨 파티클
    bg = image_manager.get_image('bg_floor')
    if bg is not None:
        bg.draw(cx, cy, config.CANVAS_WIDTH, config.CANVAS_HEIGHT)

    vignette = image_manager.get_image('bullet_time_vignette')
    if vignette is not None:
        vignette.opacify(0.72)
        vignette.draw(cx, cy, config.CANVAS_WIDTH, config.CANVAS_HEIGHT)
        vignette.opacify(1.0)

    for idx in range(18):
        px = int(((idx * 271 + 140) % 1720) + 100 + math.sin(_elapsed * 1.3 + idx) * 18.0)
        py = int((140 + (idx * 137 + _elapsed * (26.0 + (idx % 4) * 9.0))) % 800 + 140)
        sz = 2 if idx % 3 == 0 else 1
        pico2d.draw_rectangle(px - sz, py - sz, px + sz, py + sz, r=90, g=240, b=255, filled=True)

    # 상하 시네마틱 바
    pico2d.draw_rectangle(0, 0, config.CANVAS_WIDTH, 96, r=10, g=12, b=20, filled=True)
    pico2d.draw_rectangle(0, config.CANVAS_HEIGHT - 96, config.CANVAS_WIDTH, config.CANVAS_HEIGHT, r=10, g=12, b=20, filled=True)
    pico2d.draw_line(0, 96, config.CANVAS_WIDTH, 96, r=0, g=220, b=245)
    pico2d.draw_line(0, config.CANVAS_HEIGHT - 96, config.CANVAS_WIDTH, config.CANVAS_HEIGHT - 96, r=0, g=220, b=245)

    # 2. 좌측 히어로 캐릭터 & 영혼 쿠나이 쇼케이스
    hero_x = cx - 340
    hero_y = cy - 10
    shadow = image_manager.get_image('shadow')
    if shadow is not None:
        shadow.draw(hero_x, hero_y - 78, 128, 36)

    idle_sheet = image_manager.get_image('player_idle_sheet')
    if idle_sheet is not None:
        frame = int(_elapsed * config.PLAYER_IDLE_ANIM_FPS) % 6
        cols = max(1, idle_sheet.w // 64)
        rows = max(1, idle_sheet.h // 64)
        col = frame % cols
        row_from_top = min(rows - 1, frame // cols)
        row_bottom = (rows - 1 - row_from_top) * 64
        idle_sheet.clip_composite_draw(col * 64, row_bottom, 64, 64, 0.0, '', hero_x, hero_y, 216, 216)

    kunai = image_manager.get_image('kunai')
    if kunai is not None:
        bob = math.sin(_elapsed * 2.8) * 9.0
        kunai.composite_draw(0.22, '', hero_x + 125, int(hero_y + 38 + bob), kunai.w * 2, kunai.h * 2)

    # 3. 우측 타이틀 로고 + 인터랙티브 메뉴 버튼
    title_cx = cx + 180
    if _font_title is not None:
        _font_title.draw(title_cx - 285, cy + 178, 'MARK STRIKE', (10, 28, 40))
        _font_title.draw(title_cx - 290, cy + 182, 'MARK STRIKE', (228, 252, 255))
    if _font_sub is not None:
        _font_sub.draw(title_cx - 190, cy + 95, '영혼 쿠나이 도탄 & 일섬 액션', (0, 235, 255))

    pulse = 0.5 + 0.5 * math.sin(_elapsed * 5.0)
    for idx, label in enumerate(_MENU_ITEMS):
        l, b, r, t = _menu_rect(idx)
        is_sel = (idx == _selected_idx)
        if is_sel:
            pico2d.draw_rectangle(l, b, r, t, r=18, g=36, b=54, filled=True)
            pico2d.draw_rectangle(l, b, r, t, r=0, g=235, b=255, filled=False)
            pico2d.draw_rectangle(l, b, l + 8, t, r=120, g=250, b=255, filled=True)
            txt_color = (225, 255, 255)
            prefix = '▶  ' if pulse > 0.25 else '▷  '
        else:
            pico2d.draw_rectangle(l, b, r, t, r=14, g=18, b=28, filled=True)
            pico2d.draw_rectangle(l, b, r, t, r=48, g=76, b=98, filled=False)
            txt_color = (165, 185, 200)
            prefix = '    '
        if _font_menu is not None:
            _font_menu.draw(l + 36, (b + t) // 2, f'{prefix}{label}', txt_color)

    if _font_small is not None:
        _font_small.draw(cx - 235, 48, 'W/S 또는 마우스 선택   |   SPACE / 클릭 : 실행   |   F11 : 전체화면', (170, 190, 205))

    if _show_controls:
        _draw_controls_modal(cx, cy)
    elif _show_settings:
        settings_overlay.draw(_font_menu, _font_body, _font_small)

    # 4. 페이드 인/아웃 오버레이
    fade_alpha = 0.0
    if _starting_timer >= 0.0:
        fade_alpha = max(0.0, min(1.0, 1.0 - _starting_timer / 0.25))
    elif _fade_in_timer > 0.0:
        fade_alpha = max(0.0, min(1.0, _fade_in_timer / 0.35))

    if fade_alpha > 0.01:
        bar = image_manager.get_image('cinema_bar')
        if bar is not None:
            bar.opacify(fade_alpha)
            bar.draw(cx, cy, config.CANVAS_WIDTH, config.CANVAS_HEIGHT)
            bar.opacify(1.0)

    pico2d.update_canvas()
