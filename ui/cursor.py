"""
cursor.py
인게임 커스텀 조준선(Tri-Arc 탄창 일체형 크로스헤어) UI 모듈.
탄창 수(max_ammo)만큼 분할된 원호 링 자체가 커서가 되어,
장전된 탄창은 밝은 청록-백색으로, 소모된 탄창은 어두운 슬레이트 톤으로 표시됩니다.
"""

import math
from typing import Any
import pico2d
from sdl2 import SDL_MOUSEMOTION, SDL_MOUSEBUTTONDOWN, SDL_MOUSEBUTTONUP
import config


class Cursor:
    def __init__(self, x: float = 960.0, y: float = 540.0, player: Any = None) -> None:
        self.x: float = x
        self.y: float = y
        self.player: Any = player
        self.radius: float = 16.0
        self.is_hovering_target: bool = False

    def handle_event(self, event: Any) -> None:
        """마우스 이동 이벤트 수신 시 좌표를 캔버스 데카르트 좌표계로 갱신"""
        if event.type in (SDL_MOUSEMOTION, SDL_MOUSEBUTTONDOWN, SDL_MOUSEBUTTONUP):
            self.x = float(event.x)
            self.y = float(config.CANVAS_HEIGHT - 1 - event.y)

    def update(self, scaled_dt: float, unscaled_dt: float) -> None:
        """커서 상태 업데이트"""
        pass

    def _draw_arc(
        self,
        cx: float,
        cy: float,
        radius: float,
        start_deg: float,
        end_deg: float,
        r: int,
        g: int,
        b: int,
        steps: int = 10,
    ) -> None:
        """지정 각도 구간의 부드러운 원호 선분을 렌더링합니다."""
        prev_x = cx + math.cos(math.radians(start_deg)) * radius
        prev_y = cy + math.sin(math.radians(start_deg)) * radius
        for step in range(1, steps + 1):
            deg = start_deg + (end_deg - start_deg) * (step / steps)
            nx = cx + math.cos(math.radians(deg)) * radius
            ny = cy + math.sin(math.radians(deg)) * radius
            pico2d.draw_line(int(round(prev_x)), int(round(prev_y)), int(round(nx)), int(round(ny)), r=r, g=g, b=b)
            prev_x, prev_y = nx, ny

    def draw(self) -> None:
        """탄창 수 일체형 3분할 원호(Tri-Arc) 커서 렌더링"""
        ix, iy = int(self.x), int(self.y)

        max_ammo = max(1, int(getattr(self.player, 'max_ammo', config.PLAYER_MAX_AMMO)))
        current_ammo = max(0, min(max_ammo, int(getattr(self.player, 'current_ammo', max_ammo))))

        # 1. 정밀 조준 중심 점 (0발일 때도 항상 선명하게 유지)
        pico2d.draw_rectangle(ix - 2, iy - 2, ix + 2, iy + 2, r=14, g=14, b=22, filled=True)
        dot_color = (235, 255, 255) if current_ammo > 0 else (155, 175, 195)
        pico2d.draw_rectangle(ix - 1, iy - 1, ix + 1, iy + 1, r=dot_color[0], g=dot_color[1], b=dot_color[2], filled=True)

        # 2. 탄창 수(기본 3발)만큼 등분된 원호 링 자체가 커서 역할 수행
        # 상단 중앙(90°)을 첫 번째 아크 중심으로 대칭 배치
        slice_deg = 360.0 / max_ammo
        gap_deg = 22.0
        half_span = (slice_deg - gap_deg) * 0.5

        for i in range(max_ammo):
            center_deg = 90.0 - i * slice_deg
            s_deg = center_deg - half_span
            e_deg = center_deg + half_span
            loaded = (i < current_ammo)

            # 어두운 외곽선으로 배경 대비 확보
            self._draw_arc(self.x, self.y, self.radius + 2.0, s_deg, e_deg, 14, 14, 22)
            self._draw_arc(self.x, self.y, self.radius - 2.0, s_deg, e_deg, 14, 14, 22)

            if loaded:
                # 장전된 탄창: 발광 청록 + 순백 코어
                self._draw_arc(self.x, self.y, self.radius + 1.0, s_deg, e_deg, 0, 235, 255)
                self._draw_arc(self.x, self.y, self.radius - 1.0, s_deg, e_deg, 0, 235, 255)
                self._draw_arc(self.x, self.y, self.radius, s_deg, e_deg, 230, 255, 255)
            else:
                # 소모된 탄창: 어둡지만 윤곽은 또렷한 슬레이트 톤
                self._draw_arc(self.x, self.y, self.radius + 1.0, s_deg, e_deg, 46, 58, 74)
                self._draw_arc(self.x, self.y, self.radius, s_deg, e_deg, 78, 96, 118)
                self._draw_arc(self.x, self.y, self.radius - 1.0, s_deg, e_deg, 46, 58, 74)
