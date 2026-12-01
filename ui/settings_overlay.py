"""
settings_overlay.py
타이틀 화면과 일시정지 메뉴에서 공용으로 사용하는 효과음 설정 오버레이 UI 모듈.
마우스 클릭/드래그 슬라이더, +/- 버튼, 키보드(←/→, A/D, M 음소거, ESC/SPACE 닫기)를 지원합니다.
"""

from typing import Any
import pico2d
from sdl2 import (
    SDL_KEYDOWN,
    SDL_MOUSEMOTION,
    SDL_MOUSEBUTTONDOWN,
    SDL_MOUSEBUTTONUP,
    SDL_BUTTON_LEFT,
    SDLK_ESCAPE,
    SDLK_RETURN,
    SDLK_SPACE,
    SDLK_LEFT,
    SDLK_RIGHT,
    SDLK_a,
    SDLK_d,
    SDLK_m,
)
import config
import image_manager
import sound_manager

_dragging_slider: bool = False
_pre_mute_vol: float = 1.0


def _rects() -> dict[str, tuple[int, int, int, int]]:
    cx = config.CANVAS_WIDTH // 2
    cy = config.CANVAS_HEIGHT // 2
    return {
        'panel': (cx - 340, cy - 170, cx + 340, cy + 170),
        'minus': (cx - 210, cy - 26, cx - 158, cy + 26),
        'bar':   (cx - 140, cy - 16, cx + 140, cy + 16),
        'plus':  (cx + 158, cy - 26, cx + 210, cy + 26),
        'mute':  (cx - 210, cy - 120, cx - 50, cy - 72),
        'close': (cx + 50, cy - 120, cx + 210, cy - 72),
    }


def _in_rect(mx: float, my: float, rect: tuple[int, int, int, int]) -> bool:
    return rect[0] <= mx <= rect[2] and rect[1] <= my <= rect[3]


def _apply_step(delta: float) -> None:
    new_vol = round(max(0.0, min(1.0, sound_manager.get_sfx_volume() + delta)), 2)
    sound_manager.set_sfx_volume(new_vol)
    if new_vol > 0.0:
        sound_manager.play_sfx('sfx_ui_click')


def _apply_slider_x(mx: float) -> None:
    l, _, r, _ = _rects()['bar']
    ratio = max(0.0, min(1.0, (mx - l) / max(1, r - l)))
    sound_manager.set_sfx_volume(round(ratio * 20.0) / 20.0)


def reset_state() -> None:
    global _dragging_slider
    _dragging_slider = False


def handle_event(event: Any) -> bool:
    """
    설정 오버레이가 열린 상태에서 이벤트를 처리합니다.
    설정을 닫아야 하면 False를 반환하고, 계속 열어두면 True를 반환합니다.
    """
    global _dragging_slider, _pre_mute_vol
    rects = _rects()

    if event.type == SDL_KEYDOWN:
        if event.key in (SDLK_ESCAPE, SDLK_RETURN, SDLK_SPACE):
            _dragging_slider = False
            return False
        if event.key in (SDLK_LEFT, SDLK_a):
            _apply_step(-0.1)
        elif event.key in (SDLK_RIGHT, SDLK_d):
            _apply_step(0.1)
        elif event.key == SDLK_m:
            cur = sound_manager.get_sfx_volume()
            if cur > 0.0:
                _pre_mute_vol = cur
                sound_manager.set_sfx_volume(0.0)
            else:
                sound_manager.set_sfx_volume(_pre_mute_vol if _pre_mute_vol > 0.0 else 1.0)
                sound_manager.play_sfx('sfx_ui_click')
        return True

    if event.type == SDL_MOUSEBUTTONUP and event.button == SDL_BUTTON_LEFT:
        if _dragging_slider:
            _dragging_slider = False
            if sound_manager.get_sfx_volume() > 0.0:
                sound_manager.play_sfx('sfx_ui_click')
        return True

    if event.type == SDL_MOUSEMOTION and _dragging_slider:
        mx = float(event.x)
        _apply_slider_x(mx)
        return True

    if event.type == SDL_MOUSEBUTTONDOWN and event.button == SDL_BUTTON_LEFT:
        mx = float(event.x)
        my = float(config.CANVAS_HEIGHT - 1 - event.y)
        if _in_rect(mx, my, rects['minus']):
            _apply_step(-0.1)
        elif _in_rect(mx, my, rects['plus']):
            _apply_step(0.1)
        elif _in_rect(mx, my, rects['bar']):
            _dragging_slider = True
            _apply_slider_x(mx)
        elif _in_rect(mx, my, rects['mute']):
            cur = sound_manager.get_sfx_volume()
            if cur > 0.0:
                _pre_mute_vol = cur
                sound_manager.set_sfx_volume(0.0)
            else:
                sound_manager.set_sfx_volume(_pre_mute_vol if _pre_mute_vol > 0.0 else 1.0)
                sound_manager.play_sfx('sfx_ui_click')
        elif _in_rect(mx, my, rects['close']) or not _in_rect(mx, my, rects['panel']):
            _dragging_slider = False
            return False
    return True


