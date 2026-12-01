"""
obstacle.py
아레나 내부 장애물(기둥/벽) 엔티티 모듈.
AABB 충돌 판정 및 수리검 반사 물리, 플레이어 이동 차단(밀어내기)을 담당합니다.
"""

import math
from typing import Any
import pico2d
import image_manager
import sound_manager
from entities.shuriken import STATE_FLYING, STATE_RETURNING


class Obstacle:
    def __init__(self, x: float, y: float, width: float, height: float, kind: str = 'pillar') -> None:
        """
        x, y: 장애물 중심 좌표
        width, height: 장애물 너비와 높이
        kind: 'pillar'(독립 석조 기둥) 또는 'wall'(연속 구획 석조 벽체)
        """
        self.x: float = x
        self.y: float = y
        self.width: float = width
        self.height: float = height
        self.kind: str = kind

        self.half_w: float = width / 2.0
        self.half_h: float = height / 2.0

    @property
    def left(self) -> float:
        return self.x - self.half_w

    @property
    def right(self) -> float:
        return self.x + self.half_w

    @property
    def bottom(self) -> float:
        return self.y - self.half_h

    @property
    def top(self) -> float:
        return self.y + self.half_h

    def resolve_entity_collision(self, entity: Any) -> None:
        """
        엔티티(플레이어/적)와 기둥 간 AABB-원형 충돌 감지 및 밀어내기 (Sliding)
        """
        closest_x = max(self.left, min(entity.x, self.right))
        closest_y = max(self.bottom, min(entity.y, self.top))

        diff_x = entity.x - closest_x
        diff_y = entity.y - closest_y
        dist = math.hypot(diff_x, diff_y)

        if dist < entity.radius:
            if dist > 0.0:
                overlap = entity.radius - dist
                entity.x += (diff_x / dist) * overlap
                entity.y += (diff_y / dist) * overlap
            else:
                overlap_left = entity.x - self.left + entity.radius
                overlap_right = self.right - entity.x + entity.radius
                overlap_bottom = entity.y - self.bottom + entity.radius
                overlap_top = self.top - entity.y + entity.radius
                min_overlap = min(overlap_left, overlap_right, overlap_bottom, overlap_top)
                if min_overlap == overlap_left:
                    entity.x = self.left - entity.radius
                elif min_overlap == overlap_right:
                    entity.x = self.right + entity.radius
                elif min_overlap == overlap_bottom:
                    entity.y = self.bottom - entity.radius
                else:
                    entity.y = self.top + entity.radius

    def resolve_player_collision(self, player: Any) -> None:
        """기존 호환성 유지를 위한 별칭 메서드"""
        self.resolve_entity_collision(player)

    def resolve_shuriken_collision(self, shuriken: Any) -> bool:
        """
        # TODO(Copilot): 수리검과 기둥 간 AABB 충돌 감지 및 법선 벡터 반사 구현
        # PRD 3.1절 명세:
        # 공식: V_reflect = V_in - 2 * (V_in · n) * n
        #
        # 세부 구현 가이드:
        # 1. 수리검이 STATE_FLYING 상태가 아니면 충돌 검사 무시 (False 반환)
        # 2. 기둥 AABB와 수리검 중심(shuriken.x, shuriken.y, shuriken.radius) 간의 접촉 검사
        # 3. 충돌 면 판정 (4개 면 중 침범 깊이가 가장 얕은 면의 법선 벡터 n 결정):
        #    - 좌측면: n = (-1.0, 0.0) -> 수리검을 self.left - radius 로 위치 보정
        #    - 우측면: n = (1.0, 0.0)  -> 수리검을 self.right + radius 로 위치 보정
        #    - 하단면: n = (0.0, -1.0) -> 수리검을 self.bottom - radius 로 위치 보정
        #    - 상단면: n = (0.0, 1.0)  -> 수리검을 self.top + radius 로 위치 보정
        # 4. 반사 벡터 공식 적용:
        #    dot = shuriken.dir_x * nx + shuriken.dir_y * ny
        #    shuriken.dir_x -= 2 * dot * nx
        #    shuriken.dir_y -= 2 * dot * ny
        #    (정규화 확인)
        # 5. shuriken.bounce_count += 1 증가
        #    - 만약 shuriken.bounce_count >= shuriken.max_bounce 이면:
        #        shuriken.state = STATE_RETURNING 전이
        # 6. 충돌 성공 시 True 반환
        """
        if shuriken.state != STATE_FLYING:
            return False

        closest_x = max(self.left, min(shuriken.x, self.right))
        closest_y = max(self.bottom, min(shuriken.y, self.top))
        distance_x = shuriken.x - closest_x
        distance_y = shuriken.y - closest_y

        if math.hypot(distance_x, distance_y) > shuriken.radius:
            return False

        penetrations = (
            (shuriken.x + shuriken.radius - self.left, (-1.0, 0.0)),
            (self.right - shuriken.x + shuriken.radius, (1.0, 0.0)),
            (shuriken.y + shuriken.radius - self.bottom, (0.0, -1.0)),
            (self.top - shuriken.y + shuriken.radius, (0.0, 1.0)),
        )
        _, (nx, ny) = min(penetrations, key=lambda item: item[0])

        if nx < 0.0:
            shuriken.x = self.left - shuriken.radius
        elif nx > 0.0:
            shuriken.x = self.right + shuriken.radius
        elif ny < 0.0:
            shuriken.y = self.bottom - shuriken.radius
        else:
            shuriken.y = self.top + shuriken.radius

        dot = shuriken.dir_x * nx + shuriken.dir_y * ny
        shuriken.dir_x -= 2 * dot * nx
        shuriken.dir_y -= 2 * dot * ny

        shuriken.bounce_count += 1
        if shuriken.bounce_count >= shuriken.max_bounce:
            shuriken.return_to_magazine()
        else:
            sound_manager.play_sfx('sfx_ricochet')

        return True

    def _draw_wall(self) -> None:
        """3/4 탑다운 세피리아풍 연속 석조 벽체 렌더링 (임의 길이·두께 무왜곡 지원)"""
        l = int(self.left)
        b = int(self.bottom)
        r = int(self.right)
        t = int(self.top)
        w = r - l
        h = t - b

        # 1. 하단 접지 그림자
        pico2d.draw_rectangle(l + 2, b - 10, r + 4, b + 2, r=10, g=12, b=18, filled=True)

        # 2. 어두운 #0E0E16 외곽선 바탕
        pico2d.draw_rectangle(l, b, r, t, r=14, g=14, b=22, filled=True)

        # 3. 앞면 입체 석조 면 (하단 14px) & 상단 평면 캡
        front_h = min(16, max(8, h // 3))
        cap_b = b + 2 + front_h
        if cap_b < t - 2:
            pico2d.draw_rectangle(l + 2, b + 2, r - 2, cap_b, r=40, g=46, b=60, filled=True)
            pico2d.draw_rectangle(l + 2, cap_b, r - 2, t - 2, r=68, g=76, b=94, filled=True)
            # 상단 베벨 하이라이트
            pico2d.draw_line(l + 3, t - 3, r - 3, t - 3, r=102, g=114, b=136)
            pico2d.draw_line(l + 3, cap_b, r - 3, cap_b, r=28, g=32, b=44)
        else:
            pico2d.draw_rectangle(l + 2, b + 2, r - 2, t - 2, r=62, g=70, b=88, filled=True)

        # 4. 석재 블록 줄눈(Mortar seams)
        if w >= h:
            for sx in range(l + 64, r - 16, 64):
                pico2d.draw_line(sx, b + 3, sx, t - 3, r=32, g=36, b=48)
        else:
            for sy in range(b + 64, t - 16, 64):
                pico2d.draw_line(l + 3, sy, r - 3, sy, r=32, g=36, b=48)

    def _draw_door(self) -> None:
        """잠긴 신사 출입문 렌더링 (철제 프레임 + 목재 문짝 + 중앙 봉인)"""
        l = int(self.left)
        b = int(self.bottom)
        r = int(self.right)
        t = int(self.top)
        cx = (l + r) // 2
        cy = (b + t) // 2

        # 외곽선 및 어두운 철제 문틀
        pico2d.draw_rectangle(l, b, r, t, r=14, g=14, b=22, filled=True)
        pico2d.draw_rectangle(l + 3, b + 3, r - 3, t - 3, r=78, g=50, b=42, filled=True)
        pico2d.draw_rectangle(l + 5, b + 5, r - 5, t - 5, r=56, g=34, b=30, filled=True)

        # 문짝 중앙 분할선 및 살대
        if (r - l) >= (t - b):
            pico2d.draw_line(cx, b + 3, cx, t - 3, r=24, g=18, b=22)
            for sx in range(l + 28, r - 18, 28):
                pico2d.draw_line(sx, b + 4, sx, t - 4, r=40, g=24, b=24)
        else:
            pico2d.draw_line(l + 3, cy, r - 3, cy, r=24, g=18, b=22)
            for sy in range(b + 28, t - 18, 28):
                pico2d.draw_line(l + 4, sy, r - 4, sy, r=40, g=24, b=24)

        # 중앙 붉은 잠금 인장
        pico2d.draw_rectangle(cx - 6, cy - 6, cx + 6, cy + 6, r=210, g=55, b=75, filled=True)
        pico2d.draw_rectangle(cx - 6, cy - 6, cx + 6, cy + 6, r=255, g=140, b=150, filled=False)

    def draw(self) -> None:
        """장애물 렌더링 (wall: 연속 석조 벽체 / door: 잠긴 출입문 / pillar: 석조 기둥)"""
        if self.kind == 'wall':
            self._draw_wall()
            return
        if self.kind == 'door':
            self._draw_door()
            return

        pillar_key = 'obstacle_pillar_v' if self.height > self.width else 'obstacle_pillar_h'
        pillar_img = image_manager.get_image(pillar_key) or image_manager.get_image('obstacle_pillar')
        if pillar_img is not None:
            shadow_img = image_manager.get_image('shadow')
            if shadow_img is not None:
                shadow_img.draw(int(self.x), int(self.bottom - 2), int(self.width + 26), 28)
            pillar_img.draw(int(self.x), int(self.y), int(self.width), int(self.height))
            return

        l = int(self.left)
        b = int(self.bottom)
        r = int(self.right)
        t = int(self.top)
        pico2d.draw_rectangle(l, b, r, t)
