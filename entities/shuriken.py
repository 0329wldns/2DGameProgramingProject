"""
shuriken.py
혼령 수리검(Soul Shuriken) 투사체 엔티티 및 FSM 모듈.
PRD 3.1절 명세에 따른 상태 머신(FLYING, RETURNING, EMBEDDED) 및 반사/복귀 로직.
"""

import math
from typing import Any
import pico2d
import game_framework
import game_world
import config
import sound_manager
import image_manager

# 수리검 상태 상수
STATE_FLYING: int = 0
STATE_RETURNING: int = 1
STATE_EMBEDDED: int = 2


class Shuriken:
    def __init__(self, x: float, y: float, dir_x: float, dir_y: float, owner: Any) -> None:
        self.x: float = x
        self.y: float = y
        self.dir_x: float = dir_x
        self.dir_y: float = dir_y
        self.owner: Any = owner

        self.radius: float = config.SHURIKEN_RADIUS
        self.speed: float = config.SHURIKEN_FLY_SPEED
        self.return_speed: float = config.SHURIKEN_RETURN_SPEED

        self.bounce_count: int = 0
        self.max_bounce: int = config.SHURIKEN_MAX_BOUNCE
        self.state: int = STATE_FLYING

    def update_flying(self, dt: float) -> None:
        # 기본 전진
        self.x += self.dir_x * self.speed * dt
        self.y += self.dir_y * self.speed * dt

        # 외벽 충돌 및 반사 처리
        hit_wall = False
        if self.x - self.radius <= 0:
            self.x = self.radius
            self.dir_x = -self.dir_x
            hit_wall = True
        elif self.x + self.radius >= config.CANVAS_WIDTH:
            self.x = config.CANVAS_WIDTH - self.radius
            self.dir_x = -self.dir_x
            hit_wall = True

        if self.y - self.radius <= 0:
            self.y = self.radius
            self.dir_y = -self.dir_y
            hit_wall = True
        elif self.y + self.radius >= config.CANVAS_HEIGHT:
            self.y = config.CANVAS_HEIGHT - self.radius
            self.dir_y = -self.dir_y
            hit_wall = True

        if hit_wall:
            self.bounce_count += 1
            if self.bounce_count >= self.max_bounce:
                self.return_to_magazine()
            else:
                sound_manager.play_sfx('sfx_ricochet')

    def return_to_magazine(self) -> None:
        """반사 횟수를 모두 소모했을 때 비행 대기 없이 즉시 탄창으로 회수하고 소멸합니다."""
        if getattr(self, '_returned', False):
            return
        self._returned = True
        if self.owner is not None:
            self.owner.current_ammo = min(self.owner.max_ammo, self.owner.current_ammo + 1)
        sound_manager.play_sfx('sfx_return')
        game_world.remove_object(self)

    def update_returning(self, dt: float) -> None:
        """플레이어(owner) 추적 복귀 및 회수 처리 (적 사망으로 해제된 수리검용)"""
        to_x = self.owner.x - self.x
        to_y = self.owner.y - self.y
        dist = math.hypot(to_x, to_y)
        catch_dist = self.radius + self.owner.radius
        move_step = self.return_speed * dt

        # 플레이어 회수 거리 도달 또는 오버슈트 방지 즉시 회수
        if dist <= catch_dist or move_step >= dist:
            self.return_to_magazine()
            return

        if dist > 0.0:
            self.x += (to_x / dist) * move_step
            self.y += (to_y / dist) * move_step

    def update(self, scaled_dt: float, unscaled_dt: float) -> None:
        """수리검 상태에 따른 물리 업데이트 (불릿타임 중에는 SHURIKEN_BULLET_TIME_MULT로 감속)"""
        dt = unscaled_dt * config.SHURIKEN_BULLET_TIME_MULT if game_framework.get_time_scale() < 0.99 else unscaled_dt
        if self.state == STATE_FLYING:
            self.update_flying(dt)
        elif self.state == STATE_RETURNING:
            self.update_returning(dt)
        elif self.state == STATE_EMBEDDED:
            pass  # 적에게 귀속된 상태 (추후 적 update에서 관리)

    def draw(self) -> None:
        """수리검 시각화 (영혼 쿠나이 스프라이트 회전 렌더링 및 비행 궤적, 미로드 시 폴백)"""
        img = image_manager.get_image('kunai')
        if img is not None:
            if self.state != STATE_EMBEDDED:
                shadow_img = image_manager.get_image('shadow')
                if shadow_img is not None:
                    shadow_img.draw(int(self.x), int(self.y - 12), 18, 8)
            if self.state == STATE_FLYING:
                self._draw_angle = math.atan2(self.dir_y, self.dir_x)
            elif self.state == STATE_RETURNING and self.owner is not None:
                self._draw_angle = math.atan2(self.owner.y - self.y, self.owner.x - self.x)
            angle = getattr(self, '_draw_angle', math.atan2(self.dir_y, self.dir_x))

            if self.state in (STATE_FLYING, STATE_RETURNING):
                fx = math.cos(angle)
                fy = math.sin(angle)
                nx, ny = -fy, fx
                sx = self.x - fx * (img.w * 0.35)
                sy = self.y - fy * (img.w * 0.35)
                ex = sx - fx * 22.0
                ey = sy - fy * 22.0
                for off in (-1.0, 1.0):
                    pico2d.draw_line(
                        int(sx + nx * off), int(sy + ny * off),
                        int(ex + nx * off), int(ey + ny * off),
                        r=0, g=235, b=255,
                    )
                pico2d.draw_line(int(sx), int(sy), int(ex), int(ey), r=225, g=255, b=255)

            img.composite_draw(angle, '', int(self.x), int(self.y), img.w, img.h)
            return

        left = int(self.x - self.radius)
        bottom = int(self.y - self.radius)
        right = int(self.x + self.radius)
        top = int(self.y + self.radius)
        pico2d.draw_rectangle(left, bottom, right, top)