def draw(font_title: Any, font_body: Any, font_small: Any) -> None:
    """효과음 설정 모달 렌더링"""
    cx = config.CANVAS_WIDTH // 2
    cy = config.CANVAS_HEIGHT // 2
    rects = _rects()

    bar_img = image_manager.get_image('cinema_bar')
    if bar_img is not None:
        bar_img.opacify(0.72)
        bar_img.draw(cx, cy, config.CANVAS_WIDTH, config.CANVAS_HEIGHT)
        bar_img.opacify(1.0)

    pl, pb, pr, pt = rects['panel']
    pico2d.draw_rectangle(pl, pb, pr, pt, r=12, g=16, b=26, filled=True)
    pico2d.draw_rectangle(pl, pb, pr, pt, r=0, g=235, b=255, filled=False)

    if font_title is not None:
        font_title.draw(cx - 48, cy + 122, '설정', (140, 248, 255))

    vol = sound_manager.get_sfx_volume()
    pct = int(round(vol * 100))
    if font_body is not None:
        font_body.draw(cx - 125, cy + 56, f'효과음 음량 :  {pct}%', (225, 248, 255))

    # - / + 버튼
    for key, sym in (('minus', '－'), ('plus', '＋')):
        l, b, r, t = rects[key]
        pico2d.draw_rectangle(l, b, r, t, r=20, g=30, b=46, filled=True)
        pico2d.draw_rectangle(l, b, r, t, r=0, g=220, b=245, filled=False)
        if font_body is not None:
            font_body.draw((l + r) // 2 - 10, (b + t) // 2, sym, (220, 252, 255))

    # 슬라이더 바 + 채움 + 노브
    bl, bb, br, bt = rects['bar']
    pico2d.draw_rectangle(bl, bb, br, bt, r=20, g=26, b=38, filled=True)
    fill_r = int(bl + (br - bl) * vol)
    if fill_r > bl + 2:
        pico2d.draw_rectangle(bl + 2, bb + 2, fill_r, bt - 2, r=0, g=215, b=245, filled=True)
    pico2d.draw_rectangle(bl, bb, br, bt, r=70, g=130, b=155, filled=False)
    knob_x = max(bl + 6, min(br - 6, fill_r))
    pico2d.draw_rectangle(knob_x - 6, bb - 5, knob_x + 6, bt + 5, r=230, g=255, b=255, filled=True)

    # 음소거 / 닫기 버튼
    ml, mb, mr, mt = rects['mute']
    pico2d.draw_rectangle(ml, mb, mr, mt, r=24, g=24, b=38, filled=True)
    pico2d.draw_rectangle(ml, mb, mr, mt, r=245, g=95, b=115 if vol == 0.0 else 115, filled=False)
    if font_body is not None:
        mute_lbl = '음소거 해제' if vol == 0.0 else '음소거 (M)'
        font_body.draw(ml + 24, (mb + mt) // 2, mute_lbl, (255, 165, 175) if vol == 0.0 else (210, 225, 240))

    cl, cb, cr, ct = rects['close']
    pico2d.draw_rectangle(cl, cb, cr, ct, r=18, g=38, b=56, filled=True)
    pico2d.draw_rectangle(cl, cb, cr, ct, r=0, g=235, b=255, filled=False)
    if font_body is not None:
        font_body.draw(cl + 56, (cb + ct) // 2, '닫기', (225, 255, 255))

    if font_small is not None:
        font_small.draw(cx - 175, pb + 18, '← / → : 조절   |   M : 음소거   |   ESC : 닫기', (165, 190, 205))
